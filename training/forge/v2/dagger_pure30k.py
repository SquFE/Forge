"""Collect pure 30k-node Rapfi DAgger positions using v3_fast (zero outcome noise)."""
import gzip
import json
import multiprocessing as mp
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FORGE = HERE.parent
ROOT = FORGE.parent.parent
sys.path.insert(0, str(FORGE))
sys.path.insert(0, str(HERE))
from rapfi import Rapfi, INITIAL, won
from arena import starts, opening_key
from collect_v2 import forbidden_keys
from dagger_v2 import build_fast_bin, play_one_game

OUT_DIR = ROOT / 'training/runs/forge-v2'


def worker(args):
    wid, tasks, cand_bin, forge_bin = args
    rapfi = Rapfi()
    rng = random.Random(20261223 + wid * 1000)
    out = []
    try:
        for idx, opening, want_bal, kind in tasks:
            if want_bal:
                rapfi.move(opening, 16000)
                t = rapfi.evaluation
                if not t or 'M' in t or abs(int(t)) > 115:
                    continue
            seq, _ = play_one_game(opening, kind, cand_bin, forge_bin, rapfi, rng)
            rows = []
            for ply in range(len(opening), min(len(seq), 64)):
                s = 1 + ply % 2
                prob = 0.72 if s == 2 else 0.50
                if rng.random() >= prob:
                    continue
                prefix = seq[:ply]
                q = rapfi.move(prefix, 30000)
                ev = rapfi.evaluation
                if ev is not None and ev != 'VAL_NONE':
                    rows.append([prefix, q, ev])
            if rows:
                out.append(dict(valid=(idx % 12 == 0), source=f'v3_pure30k_{kind}', rows=rows))
    finally:
        rapfi.close()
    return out


def main():
    t0 = time.time()
    forbid = forbidden_keys()
    pool_ops = [o for o in starts(6000, 12232026)[1:] if opening_key(o) not in forbid]
    kinds = ['self', 'vs_forge_b', 'vs_forge_w', 'vs_rapfi_b', 'vs_rapfi_w', 'vs_rapfi_w']
    tasks = []
    # 240 ordinary + 1200 balanced candidates (~400 balanced) -> ~640 games
    for i, o in enumerate(pool_ops[:240]):
        tasks.append((i, o, False, kinds[i % len(kinds)]))
    for i, o in enumerate(pool_ops[240:1440], start=240):
        tasks.append((i, o, True, kinds[i % len(kinds)]))

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cand_bin = build_fast_bin(OUT_DIR / 'v3_fast/player.cpp', tmp / 'cand', ms=20)
        forge_bin = build_fast_bin(ROOT / 'submission/forge.cpp', tmp / 'forge', ms=20)
        n_workers = 8
        chunks = [(w, tasks[w::n_workers], cand_bin, forge_bin) for w in range(n_workers)]
        out_path = OUT_DIR / 'v3_pure30k.jsonl.gz'
        total_games = total_rows = 0
        with mp.Pool(n_workers) as pool, gzip.open(out_path, 'wt') as out:
            for batch in pool.imap_unordered(worker, chunks):
                for g in batch:
                    out.write(json.dumps(g, separators=(',', ':')) + '\n')
                    total_games += 1
                    total_rows += len(g['rows'])
        print(f'Done -> {out_path.name}: {total_games} games, {total_rows} rows in {time.time()-t0:.1f}s', flush=True)


if __name__ == '__main__':
    main()
