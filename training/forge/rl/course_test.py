"""Play the original and all four exported engines without modifying their time controls."""
from evaluate import MATCH, MODES, OUT, ROOT
from course import play
import multiprocessing as mp
from pathlib import Path
import tempfile
import subprocess
import json


def game(args):
    exes,name,side=args
    # course.play reports from the original Forge side.
    rec=play(exes,name,3-side,0)
    rec.update(us=name,opponent='forge',side=side)
    rec['forge_start_ms']=rec.pop('start_ms')
    return rec


if __name__=='__main__':
    MATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        paths={}
        for name in ('forge',*MODES):
            src=ROOT/'submission/forge.cpp' if name=='forge' else OUT/name/'player.cpp'
            paths[name]=Path(tmp)/name
            subprocess.run(['c++','-std=c++17','-O2',src,'-o',paths[name]],check=True)
        with (MATCH/'course.jsonl').open('x') as out, mp.Pool(4) as pool:
            for g in pool.imap(game,[(paths,n,s) for n in MODES for s in (1,2)]):
                print(json.dumps(g,separators=(',',':')),file=out,flush=True)
                print(g['us'],g['side'],g['winner'],flush=True)
