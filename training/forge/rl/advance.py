"""Resume from the first three Forge RL rounds, with disjoint new openings."""
import json
import tempfile
import sys
import numpy as np
from run import OUT,ROOT,HERE,compile_lib,export,collect,train,cpp,Rapfi
from arena import starts,opening_key

DEST=OUT.parent/'forge-next'
MATCH=ROOT/'matches/forge-next'
LAST={'value':12,'white':12,'zero':8,'policy':8}


def load(folder):
    with np.load(folder/'model.npz') as f:
        return [f['arr_'+str(i)] for i in range(len(f.files))]


def prepare():
    DEST.mkdir(exist_ok=True)
    MATCH.mkdir(exist_ok=True)
    seen={opening_key(o) for r in json.loads((OUT/'train.json').read_text()) for o in r}
    for path in (OUT/'heldout.json',OUT/'balanced.json',HERE.parent/'balanced.json'):
        seen.update(map(opening_key,json.loads(path.read_text())))
    pools=[o for o in starts(5000,211227)[1:] if opening_key(o) not in seen]
    sets={'train':[pools[i:i+160] for i in range(0,1440,160)],'ordinary':pools[1440:1464]}
    teacher=Rapfi()
    try:
        balanced=[]
        for o in pools[1464:]:
            teacher.move(o,24000)
            t=teacher.evaluation
            if t and 'M' not in t and abs(int(t))<=90:
                balanced.append(o)
            if len(balanced)==24: break
        assert len(balanced)==24
        sets['balanced']=balanced
    finally:
        teacher.close()
    (DEST/'cases.json').write_text(json.dumps(sets))


def policy_batch(task):
    from run import ct,ptr
    path,openings=task
    lib=ct.CDLL(path)
    buf=np.empty(1617,'f')
    lib.setup(ptr(buf))
    return collect(lib,openings,'policy',None,None)


def run(mode):
    cases=json.loads((DEST/'cases.json').read_text())['train']
    params=load(OUT/('value' if mode=='white' else mode)/'3')
    if mode=='zero':
        from residual import initialize,render,optimize
        params+=initialize()
    teacher=Rapfi() if mode=='zero' else None
    try:
        for r in range(4,LAST[mode]+1):
            folder=DEST/mode/str(r)
            folder.mkdir(exist_ok=True,parents=True)
            if (folder/'metrics.json').exists():
                params=load(folder)
                continue
            src=render(params) if mode=='zero' else export(params,mode=='white')
            with tempfile.TemporaryDirectory() as tmp:
                lib,_=compile_lib(src,tmp)
                if mode=='policy':
                    import multiprocessing as mp
                    # Multiples of ten preserve the validation split.
                    batch=cases[r-4]
                    with mp.Pool(8,maxtasksperchild=1) as pool:
                        chunks=pool.map(policy_batch,[(lib._name,batch[i:i+20]) for i in range(0,len(batch),20)])
                    games=[g for gs,_ in chunks for g in gs]
                    rows=[x for _,xs in chunks for x in xs]
                else:
                    games,rows=collect(lib,cases[r-4],'zero' if teacher else 'value',teacher,np.random.default_rng(7123+r))
            if mode=='white':
                # Black stays frozen. Use only white search targets.
                rows=[x for x in rows if x[1]==2]
                for g in games:
                    g['targets']=[t for t in g['targets'] if t[0]%2]
            new,metrics=train(params[:7],rows,'value',7123+r)
            if teacher:
                new+=optimize(params,rows,metrics,r)
            params=new
            del rows
            np.savez(folder/'model.npz',*params)
            (folder/'games.jsonl').write_text(''.join(json.dumps(g,separators=(',',':'))+'\n' for g in games))
            (folder/'metrics.json').write_text(json.dumps(metrics,indent=2)+'\n')
            print(mode,r,metrics,flush=True)
        (DEST/mode/'player.cpp').write_text(render(params) if teacher else export(params,mode=='white'))
    finally:
        if teacher: teacher.close()


if __name__=='__main__':
    if sys.argv[1]=='prepare': prepare()
    else: run(sys.argv[1])
