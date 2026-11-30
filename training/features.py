"""Version 1: 30 side-relative features, shared by fitting and search."""
from collections import defaultdict
from functools import lru_cache
from itertools import combinations
import numpy as np
from board import CELLS, FULL, LINES, TOUCH, bits

CAP = np.array([1, 2, 4, 4, 6, 8])
WEIGHTS = np.array([0, 6000, 1200, 400, 120, 40])
CENTER = [22 - abs(2*(i//12)-11) - abs(2*(i%12)-11) for i in range(CELLS)]


@lru_cache(maxsize=65536)
def line_shapes(line):
    """Group five-cell windows by their actual stones; count each formation once."""
    extensions = defaultdict(set)
    for start in range(len(line) - 4):
        window = line[start:start+5]
        if "2" in window:
            continue
        stones = frozenset(start+i for i, c in enumerate(window) if c == "1")
        if len(stones) >= 2:
            extensions[stones].update(start+i for i, c in enumerate(window) if c == "0")

    counts = [0]*6
    stronger = set()
    for stones in sorted(extensions, key=len, reverse=True):
        if stones in stronger:
            continue
        holes = extensions[stones]
        # A shorter window inside the same four must not also produce a three.
        if len(stones) >= 3:
            for n in range(2, len(stones)):
                stronger.update(frozenset(part) for part in combinations(stones, n))
        size = len(stones)
        if size == 5:
            counts[0] += 1
        elif size == 4:
            counts[1 if len(holes) >= 2 else 2] += 1
        elif size == 3:
            # An open three can extend to four consecutive stones with both ends empty.
            open_three = False
            for hole in holes:
                four = stones | {hole}
                low, high = min(four), max(four)
                if (high-low == 3 and low > 0 and high+1 < len(line)
                        and line[low-1] == line[high+1] == "0"):
                    open_three = True
                    break
            counts[3 if open_three else 4] += 1
        else:
            low, high = min(stones), max(stones)
            if high-low <= 2 and low > 0 and high+1 < len(line) and line[low-1] == line[high+1] == "0":
                counts[5] += 1
    return counts


def features(own, rival, side):
    empty = FULL ^ (own | rival)
    board = ["0"] * CELLS
    extras = []
    for color, stones in enumerate((own, rival), start=1):
        position = frontier = 0
        for bit in bits(stones):
            cell = bit.bit_length()-1
            board[cell] = str(color)
            position += CENTER[cell]
            frontier |= TOUCH[cell]
        extras.append((position / 1000, stones.bit_count()/CELLS, (frontier & empty).bit_count()/CELLS))
    swap = str.maketrans("12", "21")
    counts = np.zeros((2, 4, 6), dtype=int)
    for d, group in enumerate(LINES):
        for indices in group:
            line = "".join(board[i] for i in indices)
            counts[0,d] += line_shapes(line)
            counts[1,d] += line_shapes(line.translate(swap))
    total = counts.sum(axis=1)
    dirs = np.clip((counts[0]-counts[1]) @ WEIGHTS / 2500, -1, 1)
    flags = []
    for s in (0, 1):
        _, open4, four, three, _, _ = total[s]
        flags.extend((open4 > 0, four > 0 and three > 0,
                      three >= 2 and not total[1-s,1:3].any()))
    return np.asarray([*(np.minimum(total,CAP)/CAP).ravel(), *sorted(dirs, reverse=True),
                       *np.asarray(extras).T.ravel(), *flags,
                       (own|rival).bit_count()/CELLS, side == 1], dtype=np.float32)
