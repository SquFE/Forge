"""Relabel existing DAgger visited positions with pure 24k-node Rapfi (zero outcome noise)
and add fresh 24k-node balanced Rapfi self-play games to build an ~85k pure-teacher dataset.
"""
import gzip
import json
import multiprocessing as mp
import sys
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

OUT_DIR = ROOT / 'training/runs/forge-v2'


def worker_relabel_pure(chunk):
    engine = Rapfi()
    out = []
    try:
        for game in chunk:
            rows = []
            for prefix, _, _ in game['rows']:
                q = engine.move(prefix, 24000)
                ev = engine.evaluation
                if ev is not None and ev != 'VAL_NONE':
                    rows.append([prefix, q, ev])
            if rows:
                out.append(dict(valid=game['valid'], source=game.get('source', 'dagger') + '_pure24k', rows=rows))
    finally:
        engine.close()
    return out


def worker_bal_rapfi(chunk):
    engine = Rapfi()
    out = []
    try:
        for idx, opening in chunk:
            engine.move(opening, 16000)
            t = engine.evaluation
            if not t or 'M' in t or abs(int(t)) > 110:
                continue
            seq = list(opening)
            rows = []
            for step in range(56):
                q = engine.move(seq, 24000)
                ev = engine.evaluation
                if ev is not None and ev != 'VAL_NONE':
                    rows.append([seq[:], q, ev])
                seq.append(q)
                if won(INITIAL + seq):
                    break
                if ev and 'M' in ev and step >= 14:
                    break
            if rows:
                out.append(dict(valid=(idx % 12 == 0), source='rapfi_bal24k', rows=rows))
    finally:
        engine.close()
    return out


def main():
    t0 = time.time()
    # 1. Load all DAgger games from dagger_r2 and dagger_r3
    dagger_games = []
    for fn in ('dagger_r2.jsonl.gz', 'dagger_r3.jsonl.gz'):
        p = OUT_DIR / fn
        if p.exists():
            with gzip.open(p, 'rt') as f:
                for line in f:
                    if line.strip():
                        dagger_games.append(json.loads(line))
    print(f'Loaded {len(dagger_games)} DAgger games for pure 24k relabeling', flush=True)

    # 2. Prepare fresh disjoint balanced opening candidates
    forbid = forbidden_keys()
    pool_ops = [o for o in starts(6000, 992026)[1:] if opening_key(o) not in forbid]
    bal_tasks = [(i, o) for i, o in enumerate(pool_ops[:1200])]

    n_workers = 8
    d_chunks = [dagger_games[i::n_workers] for i in range(n_workers)]
    b_chunks = [bal_tasks[i::n_workers] for i in range(n_workers)]

    out_path = OUT_DIR / 'pure_24k.jsonl.gz'
    total_games = 0
    total_rows = 0
    with mp.Pool(n_workers) as pool, gzip.open(out_path, 'wt') as out:
        print('Relabeling DAgger positions with pure 24k-node Rapfi...', flush=True)
        for batch in pool.imap_unordered(worker_relabel_pure, d_chunks):
            for g in batch:
                out.write(json.dumps(g, separators=(',', ':')) + '\n')
                total_games += 1
                total_rows += len(g['rows'])
        print(f'Pure relabel done: {total_games} games, {total_rows} rows ({time.time()-t0:.1f}s)', flush=True)

        print('Generating fresh 24k-node balanced Rapfi games...', flush=True)
        for batch in pool.imap_unordered(worker_bal_rapfi, b_chunks):
            for g in batch:
                out.write(json.dumps(g, separators=(',', ':')) + '\n')
                total_games += 1
                total_rows += len(g['rows'])
        print(f'All done -> {out_path.name}: {total_games} games, {total_rows} rows in {time.time()-t0:.1f}s', flush=True)


if __name__ == '__main__':
    main()
