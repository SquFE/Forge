"""Use separate processes to preserve each engine's own table across turns."""
import sys
import json
import multiprocessing as mp
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from run import BASE, MODES, OUT, ROOT, RUN
from arena import play, starts, Rapfi, opening_key

MS=20
NODES=30000
MATCH=ROOT/'matches'/RUN


def build(name,tmp):
    src=BASE if name=='forge' else (OUT/name/'player.cpp').read_text()
    path=tmp/(name+'.cpp')
    path.write_text('#define main forge_main\n'+src+'''
#undef main
int main(){
    init(); startGame();
    int p;
    while(scanf("%d",&p)==1){
        us=1+countStones%2;
        if(p>=0) toggle(p,us);
        else {printf("%d\\n",choose(us,'''+str(MS)+''')); fflush(stdout);}
    }
}
''')
    exe=tmp/name
    subprocess.run(['c++','-std=c++17','-O2',path,'-o',exe],check=True)
    return exe


def summarize(games):
    stats={}
    for opp in ('forge','rapfi'):
        for name in (*MODES,'forge'):
            for side in [1,2]:
                tally=Counter(g['winner'] for g in games if g['us']==name and g['opponent']==opp and g['side']==side)
                if tally:
                    stats.setdefault(opp,{}).setdefault(name,[]).append([tally[side],tally[0],tally[3-side]])
    return stats


def balanced():
    path=OUT/'balanced.json'
    if path.exists():
        return json.loads(path.read_text())
    used={opening_key(o) for r in json.loads((OUT/'train.json').read_text()) for o in r}
    used.update(opening_key(o) for o in json.loads((OUT/'heldout.json').read_text()))
    teacher=Rapfi()
    cases=[]
    try:
        for seq in starts(1500,71419)[1:]:
            if opening_key(seq) in used:
                continue
            teacher.move(seq,24000)
            v=teacher.evaluation
            if v and 'M' not in v and abs(int(v))<=90:
                cases.append(seq)
                if len(cases)==24: break
    finally:
        teacher.close()
    assert len(cases)==24
    path.write_text(json.dumps(cases))
    return cases


if __name__=='__main__':
    cases=json.loads((OUT/'heldout.json').read_text())
    if '--balanced' in sys.argv:
        MS,NODES=40,60000
        MATCH=MATCH/'balanced'
        cases=balanced()
    MATCH.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        paths={n:build(n,Path(tmp)) for n in ('forge',*MODES)}
        tasks=[(paths,n,opp,s,seq,MS,NODES) for i,seq in enumerate(cases)
               for opp in (('forge','rapfi') if i<24 else ('forge',))
               for n in (*MODES,'forge') if n!=opp for s in (1,2)]
        games=[]
        with (MATCH/'arena.jsonl').open('x') as f,mp.Pool(7) as pool:
            for game in pool.imap(play,tasks):
                print(json.dumps(game,separators=(',',':')),file=f,flush=True)
                games.append(game)
                if len(games)%100==0: print(len(games),flush=True)
        stats=summarize(games)
        print(stats)
        (MATCH/'summary.json').write_text(json.dumps(stats,indent=2)+'\n')
