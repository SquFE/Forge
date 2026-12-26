"""Four independent iterations starting with the frozen embedded Forge."""
import os
import ctypes as ct
import json
import multiprocessing as mp
import subprocess
import sys
import tempfile
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from arena import starts, ROOT, INITIAL, won, Rapfi
from fit import cpp, fit, forward

BASE = (ROOT/'submission/forge.cpp').read_text()
RUN = os.environ.get('FORGE_RUN','forge-rl')
OUT = ROOT/'training/runs'/RUN
MODES = ('policy','value','zero','white')
SHAPES = [(2,40),(30,32),(32,),(32,16),(16,),(16,1),(1,)]


def weights(buf):
    result=[]
    i=0
    for shape in SHAPES:
        n=int(np.prod(shape))
        result.append(buf[i:i+n].reshape(shape).copy())
        i+=n
    return result


def export(params,white):
    data = '{'+',\n'.join(map(cpp,params[:5]+[params[5].ravel(),params[6][0]]))+'}'
    start,tail=BASE.split('const Model model=')
    if white:
        src=BASE.replace('float evaluate(int s) {','const Model specialist='+data+';\nfloat evaluate(int s) {\n    const Model &net=us==2?specialist:model;')
        a,b=src.split('const Model &net=')
        c,d=b.split('array<float,4> joint')
        return a+'const Model &net='+c.replace('model.','net.')+'array<float,4> joint'+d
    return start+'const Model model='+data+';\nconst Opening book[]='+tail.split('const Opening book[]=')[1]


def ptr(a):
    return ct.c_void_p(a.ctypes.data)


def compile_lib(src,tmp):
    # Self-play switches root colors in a single engine. Keep the two
    # evaluation functions' transposition scores separate.
    if 'const Model specialist=' in src:
        src=src.replace('return hashKey^','return (us==2?0x431b8f12bc0d89daULL:0ULL)^hashKey^')
    path=Path(tmp)/'player.cpp'
    path.write_text('#define main forge_main\n'+src+'\n#undef main\n'+(HERE/'driver.cpp').read_text())
    so=path.with_suffix('.so')
    subprocess.run(['c++','-O2','-std=c++17','-shared','-fPIC',path,'-o',so],check=True)
    lib=ct.CDLL(str(so))
    buf=np.empty(1617,'f')
    lib.setup(ptr(buf))
    return lib,weights(buf)


def collect(lib,cases,mode,teacher,rng):
    zero=mode=='zero'
    rows=[]; games=[]
    for index,opening in enumerate(cases):
        lib.resetGame()
        seq=list(opening)
        for i,p in enumerate(seq):
            lib.put(p,1+i%2)
        winner=0
        records=[]
        while len(seq)<140:
            s=1+len(seq)%2
            x=np.empty(30,'f')
            a=np.empty((144,40) if zero else 0,'f')
            mask=np.empty(144,'f')
            pi=np.zeros(144,'f')
            v=np.array([np.nan],'f')
            q=lib.step(s,int(zero),*map(ptr,(x,a,mask,pi,v)))
            if q<0:
                raise RuntimeError('No complete search depth')
            if np.isfinite(v[0]):
                estimate=float(v[0])
                teach=None
                if zero:
                    if not pi.sum():
                        pi[q]=1
                    pi/=pi.sum()
                    if len(seq)<12 and abs(estimate)<.98 and rng.random()<.35:
                        q=int(rng.choice(144,p=pi))
                    teacher.move(seq,3000)
                    t=teacher.evaluation
                    if t and t!='VAL_NONE':
                        teach=(1 if t.startswith('+') else -1) if 'M' in t else float(np.tanh(int(t)/400))
                if mode!='white' or s==2:
                    records.append((len(seq),s,x,a,mask,pi,estimate,teach))
            assert 0<=q<144 and q not in INITIAL+seq
            lib.put(q,s)
            seq.append(q)
            if won(INITIAL+seq):
                winner=s
                break
        logs=[]
        for ply,s,x,a,mask,pi,v,t in records:
            z=(0 if not winner else 1 if winner==s else -1)
            mc=z*.99**(len(seq)-1-ply)
            target=dict(policy=mc,value=.99*v,white=mc,zero=.5*z+.3*v+.2*(v if t is None else t))[mode]
            rows.append((index%10==0,s,x,a,mask,pi,target))
            rec=[ply,round(target,6),round(v,6)]
            if zero:
                rec.extend([t,{int(p):round(float(pi[p]),6) for p in np.flatnonzero(pi)}])
            logs.append(rec)
        games.append(dict(opening=opening,moves=seq,winner=winner,valid=index%10==0,targets=logs))
    return games,rows


