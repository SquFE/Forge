"""Paired arena. Play from the course start or from unseen central extensions."""
import argparse
import gzip
import json
import multiprocessing as mp
import random
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

from rapfi import ROOT, INITIAL, Rapfi, won
sys.path.insert(0, str(ROOT/'training'))
from rl_common import openings, opening_key

HERE = Path(__file__).resolve().parent


def build(name, tmp, ms):
    exe = tmp/name
    src = ROOT/'submission'
    flags = []
    if name in ('forge','no_puct','no_vct'):
        if name!='forge':
            flags.append('-D'+name.upper())
        body = (src/'forge.cpp').read_text()
        begin = 'startGame();'
        move = f'choose(s,{ms})'
        put = 'toggle(p,1+i%2);'
    elif name == 'puct':
        path = ROOT/'training/alternatives/puct_mcts.cpp'
        body = path.read_text().replace('milliseconds(100)', f'milliseconds({ms})')
        flags += ['-I',str(path.parent)]
        begin = 'if(!weights("training/runs/candidate-trial/weights.bin")) return 2; start_game();'
        put = 'change(p,1+i%2,1);'
        move = 'puct_move(cells,s)'
    else:
        body = (src/('pnsVct.cpp' if name=='pns' else 'policyRound8.cpp')).read_text()
        var = 'move_budget' if name=='pns' else 'budget'
        old = next(l for l in body.splitlines() if 'long long '+var+'=' in l)
        body = body.replace(old, f'long long {var}={ms};')
        begin = 'start_game();'
        put = 'change(p,1+i%2,1);'
        move = 'me=s, solve()'
    code = tmp/(name+'.cpp')
    prefix = '' if name=='puct' else '#define main old_main\n'
    code.write_text(prefix+body+'\n#undef main\n'+'''
int main(){
    init();
    '''+begin+'''
    int p,n=0;
    while(scanf("%d",&p)==1){
        if(p>=0){int i=n++; '''+put+''' continue;}
        int s=1+n%2;
        char cells[M];
        for(int j=0;j<M;++j) cells[j]='0'+board[j];
        printf("%d\\n",('''+move+'''));
        fflush(stdout);
    }
}
''')
    subprocess.run(['c++','-O2','-std=c++17',*flags,code,'-o',exe],check=True)
    return exe


class Player:
    def __init__(self, exe):
        self.proc = subprocess.Popen([exe],cwd=ROOT,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        self.last = 0

    def move(self, moves, nodes):
        print(*moves[self.last:], -1, file=self.proc.stdin, flush=True)
        self.last = len(moves)
        return int(self.proc.stdout.readline())

    def close(self):
        self.proc.stdin.close()
        if self.proc.wait(timeout=5):
            raise RuntimeError('Player failed')


def play(task):
    paths, us, opp, side, opening, ms, nodes = task
    names = [us, opp] if side==1 else [opp, us]
    players = [Rapfi() if n=='rapfi' else Player(paths[n]) for n in names]
    seq, times, winner = list(opening), [[], []], 0
    try:
        while len(seq)<140:
            s = len(seq)%2
            start = time.perf_counter()
            p = players[s].move(seq, nodes)
            times[s].append(round((time.perf_counter()-start)*1000, 2))
            if not 0<=p<144 or p in INITIAL+seq:
                raise ValueError((names, seq, p))
            seq.append(p)
            if won(INITIAL+seq):
                winner = s+1
                break
    finally:
        for player in players:
            player.close()
    return dict(us=us, opponent=opp, side=side, ms=ms, nodes=nodes if opp=='rapfi' else None,
                opening=opening, moves=seq, winner=winner, times=times)


def starts(n, seed):
    seen = set()
    for line in gzip.open(HERE/'labels.jsonl.gz'):
        rows = json.loads(line)['rows']
        if rows:
            seen.add(opening_key(rows[0][0][:4]))
    for line in json.loads((HERE/'book.json').read_text()):
        for moves, q, _ in line:
            if len(moves)>=4:
                seen.add(opening_key(moves[:4]))
    return [[]]+openings(random.Random(seed), seen, n)


def report(games):
    for name in sorted({g['opponent'] for g in games}):
        for side in (1,2):
            data = [g for g in games if g['opponent']==name and g['side']==side]
            tally = Counter(g['winner'] for g in data)
            print(name, side, tally[side], tally[0], tally[3-side], flush=True)


if __name__ == '__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('out', type=Path)
    ap.add_argument('--us', choices=['forge','policy','pns','puct'], default='forge')
    ap.add_argument('--vs', nargs='+', choices=['policy','pns','puct','rapfi','no_puct','no_vct'], default=['rapfi'])
    ap.add_argument('--ms',type=int,default=40)
    ap.add_argument('--nodes',type=int,default=60000)
    ap.add_argument('--pairs',type=int,default=24,help='extra openings in addition to the official start')
    ap.add_argument('--openings',type=Path,help='override opening list, including the starting position if desired')
    ap.add_argument('--seed',type=int,default=41229)
    ap.add_argument('--workers',type=int,default=6)
    args=ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        paths = {name:build(name, Path(tmp), args.ms) for name in [args.us]+args.vs if name!='rapfi'}
        cases = json.loads(args.openings.read_text()) if args.openings else starts(args.pairs,args.seed)
        tasks = [(paths,args.us,name,s,seq,args.ms,args.nodes) for seq in cases
                 for name in args.vs for s in (1,2)]
        games = []
        with args.out.open('x') as out, mp.Pool(args.workers) as pool:
            for game in pool.imap(play,tasks):
                games.append(game)
                print(json.dumps(game,separators=(',',':')), file=out, flush=True)
                if len(games)%20==0:
                    print(len(games), flush=True)
        report(games)
