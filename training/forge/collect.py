"""Sample the old policy's games and new teacher lines, with whole-opening splits."""
import gzip
import json
import multiprocessing as mp
import random
import sys
from pathlib import Path

from rapfi import Rapfi, ROOT, INITIAL, won
sys.path.insert(0, str(ROOT/'training'))
from rl_common import openings, opening_key


def label(task):
    idx, start, old = task
    engine = Rapfi()
    rng = random.Random(idx)
    seq = start[:]
    rows = []
    try:
        for i in range(54):
            if old is not None and i >= len(old):
                break
            # Single forced replies teach little. Subsample legacy games.
            if old is None or rng.random() < .45:
                q = engine.move(seq, 16000)
                rows.append([seq[:], q, engine.evaluation])
            seq.append(old[i] if old is not None else q)
            if won(INITIAL + seq):
                break
    finally:
        engine.close()
    return dict(valid=idx % 10 == 0, rows=rows)


if __name__ == '__main__':
    tasks, seen = [], set()
    for path in sorted((ROOT/'training/runs/rl-policy').glob('round-*/games.jsonl')):
        for line in path.read_text().splitlines():
            rec = json.loads(line)
            key = opening_key(rec['opening'])
            if key in seen:
                continue
            seen.add(key)
            tasks.append((len(tasks), rec['opening'], rec['moves']))
    for opening in openings(random.Random(20261214), seen, 480):
        tasks.append((len(tasks), opening, None))
    print(len(tasks), flush=True)
    with gzip.open(Path(__file__).with_name('labels.jsonl.gz'), 'wt') as out, mp.Pool(5) as pool:
        for i, game in enumerate(pool.imap(label, tasks)):
            out.write(json.dumps(game, separators=(',', ':'))+'\n')
            if i % 100 == 0:
                print(i, game['rows'][:1], flush=True)
