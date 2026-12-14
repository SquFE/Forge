"""Full-budget tests with unmodified binaries, stdin/stdout and the actual initial board."""
import argparse
import json
import subprocess
import tempfile
import time
from pathlib import Path
from rapfi import ROOT, Rapfi, INITIAL, won


class Course:
    def __init__(self, exe, side):
        self.p = subprocess.Popen([exe], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        start = time.perf_counter()
        print('START', side, file=self.p.stdin, flush=True)
        assert self.p.stdout.readline().strip() == 'OK'
        self.start_ms = round(1000*(time.perf_counter()-start), 2)

    def move(self, seq, nodes):
        if seq:
            print('PLACE', *divmod(seq[-1],12), file=self.p.stdin)
        print('TURN', file=self.p.stdin, flush=True)
        x,y = map(int,self.p.stdout.readline().split())
        assert 0<=x<12 and 0<=y<12
        return 12*x+y

    def close(self):
        print('END 0', file=self.p.stdin, flush=True)
        assert self.p.wait(timeout=5)==0


def play(exes, opp, side, nodes):
    names = ['forge',opp] if side==1 else [opp,'forge']
    players = [Rapfi() if name=='rapfi' else Course(exes[name],i+1) for i,name in enumerate(names)]
    seq, times, winner = [], [[],[]], 0
    try:
        while len(seq)<140:
            s=len(seq)%2
            start=time.perf_counter()
            q=players[s].move(seq,nodes)
            times[s].append(round((time.perf_counter()-start)*1000,2))
            assert q not in INITIAL+seq
            seq.append(q)
            if won(INITIAL+seq):
                winner=s+1
                break
    finally:
        for player in players:
            player.close()
    return dict(us='forge',opponent=opp,side=side,opening=[],moves=seq,winner=winner,times=times,
                nodes=nodes if opp=='rapfi' else None,start_ms=players[side-1].start_ms)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('out',type=Path)
    ap.add_argument('--nodes',type=int,default=1500000)
    ap.add_argument('--vs',nargs='+',default=['pnsVct','policyRound8','rapfi'])
    args=ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp, args.out.open('x') as f:
        exes={}
        for name in ['forge']+args.vs:
            if name!='rapfi':
                exes[name]=Path(tmp)/name
                subprocess.run(['c++','-O2','-std=c++17',ROOT/'submission'/(name+'.cpp'),'-o',exes[name]],check=True)
        for opp in args.vs:
            for side in [1,2]:
                g=play(exes,opp,side,args.nodes)
                print(json.dumps(g,separators=(',',':')),file=f,flush=True)
                print(opp,side,g['winner'],len(g['moves']),sum(g['times'][side-1]),flush=True)
