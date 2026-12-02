"""Approximate policy iteration and fitted value iteration for the V3 player."""
import argparse
import json
import math
import os
from pathlib import Path
import random
import subprocess
import tempfile
import time

import numpy as np
from train import ROOT, fit, forward

RUNS = ROOT / "training/runs"
V3 = [RUNS / "baseline-v1/value.npz", RUNS / "baseline-v3/white-hint.npz"]


def load(path):
    with np.load(path) as archive:
        return [archive[f"arr_{i}"] for i in range(6)]


def openings(rng, seen, n):
    cells = [12*r+c for r in range(3, 9) for c in range(3, 9)
             if 12*r+c not in (65, 66, 77, 78)]
    result = []
    while len(result) < n:
        moves = rng.sample(cells, 4)
        # Transpose, 180-degree rotation and their composition preserve the initial colors.
        keys = []
        for transpose in (False, True):
            for rotate in (False, True):
                seq = [12*(p % 12)+p//12 if transpose else p for p in moves]
                if rotate:
                    seq = [143-p for p in seq]
                keys.append(tuple(sorted(seq[::2])+sorted(seq[1::2])))
        key = min(keys)
        if key not in seen:
            seen.add(key)
            result.append(moves)
    return result


def play(binary, weightfile, models, games, gamma, depth):
    with weightfile.open("wb") as out:
        for net in models:
            for array in net:
                np.asarray(array, dtype=np.float32).tofile(out)
    batch = "".join(" ".join(map(str, (black, white, mode, *opening)))+"\n"
                    for black, white, mode, opening in games)
    output = subprocess.run([binary, weightfile, str(gamma), str(depth)], input=batch,
                            text=True, stdout=subprocess.PIPE, check=True).stdout
    records, rows = [], []
    for line in output.splitlines():
        if line.startswith("end "):
            records.append((int(line.split()[1]), rows))
            rows = []
        else:
            rows.append(np.fromstring(line, sep=" ", dtype=np.float32))
    if rows or len(records) != len(games):
        raise RuntimeError("incomplete self-play batch")
    return records


def dataset(records, method, gamma):
    xs, ys = [], []
    for winner, rows in records:
        a = np.stack(rows)
        xs.append(a[:, 3:])
        if method == "policy":
            side = 1 + np.arange(len(rows)) % 2
            z = np.where(side == winner, 1, -1) if winner else np.zeros(len(rows))
            target = z * gamma ** np.arange(len(rows)-1, -1, -1)
            ys.append(np.column_stack((target, target)))
        else:
            ys.append(a[:, 1:3])
    x, y = np.concatenate(xs), np.concatenate(ys).astype(np.float32)
    if x.shape[1] != 30 or not np.isfinite(y).all() or np.any(np.abs(y) > 1.000001):
        raise ValueError("invalid features or targets")
    return x, y


def score_arena(records):
    result = {}
    for color, name in enumerate(("black", "white"), 1):
        winners = [winner for winner, _ in records[color-1::2]]
        result[name] = [winners.count(color), winners.count(0), winners.count(3-color)]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("method", choices=["policy", "value"])
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--continue-after", type=int, default=0, help="keep earlier rounds and change subsequent batch sizes")
    parser.add_argument("--games", type=int, default=128, help="training games per round")
    parser.add_argument("--validation", type=int, default=16, help="validation games per round")
    parser.add_argument("--arena", type=int, default=50, help="held-out openings, played twice")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--depth", type=int, default=4)
    parser.add_argument("--gamma", type=float, default=.99)
    parser.add_argument("--lr", type=float, default=.0003)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if min(args.rounds, args.games, args.validation, args.arena, args.epochs, args.depth) < 1:
        parser.error("round and sample counts, epochs and depth must be positive")
    if not (0 < args.gamma <= 1 and 0 < args.lr < math.inf):
        parser.error("invalid gamma or learning rate")
    out = args.out or RUNS / ("rl-"+args.method)
    config = {k: v for k, v in vars(args).items() if k not in ("out", "rounds", "continue_after")}
    out.mkdir(parents=True, exist_ok=True)
    baseline = [load(path) for path in V3]
    current = baseline
    seen = set()
    arena = openings(random.Random(args.seed+1), seen, args.arena)
    arena_games = [(black, white, 0, op) for op in arena for black, white in [(0, 3), (2, 1)]]
    rng = random.Random(args.seed)
    mode = 1 if args.method == "policy" else 2
    with tempfile.TemporaryDirectory() as tmp:
        exe, weightfile = Path(tmp)/"selfplay", Path(tmp)/"weights.bin"
        subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-O2",
                        ROOT/"training/rl_engine.cpp", "-o", exe], check=True)
        for iteration in range(1, args.rounds+1):
            checkpoint = out / f"round-{iteration:03d}"
            if iteration <= args.continue_after and not checkpoint.exists():
                parser.error(f"missing continuation checkpoint: {checkpoint}")
            if checkpoint.exists():
                report = json.loads((checkpoint/"metrics.json").read_text())
                prior = report["config"]
                expected = dict(config)
                if iteration <= args.continue_after:
                    expected.update(games=prior["games"], validation=prior["validation"])
                if prior != expected:
                    parser.error("existing run has different settings; choose a new --out")
                openings(rng, seen, prior["games"]+prior["validation"])
                current = [load(checkpoint/(c+".npz")) for c in ("black", "white")]
                continue
            games = [(0, 1, mode, op) for op in openings(rng, seen, args.games+args.validation)]
            start = time.perf_counter()
            records = play(exe, weightfile, current+baseline, games, args.gamma, args.depth)
            x, y = dataset(records[:args.games], args.method, args.gamma)
            xv, yv = dataset(records[args.games:], args.method, args.gamma)
            generated = time.perf_counter()
            updated, metrics = [], {}
            for j, color in enumerate(("black", "white")):
                valid = (xv, yv[:, j:j+1])
                params, epoch = fit((x, y[:, j:j+1]), valid, args.epochs, args.seed+iteration,
                                    initial=current[j], learning_rate=args.lr)
                updated.append(params)
                metrics[color] = dict(best_epoch=epoch,
                                      adam_steps=min(args.epochs, epoch+10)*math.ceil(len(x)/128),
                                      valid_mse=float(np.mean(
                    (forward(xv, params)[2]-valid[1])**2)))
            fitted = time.perf_counter()
            results = play(exe, weightfile, updated+baseline, arena_games, args.gamma, args.depth)
            report = dict(config=config, round=iteration, train_positions=len(x),
                          validation_positions=len(xv), models=metrics,
                          adam_step_budget_per_net=args.epochs*math.ceil(len(x)/128),
                          selfplay_seconds=generated-start, fit_seconds=fitted-generated,
                          arena_seconds=time.perf_counter()-fitted, vs_v3_wdl=score_arena(results))
            with tempfile.TemporaryDirectory(dir=out) as staging:
                folder = Path(staging)/"checkpoint"
                folder.mkdir()
                for color, params in zip(("black", "white"), updated):
                    np.savez(folder/(color+".npz"), *params)
                (folder/"metrics.json").write_text(json.dumps(report, indent=2)+"\n")
                with (folder/"games.jsonl").open("w") as log:
                    for game, (winner, rows) in zip(games, records):
                        print(json.dumps(dict(opening=game[3], moves=[int(r[0]) for r in rows],
                                              winner=winner)), file=log)
                with (folder/"arena.jsonl").open("w") as log:
                    for game, (winner, _) in zip(arena_games, results):
                        print(json.dumps(dict(opening=game[3], learner=1 if game[0]==0 else 2,
                                              winner=winner)), file=log)
                folder.rename(checkpoint)
            print(json.dumps(report), flush=True)
            current = updated


if __name__ == "__main__":
    main()
