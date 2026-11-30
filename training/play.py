"""Python reference player. Reads the course protocol from stdin."""
import argparse
import sys
import numpy as np
from board import FULL, OPENING, TOUCH, WINDOWS, bits, threats, vcf
from features import features
from train import ROOT, forward

MATE = 1000


def candidates(own, rival, width):
    empty = FULL ^ (own | rival)
    danger, _ = threats(rival, own)
    if danger:
        return list(bits(danger))
    scores = {}
    for window in WINDOWS:
        allies, enemies = window & own, window & rival
        if bool(allies) == bool(enemies):
            continue
        weight = 5 ** (allies | enemies).bit_count()
        for bit in bits(window & empty):
            scores[bit] = scores.get(bit, 0) + weight
    if len(scores) < width:
        nearby = 0
        for bit in bits(own | rival):
            nearby |= TOUCH[bit.bit_length()-1]
        for bit in bits((nearby & empty) or empty):
            scores.setdefault(bit, 0)
    return sorted(scores, key=scores.get, reverse=True)[:width]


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
    parser.add_argument("--weights", default=ROOT/"training/runs/baseline-v1/value.npz")
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--width", type=int, default=8)
    args = parser.parse_args()
    if min(args.depth, args.width) < 1:
        parser.error("depth and width must be positive")
    with np.load(args.weights) as archive:
        weights = [archive[f"arr_{i}"] for i in range(6)]
    for line in sys.stdin:
        cmd, *fields = line.split()
        if cmd == "START":
            side = int(fields[0])
            stones = list(OPENING)
            print("OK", flush=True)
        elif cmd == "PLACE":
            row, col = map(int, fields)
            stones[2-side] |= 1 << (12*row+col)
        elif cmd == "TURN":
            _, move = search(stones[side-1], stones[2-side], side, args.depth, args.width, weights)
            if not move:
                raise ValueError("TURN on a full board")
            stones[side-1] |= move
            print(*divmod(move.bit_length()-1, 12), flush=True)
        elif cmd == "END":
            break


if __name__ == "__main__":
    main()
