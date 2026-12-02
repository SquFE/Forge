"""Shared opening, checkpoint and native match routines for RL training."""
import os
import subprocess
from pathlib import Path

import numpy as np
from train import ROOT

RUNS = ROOT / "training/runs"
V3 = [RUNS / "baseline-v1/value.npz", RUNS / "baseline-v3/white-hint.npz"]


def load(path):
    with np.load(path) as archive:
        return [archive[f"arr_{i}"] for i in range(6)]


def opening_key(moves):
    # Transpose, 180-degree rotation and their composition preserve the initial colors.
    keys = []
    for transpose in (False, True):
        for rotate in (False, True):
            seq = [12*(p % 12)+p//12 if transpose else p for p in moves]
            if rotate:
                seq = [143-p for p in seq]
            keys.append(tuple(sorted(seq[::2])+sorted(seq[1::2])))
    return min(keys)


def openings(rng, seen, n):
    cells = [12*r+c for r in range(3, 9) for c in range(3, 9)
             if 12*r+c not in (65, 66, 77, 78)]
    result = []
    while len(result) < n:
        moves = rng.sample(cells, 4)
        key = opening_key(moves)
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


def build_engine(directory):
    exe = Path(directory)/"selfplay"
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-O2",
                    ROOT/"training/rl_engine.cpp", "-o", exe], check=True)
    return exe
