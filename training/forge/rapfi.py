"""Local Piskvork adapter. Coordinates everywhere else are 12*row+column."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INITIAL = [66, 65, 77, 78]


def won(seq):
    side = set(seq[::-2])
    r, c = divmod(seq[-1], 12)
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        n = 1
        for sign in (-1, 1):
            a, b = r + sign*dr, c + sign*dc
            while 0 <= a < 12 and 0 <= b < 12 and 12*a+b in side:
                n += 1
                a, b = a + sign*dr, b + sign*dc
        if n >= 5:
            return True
    return False


class Rapfi:
    def __init__(self):
        self.proc = subprocess.Popen([ROOT/'.local/build/pbrain-rapfi'], text=True,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.send('START 12')
        self.read('OK')
        self.send('INFO THREAD_NUM 1\nINFO RULE 0\nINFO TIMEOUT_TURN 2000')

    def send(self, text):
        print(text, file=self.proc.stdin, flush=True)

    def read(self, pattern):
        self.evaluation = None
        for line in self.proc.stdout:
            if re.fullmatch(pattern, line.strip()):
                return line.strip()
            m = re.search(r'\bEval (\S+)', line)
            if m:
                self.evaluation = m[1]
            if line.startswith(('ERROR', 'UNKNOWN')) or 'disabled' in line:
                raise RuntimeError(line)
        raise RuntimeError('Rapfi exited early')

    def move(self, moves, nodes):
        seq = INITIAL + moves
        data = [f'{p%12},{p//12},{1+(len(seq)-i)%2}' for i, p in enumerate(seq)]
        self.send(f'INFO MAX_NODE {nodes}\nBOARD\n' + '\n'.join(data) + '\nDONE')
        x, y = map(int, self.read(r'\d+,\d+').split(','))
        if not (0 <= x < 12 and 0 <= y < 12 and 12*y+x not in seq):
            raise ValueError((seq, x, y))
        return 12*y+x

    def close(self):
        self.send('END')
        self.proc.wait(timeout=10)
