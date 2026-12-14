"""Recalculate terminal results using independent five-cell windows and check paired games."""
import json
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from rapfi import ROOT, INITIAL

sys.path.insert(0, str(ROOT/'training'))
from board import WINDOWS

HERE = Path(__file__).resolve().parent
MATCHES = ROOT/'matches/forge'


def replay(g):
    seq = g['moves']
    opening = g['opening']
    assert seq[:len(opening)]==opening and len(seq)<=140
    boards = [0,0]
    last = 0
    for i, p in enumerate(INITIAL+seq):
        assert 0<=p<144 and not (1<<p)&(boards[0]|boards[1]) and last==0
        boards[i%2] |= 1<<p
        if any(boards[i%2]&w==w for w in WINDOWS):
            last = 1+i%2
    assert last==g['winner'] and (last or len(seq)==140)
    for i, times in enumerate(g['times']):
        assert len(times)==len(seq[len(opening)+i::2])
    if 'start_ms' in g:
        t = g['times'][g['side']-1]
        assert g['start_ms']<1000 and max(t)<2000 and sum(t)+g['start_ms']<90000


def games():
    total = 0
    for path in sorted(MATCHES.rglob('*.jsonl')):
        pairs = defaultdict(list)
        results = defaultdict(Counter)
        for line in path.read_text().splitlines():
            game = json.loads(line)
            replay(game)
            total += 1
            name, side = game['opponent'], game['side']
            pairs[name,tuple(game['opening'])].append(side)
            results[name,side][game['winner']] += 1
        assert all(sorted(v)==[1,2] for v in pairs.values())
        assert len(pairs)=={'paired':100, 'balanced':48,'ablation':48,
                            'pns-rapfi':25,'pns-balanced':24,'course':3,'recheck':3}[path.stem]
        for (name,s), tally in results.items():
            print(path.relative_to(MATCHES),name,s,tally[s],tally[0],tally[3-s])
    print('Checked',total,'games')


def tactics(exe):
    cases = json.loads((HERE/'tactics.json').read_text())
    inp = ''.join(f"{c['side']} {c['board']}\n" for c in cases)
    proc = subprocess.run([exe,'puzzles'],input=inp,capture_output=True,text=True,check=True)
    answers = list(map(int,proc.stdout.split()))
    assert len(answers)==len(cases)
    for case, q in zip(cases,answers):
        assert q in case['answers'], (q,case)
    print('Passed',Counter(c['kind'] for c in cases))


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp)/'test'
        subprocess.run(['c++','-std=c++17','-O2',HERE/'test.cpp','-o',exe],check=True)
        subprocess.run([exe],check=True)
        tactics(exe)
    games()
