"""Independent matched suites for the continued models and the frozen baseline."""
import json
import multiprocessing as mp
import sys
import tempfile
import subprocess
from pathlib import Path
from advance import DEST,MATCH,LAST,OUT,ROOT
import evaluate as arena
from course import play as course_play


def course_game(task):
    paths,name,opp,s=task
    if opp=='rapfi':
        rec=course_play({'forge':paths[name]},opp,s,1500000)
        rec['us']=name
    else:
        rec=course_play(paths,name,3-s,0)
        rec['forge_start_ms']=rec.pop('start_ms')
        rec.update(us=name,opponent=opp,side=s)
    return rec


def test(names,kind,workers):
    cases=json.loads((DEST/'cases.json').read_text())
    with tempfile.TemporaryDirectory() as tmp:
        if names==["v3"]:
            names=["value"]
            parent=OUT
        else:
            parent=DEST
        arena.OUT=parent
        arena.MS=40
        paths={}
        for n in dict.fromkeys(['forge',*names]):
            if kind=='course':
                paths[n]=Path(tmp)/n
                src=ROOT/'submission/forge.cpp' if n=='forge' else parent/n/'player.cpp'
                subprocess.run(['c++','-std=c++17','-O2',src,'-o',paths[n]],check=True)
            else:
                paths[n]=arena.build(n,Path(tmp))
        with mp.Pool(workers) as pool:
            for n in names:
                file=MATCH/(kind+"-"+("v3" if parent==OUT else n)+".jsonl")
                if file.exists(): continue
                opps=['rapfi'] if n=='forge' else ['forge','rapfi']
                if kind=='course':
                    tasks=[(paths,n,o,s) for o in opps for s in (1,2)]
                    fn=course_game
                elif kind=='line':
                    tasks=[(paths,n,o,2,[52,53,88,99,63,q],arena.MS,k)
                           for o in opps for q in (41,64,76) for k in ([30000,120000,600000] if o=='rapfi' else [0])]
                    fn=arena.play
                else:
                    tasks=[(paths,n,o,s,seq,arena.MS,60000) for seq in cases[kind] for o in opps for s in (1,2)]
                    fn=arena.play
                with file.with_suffix('.part').open('w') as out:
                    for game in pool.imap(fn,tasks):
                        if parent==OUT: game["us"]="v3"
                        print(json.dumps(game,separators=(',',':')),file=out,flush=True)
                file.with_suffix('.part').rename(file)
                print(file.name,len(tasks),flush=True)


if __name__=='__main__':
    for kind in sys.argv[1].split(','):
        test(sys.argv[3:],kind,int(sys.argv[2]))
