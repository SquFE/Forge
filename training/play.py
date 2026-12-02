"""Python reference player. Reads the course protocol from stdin."""
import argparse
import json
import sqlite3
import sys
import time
from functools import lru_cache
from pathlib import Path
import numpy as np
from board import FULL, LINES, OPENING, bits, threats, vcf
from features import features
from train import ROOT, forward

MATE = 1000


@lru_cache(maxsize=65536)
def line_moves(line):
    """Per empty cell: best window, unique winning replies, open-three extension."""
    n = len(line)
    best, replies, threes = [0]*n, [0]*n, [False]*n
    for start in range(n-4):
        window = line[start:start+5]
        if "2" in window or "1" not in window:
            continue
        holes = [start+i for i, value in enumerate(window) if value == "0"]
        for i in holes:
            best[i] = max(best[i], 5**(5-len(holes)))
        if len(holes) == 2:
            a, b = holes
            replies[a] |= 1 << b
            replies[b] |= 1 << a
    # After playing either inner hole, the other creates a straight open four.
    for start in range(n-5):
        middle = line[start+1:start+5]
        if line[start] == line[start+5] == "0" and middle.count("1") == 2 and middle.count("0") == 2:
            for i, value in enumerate(middle, start+1):
                if value == "0":
                    threes[i] = True
    return [(i, best[i], replies[i].bit_count(), threes[i]) for i in range(n) if best[i]]


def attack_rank(stats):
    score, wins, four_dirs, three_dirs = stats
    if wins >= 2:
        tier = 6 if three_dirs else 5
    elif four_dirs:
        tier = 4 if three_dirs else 3
    else:
        tier = min(2, three_dirs)
    return tier, score


def candidates(own, rival, width):
    danger, _ = threats(rival, own)
    if danger:
        return list(bits(danger))
    board = ["0"] * 144
    for color, stones in (("1", own), ("2", rival)):
        for bit in bits(stones):
            board[bit.bit_length()-1] = color
    stats = [[[0,0,0,0] for _ in board] for _ in range(2)]
    for group in LINES:
        for cells in group:
            line = "".join(board[i] for i in cells)
            for side, view in enumerate((line, line.translate(SWAP))):
                for offset, window, replies, three in line_moves(view):
                    row = stats[side][cells[offset]]
                    row[0] += window
                    row[1] += replies
                    row[2] += int(replies > 0)
                    row[3] += int(three and not replies)
    def priority(bit):
        cell = bit.bit_length()-1
        attack, a = attack_rank(stats[0][cell])
        defense, d = attack_rank(stats[1][cell])
        return max(attack, defense), attack, defense, a+d
    return sorted(bits(FULL ^ (own | rival)), key=priority, reverse=True)[:width]


SWAP = str.maketrans("12", "21")


def search(own, rival, side, depth, width, weights, alpha=-MATE, beta=MATE, ply=0):
    if (own | rival) == FULL:
        return 0, 0
    move, length = vcf(own, rival)
    if length:
        return MATE - ply - length, move
    danger, _ = threats(rival, own)
    if danger.bit_count() > 1:
        return -MATE + ply + 2, danger & -danger
    if depth <= 0 and not danger:
        value = forward(features(own, rival, side), weights)[2].item()
        return value, 0
    best, chosen = -MATE, 0
    for move in candidates(own, rival, width):
        score, _ = search(rival, own | move, 3-side, depth-1, width, weights,
                          -beta, -alpha, ply+1)
        score = -score
        if score > best:
            best, chosen = score, move
        alpha = max(alpha, best)
        if alpha >= beta:
            break
    return best, chosen


def main():
    parser = argparse.ArgumentParser()
    model = parser.add_mutually_exclusive_group()
    model.add_argument("--rl-checkpoint", type=Path, help="RL round directory with black.npz and white.npz")
    model.add_argument("--weights", help="Explicit weight override for either color")
    parser.add_argument("--version", choices=("baselineV2","baselineV3","baselineV4"), default="baselineV2")
    parser.add_argument("--depth", type=int, default=4)
    parser.add_argument("--opening", type=int, nargs="*", default=[], help="Opening book moves after the four initial stones")
    parser.add_argument("--match-cache", help="Fresh per-run SQLite file for the match harness")
    parser.add_argument("--width", type=int, default=8)
    args = parser.parse_args()
    if min(args.depth, args.width) < 1:
        parser.error("depth and width must be positive")
    initial = list(OPENING)
    for ply, cell in enumerate(args.opening):
        if not 0 <= cell < 144 or ((initial[0] | initial[1]) >> cell) & 1:
            parser.error("illegal opening move")
        initial[ply % 2] |= 1 << cell
    cache = sqlite3.connect(args.match_cache) if args.match_cache else None
    if cache:
        cache.execute("CREATE TABLE IF NOT EXISTS moves (position TEXT PRIMARY KEY, cell INTEGER, ms REAL)")
    for line in sys.stdin:
        cmd, *fields = line.split()
        if cmd == "START":
            side = int(fields[0])
            path = "baseline-v3/white-hint.npz" if args.version == "baselineV3" and side == 2 else "baseline-v1/value.npz"
            if args.version == "baselineV4":
                path = "baseline-v4/value.npz"
            weights_path = args.weights or ROOT/"training/runs"/path
            if args.rl_checkpoint:
                weights_path = args.rl_checkpoint/("black.npz" if side == 1 else "white.npz")
            with np.load(weights_path) as archive:
                weights = [archive[f"arr_{i}"] for i in range(6)]
            stones = initial.copy()
            print("OK", flush=True)
        elif cmd == "PLACE":
            row, col = map(int, fields)
            stones[2-side] |= 1 << (12*row+col)
        elif cmd == "TURN":
            key = f"{side}:{stones[0]:x}:{stones[1]:x}"
            saved = cache.execute("SELECT cell, ms FROM moves WHERE position=?", (key,)).fetchone() if cache else None
            if saved:
                cell, ms = saved
                move = 1 << cell
            else:
                start = time.perf_counter()
                _, move = search(stones[side-1], stones[2-side], side, args.depth, args.width, weights)
                ms = 1000 * (time.perf_counter() - start)
                if cache and move:
                    cache.execute("INSERT INTO moves VALUES (?, ?, ?)", (key, move.bit_length()-1, ms))
                    cache.commit()
            if not move:
                raise ValueError("TURN on a full board")
            stones[side-1] |= move
            print(*divmod(move.bit_length()-1, 12), flush=True)
            if cache:
                print(json.dumps({"ms": ms}), flush=True)
        elif cmd == "END":
            break


if __name__ == "__main__":
    main()
