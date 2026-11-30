"""12x12 freestyle rules and bounded continuous-four proofs. Moves are row-major."""
from functools import lru_cache

SIZE = 12
CELLS = 144
FULL = (1 << CELLS) - 1
OPENING = ((1 << 66) | (1 << 77), (1 << 65) | (1 << 78))
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))


def inside(r, c):
    return 0 <= r < SIZE and 0 <= c < SIZE


def lines(dr, dc):
    for r in range(SIZE):
        for c in range(SIZE):
            if inside(r - dr, c - dc):
                continue
            line = []
            rr, cc = r, c
            while inside(rr, cc):
                line.append(SIZE * rr + cc)
                rr += dr
                cc += dc
            if len(line) >= 5:
                yield tuple(line)


LINES = [list(lines(*direction)) for direction in DIRECTIONS]
WINDOWS = [sum(1 << i for i in line[j:j+5]) for group in LINES
           for line in group for j in range(len(line) - 4)]
TOUCH = [sum(1 << (r*SIZE+c) for r in range(i//SIZE-1, i//SIZE+2)
             for c in range(i%SIZE-1, i%SIZE+2) if inside(r, c) and r*SIZE+c != i)
         for i in range(CELLS)]


def bits(mask):
    while mask:
        bit = mask & -mask
        yield bit
        mask ^= bit


def decode(board):
    if len(board) != CELLS or set(board) - set("012"):
        raise ValueError("expected 144 cells encoded as 0, 1, 2")
    return tuple(sum(1 << i for i, c in enumerate(board) if c == color) for color in "12")


@lru_cache(maxsize=32768)
def threats(own, rival):
    """Return distinct winning points and pairs of empty cells that can create a four."""
    wins = fours = 0
    for window in WINDOWS:
        if rival & window:
            continue
        holes = window & ~own
        count = holes.bit_count()
        if count == 1:
            wins |= holes
        elif count == 2:
            fours |= holes
    return wins, fours


@lru_cache(maxsize=32768)
def vcf(own, rival, limit=5):
    """(first move bit, guaranteed plies), or (0, 0) for unknown."""
    wins, candidates = threats(own, rival)
    if wins:
        return wins & -wins, 1
    if limit < 3:
        return 0, 0
    danger, _ = threats(rival, own)
    if danger.bit_count() > 1:
        return 0, 0
    if danger:
        candidates &= danger
    best = (0, 0)
    for move in bits(candidates):
        attack = own | move
        replies, _ = threats(attack, rival)
        if replies.bit_count() >= 2:
            return move, 3
        if replies and limit >= 5:
            # No immediate rival win. Its only survival move occupies this square.
            _, length = vcf(attack, rival | replies, limit - 2)
            if length and (not best[1] or length + 2 < best[1]):
                best = move, length + 2
    return best
