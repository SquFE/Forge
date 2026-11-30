"""Supervised warm-start from V2 for the white-player role."""
import gzip
import json
from collections import defaultdict
import numpy as np
from board import decode, vcf
from features import features
from train import ROOT, fit, forward


def main():
    out = ROOT/"training/runs/baseline-v3"
    with gzip.open(out/"hard-labels.jsonl.gz","rt") as f:
        rows = list(map(json.loads,f))
    seeds = sorted({r[0] for r in rows})
    np.random.default_rng(42).shuffle(seeds)
    holdout = set(seeds[:max(1,len(seeds)//5)])
    groups = [defaultdict(list), defaultdict(list)]
    for seed, board, side, target in rows:
        groups[int(seed in holdout)][board,side].append(target)
    sets = []
    for split, group in enumerate(groups):
        xs, ys = [], []
        for (board,side), targets in group.items():
            if split and (board,side) in groups[0]:
                continue
            stones = decode(board)
            own, rival = stones[side-1], stones[2-side]
            _, plies = vcf(own,rival)
            xs.append(features(own,rival,side))
            ys.append(.99**(plies-1) if plies else np.mean(targets))
        sets.append((np.stack(xs),np.array(ys,dtype='f')[:,None]))
    with np.load(ROOT/"training/runs/baseline-v1/value.npz") as saved:
        initial = [saved[f'arr_{i}'] for i in range(6)]
    trained, epoch = fit(*sets, epochs=160, seed=42, initial=initial, learning_rate=.0007)
    np.savez(out/"white.npz",*trained)
    x,y = sets[1]
    report = dict(openings=len(seeds), validation_seeds=sorted(holdout),
                  train=len(sets[0][0]), validation=len(x), best_epoch=epoch,
                  v2_mse=float(np.mean((forward(x,initial)[2]-y)**2)),
                  v3_mse=float(np.mean((forward(x,trained)[2]-y)**2)))
    (out/"metrics.json").write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))

if __name__ == "__main__":
    main()