def optimize_policy(w,rows,rng):
    a=np.stack([r[3] for r in rows])
    mask=np.stack([r[4] for r in rows])
    y=np.stack([r[5] for r in rows])
    valid=np.array([r[0] for r in rows])
    def loss_grad(i):
        logits=np.einsum('ijk,k->ij',a[i],w)+mask[i]
        logp=logits-logits.max(1,keepdims=True)
        logp-=np.log(np.exp(logp).sum(1,keepdims=True))
        return float(-(y[i]*logp).sum()/len(i)), np.einsum('ij,ijk->k',np.exp(logp)-y[i],a[i])/len(i)
    check=np.flatnonzero(valid)
    before=best=loss_grad(check)[0]
    keep=w.copy()
    for _ in range(10):
        order=rng.permutation(np.flatnonzero(~valid))
        for start in range(0,len(order),64):
            w-=.04*loss_grad(order[start:start+64])[1]
        loss=loss_grad(check)[0]
        if loss<best:
            best,keep=loss,w.copy()
    return keep,[before,best]


def train(params,rows,mode,seed):
    valid=np.array([r[0] for r in rows])
    x=np.stack([r[2] for r in rows])
    y=np.array([r[-1] for r in rows],'f')[:,None]
    mu=x[~valid].mean(0)
    sd=x[~valid].std(0).clip(.25)
    net=[a.copy() for a in params[1:]]
    net[1]+=np.einsum('i,ij->j',mu,net[0])
    net[0]*=sd[:,None]
    tr,va=[((x[g]-mu)/sd,y[g]) for g in (~valid,valid)]
    mse=lambda m:float(np.mean((forward(va[0],m)[2]-va[1])**2))
    before=mse(net)
    fit_net,epoch=fit(tr,va,12,seed,initial=net,learning_rate=.00035)
    metrics=dict(train=len(tr[0]),valid=len(va[0]),epoch=epoch,mse=[before,mse(fit_net)])
    if epoch:
        fit_net[0]/=sd[:,None]
        fit_net[1]-=np.einsum('i,ij->j',mu,fit_net[0])
    else:
        fit_net=params[1:]
    w=params[0].copy()
    if mode=='zero':
        for s in (1,2):
            w[s-1],metrics['ce'+str(s)]=optimize_policy(w[s-1],[r for r in rows if r[1]==s],np.random.default_rng(seed))
    result=[w,*fit_net]
    assert all(np.isfinite(a).all() for a in result)
    assert abs(float(np.mean((forward(x[valid],fit_net)[2]-y[valid])**2))-metrics['mse'][1])<1e-5
    return result,metrics


def run(mode):
    src=BASE
    params=None
    teacher=Rapfi() if mode=='zero' else None
    try:
        for r,cases in enumerate(json.loads((OUT/'train.json').read_text()),1):
            folder=OUT/mode/str(r)
            folder.mkdir(parents=True,exist_ok=True)
            if (folder/'metrics.json').exists():
                with np.load(folder/'model.npz') as f:
                    params=[f[f'arr_{i}'] for i in range(7)]
                src=export(params,mode=='white')
                continue
            seed=7123+r
            with tempfile.TemporaryDirectory() as tmp:
                lib,base=compile_lib(src,tmp)
                if params is None:
                    params=base
                games,rows=collect(lib,cases,mode,teacher,np.random.default_rng(seed))
            params,metrics=train(params,rows,mode,seed)
            del rows
            np.savez(folder/'model.npz',*params)
            (folder/'games.jsonl').write_text(''.join(json.dumps(g,separators=(',',':'))+'\n' for g in games))
            (folder/'metrics.json').write_text(json.dumps(metrics,indent=2)+'\n')
            src=export(params,mode=='white')
            print(mode,r,metrics,flush=True)
        (OUT/mode/'player.cpp').write_text(src)
    finally:
        if teacher: teacher.close()


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    seq=starts(3*160+48,612142)[1:]
    (OUT/'train.json').write_text(json.dumps([seq[i:i+160] for i in range(0,480,160)]))
    (OUT/'heldout.json').write_text(json.dumps(seq[480:]))
    with mp.get_context('spawn').Pool(4) as pool:
        pool.map(run,MODES)
