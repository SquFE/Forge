"""Collect an expanded, leak-free dataset labeled by Rapfi (16k nodes) using 8 workers.

Sources:
1. Existing Forge实战 games from training/runs/forge-next/ (disjoint from all test sets),
   subsampled and re-labeled by Rapfi 16k nodes -> covers Forge's own state distribution.
2. Fresh Rapfi self-play games on new openings (both balanced and ordinary, strictly
   disjoint from all test suites) -> covers strong balanced middlegame & defense lines.
"""
import gzip
import json
import multiprocessing as mp
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FORGE = HERE.parent
ROOT = FORGE.parent.parent
sys.path.insert(0, str(FORGE))
from rapfi import Rapfi, INITIAL, won
from arena import starts, opening_key

OUT_DIR = ROOT / 'training/runs/forge-v2'


def forbidden_keys():
    seen = set()
    # Exclude ALL evaluation suites across forge, forge-rl, forge-next
    for p in [
        FORGE / 'balanced.json',
        ROOT / 'training/runs/forge-rl/heldout.json',
        ROOT / 'training/runs/forge-rl/balanced.json',
    ]:
        if p.exists():
            seen.update(map(opening_key, json.loads(p.read_text())))
    cases_path = ROOT / 'training/runs/forge-next/cases.json'
    if cases_path.exists():
        cases = json.loads(cases_path.read_text())
        for k in ('ordinary', 'balanced'):
            seen.update(map(opening_key, cases[k]))
    # Also exclude original paired.jsonl openings (starts(24, 41229))
    seen.update(map(opening_key, starts(24, 41229)))
    return seen


def worker_relabel(chunk):
    engine = Rapfi()
    results = []
    try:
        for idx, opening, moves in chunk:
            rng = random.Random(20261221 + idx)
            seq = list(opening)
            rows = []
            # moves already includes opening in forge-next games.jsonl
            tail = moves[len(opening):] if moves[:len(opening)] == opening else moves
            for i, mv in enumerate(tail):
                if len(seq) >= 64:
                    break
                # Higher sampling rate for white turns (odd len(seq)) and early-mid game
                s = 1 + len(seq) % 2
                prob = 0.65 if s == 2 else 0.45
                if rng.random() < prob:
                    q = engine.move(seq, 16000)
                    if engine.evaluation is not None:
                        rows.append([seq[:], q, engine.evaluation])
                seq.append(mv)
                if won(INITIAL + seq):
                    break
            if rows:
                results.append(dict(valid=(idx % 12 == 0), source='forge_sp', rows=rows))
    finally:
        engine.close()
    return results


def worker_rapfi_sp(chunk):
    engine = Rapfi()
    results = []
    try:
        for idx, opening, want_balanced in chunk:
            if want_balanced:
                engine.move(opening, 16000)
                t = engine.evaluation
                if not t or 'M' in t or abs(int(t)) > 140:
                    continue
            rng = random.Random(30261221 + idx)
            seq = list(opening)
            rows = []
            for step in range(56):
                q = engine.move(seq, 16000)
                if engine.evaluation is not None:
                    rows.append([seq[:], q, engine.evaluation])
                seq.append(q)
                if won(INITIAL + seq):
                    break
                # Stop early if completely decided mate to save compute for rich middlegames
                if engine.evaluation and 'M' in engine.evaluation and step >= 16:
                    break
            if rows:
                results.append(dict(valid=(idx % 12 == 0), source='rapfi_sp', rows=rows))
    finally:
        engine.close()
    return results


def main():
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    forbid = forbidden_keys()
    print(f'Forbidden test opening keys: {len(forbid)}', flush=True)

    # 1. Gather unique Forge self-play games from forge-next
    sp_tasks = []
    seen_sp = set(forbid)
    for mode in ('zero', 'policy', 'white', 'value'):
        for p in sorted((ROOT / 'training/runs/forge-next' / mode).glob('*/games.jsonl')):
            for line in p.read_text().splitlines():
                if not line.strip():
                    continue
                g = json.loads(line)
                k = opening_key(g['opening'])
                if k in seen_sp:
                    continue
                seen_sp.add(k)
                sp_tasks.append((len(sp_tasks), g['opening'], g['moves']))
    print(f'Unique forge-next games collected: {len(sp_tasks)}', flush=True)
    # Sample up to 1600 games
    rng = random.Random(20261221)
    rng.shuffle(sp_tasks)
    sp_tasks = sp_tasks[:1600]

    # 2. Generate fresh disjoint openings for Rapfi self-play
    pool_ops = [o for o in starts(6000, 991221)[1:] if opening_key(o) not in seen_sp]
    rapfi_tasks = []
    # First 350 ordinary openings, next 1200 candidates filtered for balanced (~400 balanced)
    for i, o in enumerate(pool_ops[:350]):
        rapfi_tasks.append((i, o, False))
    for i, o in enumerate(pool_ops[350:1550], start=350):
        rapfi_tasks.append((i, o, True))

    n_workers = 8
    sp_chunks = [sp_tasks[i::n_workers] for i in range(n_workers)]
    rf_chunks = [rapfi_tasks[i::n_workers] for i in range(n_workers)]

    out_path = OUT_DIR / 'extra_labels.jsonl.gz'
    total_games = 0
    total_rows = 0
    with mp.Pool(n_workers) as pool, gzip.open(out_path, 'wt') as out:
        print('Relabeling Forge self-play games with 8-core Rapfi (16k nodes)...', flush=True)
        for batch in pool.imap_unordered(worker_relabel, sp_chunks):
            for g in batch:
                out.write(json.dumps(g, separators=(',', ':')) + '\n')
                total_games += 1
                total_rows += len(g['rows'])
        print(f'After Forge relabel: {total_games} games, {total_rows} rows ({time.time()-t0:.1f}s)', flush=True)

        print('Generating fresh Rapfi self-play games (ordinary + balanced)...', flush=True)
        for batch in pool.imap_unordered(worker_rapfi_sp, rf_chunks):
            for g in batch:
                out.write(json.dumps(g, separators=(',', ':')) + '\n')
                total_games += 1
                total_rows += len(g['rows'])
        print(f'Done! Total extra: {total_games} games, {total_rows} rows in {time.time()-t0:.1f}s', flush=True)


if __name__ == '__main__':
    main()
