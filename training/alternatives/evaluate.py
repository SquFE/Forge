"""Run the independent policies and proof extension on paired openings and retrograde tactics."""
import argparse
import ctypes as ct
import gzip
import json
import multiprocessing as mp
import os
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from pattern_policy import ROOT, OUT, choose as policy_move
sys.path.insert(0,str(ROOT/'training'))
from board import FULL,bits,threats,decode
from short_tactics import allowed,forks
from candidate_trial import START,OPENING_CASES
from rl_common import openings

NAMES=('reference','guard','policy','rollout','policy_guard','puct','pns')

def init(paths):
    global lib,lib_puct,lib_pns,weights
    b0,b1,b2=paths
    wpath=os.fsencode(ROOT/'training/runs/candidate-trial/weights.bin')
    lib=ct.CDLL(b0);lib.setup();assert lib.weights(wpath)
    lib_puct=ct.CDLL(b1);lib_puct.setup();assert lib_puct.weights(wpath)
    lib_pns=ct.CDLL(b2);lib_pns.setup();assert lib_pns.weights(wpath)
    weights=np.load(OUT/'pattern.npy')

def move(name,s,b):
    if name=='reference':return lib.choose(s,0,6,10,1,ct.byref(ct.c_int()))
    if name=='guard':return lib.guard_move(s)
    if name=='puct':return lib_puct.puct_move(bytes(b),s)
    if name=='pns':return lib_pns.pns_move(bytes(b),s)
    if name in ('policy','policy_guard'):
        legal=allowed(bytes(b).decode(),s) if name=='policy_guard' else 0
        return policy_move(np.frombuffer(b,dtype=np.uint8).astype(int)-48,s,weights,legal)
    return lib.rollout_move(bytes(b),s)

def game(task):
    name,side,opening=task
    b=bytearray(START.encode());lib.position(bytes(b))
    seq=list(opening);ms=[]
    for i,p in enumerate(seq):
        s=1+i%2;b[p]=48+s;assert not lib.place(p,s)
    win=0
    while len(seq)<140 and not win:
        s=1+len(seq)%2
        begin=time.perf_counter()
        q=move(name if s==side else 'reference',s,b)
        if s==side:ms.append(round((time.perf_counter()-begin)*1000,3))
        assert 0<=q<144 and b[q]==48
        seq.append(q);b[q]=48+s;win=lib.place(q,s)
        assert win>=0
    return dict(name=name,side=side,opening=opening,moves=seq,winner=win,ms=ms)

def encode(a,b,attack_color):
    return ''.join(str(attack_color if (a>>p)&1 else 3-attack_color if (b>>p)&1 else 0) for p in range(144))

def make_tests():
    rng=random.Random(901)
    with gzip.open(ROOT/'data/katagomo-tactics-5000/valid.jsonl.gz','rt') as f:
        sources=[json.loads(l) for l in f]
    rng.shuffle(sources);cases=[];seen=set()
    for r in sources:
        if r['z']!=-1:continue
        s=3-r['side'];stones=decode(r['board']);a=stones[s-1];b=stones[2-s]
        for p in bits(a):
            prev=a^p
            if threats(prev,b)[0] or threats(b,prev)[0] or not forks(prev,b):continue
            # Undo a defender stone as well to construct a legal defender-to-move puzzle.
            defenders=list(bits(b));rng.shuffle(defenders)
            for q in defenders:
                before=b^q
                if threats(prev,before)[0] or threats(before,prev)[0] or not forks(prev,before):continue
                defenses=[m.bit_length()-1 for m in bits(FULL^(prev|before)) if not forks(prev,before|m)]
                if not 1<=len(defenses)<=20:continue
                attack_board=encode(prev,b,s);def_board=encode(prev,before,s)
                if attack_board in seen or def_board in seen:continue
                seen.update((attack_board,def_board))
                cases.extend([dict(kind='attack',side=s,board=attack_board,answers=[v.bit_length()-1 for v in bits(forks(prev,b))]),
                              dict(kind='defend',side=3-s,board=def_board,answers=defenses)])
                break
            else:continue
            break
        if len(cases)==96:break
    return cases

def solve(args):
    case,targets=args
    b=case['board'].encode();choices=dict(case.get('choices',{}))
    for name in targets:
        lib.position(b)
        choices[name]=move(name,case['side'],b)
    return dict(**{k:v for k,v in case.items() if k!='choices'},choices=choices)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--only',nargs='*',choices=NAMES[1:],default=None)
    args=ap.parse_args()
    selected=tuple(args.only) if args.only else NAMES[1:]
    target_solve=selected if args.only else NAMES

    starts=[[],*openings(random.Random(120523),set(),23)]
    tasks=[(n,s,o) for o in starts for n in selected for s in (1,2)]
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(__file__).parent
        binary=Path(temp)/'engines.so'
        puct_so=Path(temp)/'puct.so'
        pns_so=Path(temp)/'pns.so'
        subprocess.run(['c++','-std=c++17','-O2','-shared','-fPIC',folder/'proof_guard.cpp',folder/'rollout.cpp','-o',binary],check=True)
        subprocess.run(['c++','-std=c++17','-O2','-shared','-fPIC',folder/'puct_mcts.cpp','-o',puct_so],check=True)
        subprocess.run(['c++','-std=c++17','-O2','-shared','-fPIC',folder/'pns_vct.cpp','-o',pns_so],check=True)
        with mp.get_context('spawn').Pool(6,init,((str(binary),str(puct_so),str(pns_so)),)) as pool:
            new_games=[]
            for i,g in enumerate(pool.imap_unordered(game,tasks)):
                new_games.append(g)
                if (i+1)%24==0:print(i+1,flush=True)
            games_path=OUT/'games.jsonl'
            if args.only and games_path.exists():
                kept=[json.loads(l) for l in games_path.read_text().splitlines() if l.strip()]
                kept=[g for g in kept if g['name'] not in selected]
                all_games=kept+new_games
            else:
                all_games=new_games
            games_path.write_text(''.join(json.dumps(g,separators=(',',':'))+'\n' for g in all_games))

            pos_path=OUT/'positions.json'
            if args.only and pos_path.exists():
                cases=json.loads(pos_path.read_text())
            else:
                cases=make_tests()
                for seq,p in OPENING_CASES:
                    b=list(START)
                    for i,q in enumerate(seq):b[q]=str(1+i%2)
                    cases.append(dict(kind='oj',side=2,board=''.join(b),answers=[p]))
            solved=pool.map(solve,[(c,target_solve) for c in cases])
            pos_path.write_text(json.dumps(solved))
if __name__=='__main__':main()
