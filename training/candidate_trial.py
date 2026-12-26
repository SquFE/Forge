"""Train the shared leaf evaluator, run candidate ablations, and save full game traces."""
import argparse
import ctypes as ct
import gzip
import json
import multiprocessing as mp
import os
import random
import subprocess
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from rl_common import ROOT, RUNS, load, openings
from train import fit, forward

OUT = RUNS / "candidate-trial"
DATA = ROOT / "data/katagomo-tactics-5000"
REFERENCE = RUNS / "rl-policy/round-008"
LOSSES = ROOT / "matches/oj-submission-003/losses.jsonl"
START = "".join("1" if p in (66,77) else "2" if p in (65,78) else "0" for p in range(144))
# Rule, target depth, width, trained evaluator.
FROZEN = (0,4,8,0)
PROFILES = {"original": (0,4,8,1), "defense": (1,4,12,1),
            "quota": (2,6,8,1), "pressure": (3,6,10,1)}
# Preserve the initial four colors under transpose and 180-degree rotation.
SYMS = [[p, 143-p, 12*(p%12)+p//12, 143-12*(p%12)-p//12] for p in range(144)]
OPENING_CASES = [([91,26,52,55,90,103,51],40),
                 ([91,26,52,55,64,51,103],92)]
WHITE_FAMILY = [52,91,51,117]


def canonical(seq):
    return min(tuple(SYMS[p][sym] for p in seq) for sym in range(4))


def init_engine(binary, weights=None):
    global engine
    engine = ct.CDLL(str(binary))
    engine.setup()
    if weights and not engine.weights(os.fsencode(weights)):
        raise IOError(weights)


def feature(board, side):
    engine.position(board.encode())
    result = (ct.c_float*30)()
    engine.inputs(side, result)
    return list(result)


def arrays(rows):
    return (np.array([x for x,y in rows],dtype="f"),np.array([y for x,y in rows],dtype="f")[:,None])


def metrics(batch, params):
    _, y = batch
    pred = forward(batch[0],params)[2]
    return {"mse":float(np.mean((y-pred)**2)), "sign":float(np.mean((pred>0)==(y>0)))}


def get_data():
    splits = {}
    for split in ("train","valid"):
        with gzip.open(DATA/(split+".jsonl.gz"),"rt") as f:
            splits[split] = [json.loads(line) for line in f]
    def positions(split):
        for r in splits[split]:
            win = r["z"] == 1
            assert win or (r["z"] == -1 and len(r["proof_points"]) >= 2)
            yield feature(r["board"],r["side"]), r["z"]
    oj = [json.loads(line) for line in LOSSES.read_text().splitlines()]
    hold = {canonical(WHITE_FAMILY),canonical(OPENING_CASES[0][0][:4])}
    examples = defaultdict(list)
    seen = set()
    used = 0
    for g in oj:
        moves = g["moves"]
        trace = canonical(moves)
        if canonical(moves[:4]) in hold or trace in seen:
            continue
        seen.add(trace)
        used += 1
        board = list(g["initial_board"])
        for i,p in enumerate(moves):
            s = i%2+1
            # Sample late OJ states with contextual outcomes, never a losing-side move label.
            if len(moves)-i <= 12:
                examples[("".join(board),s)].append((1 if s==g["winner"] else -1)*0.99**(len(moves)-i-1))
            board[p] = str(s)
    data = list(positions("train")) + [(feature(b,s),sum(ys)/len(ys)) for (b,s),ys in examples.items()]
    return arrays(data), arrays(list(positions("valid"))), splits["valid"], {
        "online_train":len(splits["train"]), "online_test":len(splits["valid"]),
        "oj_rounds":len(oj),"oj_unique_training_traces":used,"oj_training_positions":len(examples),
        "oj_held_rounds":sum(canonical(g["moves"][:4]) in hold for g in oj)}


def train():
    data, test, puzzles, report = get_data()
    # Internal selection split; the 500 official validation positions are inspected only after fitting.
    order = np.random.default_rng(723).permutation(len(data[0]))
    hold = order[:len(order)//10]
    train_ids = order[len(hold):]
    sample = tuple(a[train_ids] for a in data)
    dev = tuple(a[hold] for a in data)
    report["fit_rows"],report["dev_rows"] = len(train_ids),len(hold)
    with (OUT/"weights.bin").open("wb") as packed:
        for color in ("black","white"):
            initial = load(REFERENCE/(color+".npz"))
            history = []
            def record_epoch(epoch, selected, best):
                history.append({"through_epoch":epoch,"selected_epoch":selected,"dev":metrics(dev,best)})
            params, selected = fit(sample,dev,5,20261203,initial,0.00025,on_epoch=record_epoch)
            report[color] = {"before":metrics(test,initial),"after":metrics(test,params),"history":history}
            np.savez(OUT/(color+".npz"),*params)
            for a in params:
                np.asarray(a,dtype=np.float32).tofile(packed)
    if not engine.weights(os.fsencode(OUT/"weights.bin")):
        raise IOError("network weights")
    report["checks"] = {}
    for name, profile in {"frozen":FROZEN, **PROFILES}.items():
        hits = 0
        for r in puzzles:
            engine.position(r["board"].encode())
            move = engine.choose(r["side"],*profile,ct.byref(ct.c_int()))
            hits += move in r["proof_points"]
        cases = []
        for seq,target in OPENING_CASES:
            engine.position(START.encode())
            for i,p in enumerate(seq):
                assert engine.place(p,i%2+1)==0
            buff = (ct.c_int*144)()
            n = engine.shortlist(2,profile[0],profile[2],buff)
            move = engine.choose(2,*profile,ct.byref(ct.c_int()))
            cases.append({"prefix":seq,"target":target,"in_candidates":target in buff[:n],"selected":move})
        report["checks"][name] = {"proof_point_hits":hits,"opening_cases":cases}
    return report


def game(task):
    name,profile,seq,side = task
    engine.position(START.encode())
    moves=list(seq)
    for i,p in enumerate(seq):
        assert engine.place(p,1+i%2)==0
    ms,depths=[],[]
    winner=0
    while len(moves)<140 and not winner:
        s=len(moves)%2+1
        d=ct.c_int()
        start=time.monotonic()
        q=engine.choose(s,*(profile if s==side else FROZEN),ct.byref(d))
        if s==side:
            ms.append(round((time.monotonic()-start)*1000,2))
            depths.append(d.value)
        winner=engine.place(q,s)
        if winner<0:
            raise RuntimeError((name, moves,q))
        moves.append(q)
    return dict(profile=name,own_side=side,opening=seq,winner=winner,moves=moves,ms=ms,depths=depths)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--pairs",type=int,default=32)
    parser.add_argument("--workers",type=int,default=5)
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        binary=Path(folder)/"candidate.so"
        subprocess.run([os.environ.get("CXX","c++"),"-O2","-std=c++17","-shared","-fPIC",
                        ROOT/"training/candidate_engine.cpp","-o",binary],check=True)
        init_engine(binary)
        report=train()
        configs={**PROFILES,**{name+"_4x8":(p[0],4,8,1) for name,p in PROFILES.items() if name!="original"}}
        for depth,width in [(4,12),(6,8),(6,10)]:
            configs[f"original_{depth}x{width}"]=(0,depth,width,1)
        starts=[[],*openings(random.Random(738133),set(),args.pairs-1)]
        tasks=[(name,p,seq,s) for seq in starts for name,p in configs.items() for s in (1,2)]
        report.update(configs=configs,opponent=FROZEN,seed=738133,pairs=args.pairs)
        (OUT/"metrics.json").write_text(json.dumps(report,indent=2)+"\n")
        print("training and held-out checks complete;",len(tasks),"games",flush=True)
        records=defaultdict(list)
        with mp.get_context("spawn").Pool(args.workers, init_engine,(binary,OUT/"weights.bin")) as pool, (OUT/"arena.jsonl").open("w") as f:
            for i,r in enumerate(pool.imap_unordered(game,tasks)):
                f.write(json.dumps(r,separators=(",",":"))+"\n")
                records[r["profile"]].append(r)
                if (i+1)%56==0:
                    print("played",i+1,flush=True)
        report["arena"]={}
        for name,rows in records.items():
            outcomes=["draw" if not r["winner"] else "win" if r["winner"]==r["own_side"] else "loss" for r in rows]
            t=[v for r in rows for v in r["ms"]]
            report["arena"][name] = dict(counts=dict(Counter(outcomes)),
                by_side={s:dict(Counter(v for v,r in zip(outcomes,rows) if r["own_side"]==s)) for s in (1,2)},
                p95_ms=float(np.percentile(t,95)),max_ms=max(t),
                depths=dict(Counter(v for r in rows for v in r["depths"])))
        (OUT/"metrics.json").write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(report["arena"],indent=1))


if __name__=="__main__":
    main()
