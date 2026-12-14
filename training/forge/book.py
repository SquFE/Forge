"""Analyze short course openings. Use just the four color-preserving symmetries."""
import json
import multiprocessing as mp
from pathlib import Path
from rapfi import Rapfi, INITIAL, won


def transform(p, t):
    if t & 1:
        p = 12*(p%12)+p//12
    return 143-p if t & 2 else p


def line(prefix):
    engine = Rapfi()
    rows = []
    seq = list(prefix)
    try:
        while len(seq) < 10 and not won(INITIAL + seq):
            p = engine.move(seq, 900000)
            rows.append([seq[:], p, engine.evaluation])
            seq.append(p)
    finally:
        engine.close()
    return rows


if __name__ == '__main__':
    reps = {min(transform(p, t) for t in range(4)) for p in range(144)
            if p not in INITIAL and 2 <= p//12 <= 9 and 2 <= p%12 <= 9}
    starts = [[]] + [[p] for p in sorted(reps)]
    starts += [[52, q] for q in range(144) if q not in INITIAL+[52]
               and 3 <= q//12 <= 8 and 3 <= q%12 <= 8]
    starts += [[52, 53, p] for p in (88, 64, 40, 51, 55, 76, 89, 90, 91, 103, 54, 39)]
    with mp.Pool(3) as pool:
        lines = pool.map(line, starts)
    Path(__file__).with_name('book.json').write_text(json.dumps(lines, indent=1))
