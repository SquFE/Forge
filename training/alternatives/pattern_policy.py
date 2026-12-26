"""Supervised, symmetry-tied directional pattern policy; all legal cells receive logits."""
import json
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'training/runs/alternatives'
DIRS=((0,1),(1,0),(1,1),(1,-1))
# Base four alphabet: empty, own, opponent, edge. Eight neighbours per line.
idx=np.full((144,4,8),144,dtype=int)
for p in range(144):
    for j,(dx,dy) in enumerate(DIRS):
        for k,t in enumerate((-4,-3,-2,-1,1,2,3,4)):
            x,y=p//12+t*dx,p%12+t*dy
            if 0<=x<12 and 0<=y<12:idx[p,j,k]=12*x+y
powers=4**np.arange(8)
def encode(board,side):
    view=np.r_[np.where(board==0,0,np.where(board==side,1,2)),3]
    local=view[idx]
    return np.minimum(local@powers,local@powers[::-1]).astype('uint16')

def choose(board,side,weights,legal=0):
    features=encode(board,side)
    score=weights[features].sum(axis=1)
    if legal:
        return int(np.argmax(np.where([legal>>p & 1 for p in range(144)],score,-np.inf)))
    # Terminal moves override the learned distribution.
    local=np.r_[board,3][idx]
    for color in (side,3-side):
        targets=np.zeros(144,bool)
        for begin in range(5):
            hit=np.any(np.all(local[:,:,begin:begin+4]==color,axis=2),axis=1)
            targets |= hit
        if np.any(targets & (board==0)):
            return int(np.argmax(np.where(targets & (board==0),score,-np.inf)))
    return int(np.argmax(np.where(board==0,score,-np.inf)))

def datasets():
    rng=np.random.default_rng(511)
    games=[json.loads(l) for l in (ROOT/'data/hint-mc-v4/games.jsonl').read_text().splitlines()]
    # Split by complete games before extracting decisions.
    ordering=rng.permutation(len(games))
    parts=[]
    for group in (ordering[12:],ordering[:12]):
        x=[];mask=[];targets=[]
        for j in group:
            g=games[j];b=np.zeros(144,int);b[[66,77]]=1;b[[65,78]]=2
            for i,p in enumerate(g['moves']):
                if i>=g['teacherFromPly']:
                    x.append(encode(b,i%2+1));mask.append(b==0);targets.append(p)
                b[p]=1+i%2
        parts.append((np.array(x),np.array(mask),np.array(targets)))
    return parts

def probs(x,mask,w):
    logits=np.where(mask,w[x].sum(axis=2),-1e9)
    e=np.exp(logits-logits.max(axis=1,keepdims=True))
    return e/e.sum(axis=1,keepdims=True)

def train():
    (x,m,y),(vx,vm,vy)=datasets()
    w=np.zeros(65536);acc=np.ones_like(w)*.05
    rng=np.random.default_rng(611);history=[];best=float('inf')
    OUT.mkdir(parents=True,exist_ok=True)
    for epoch in range(12):
        order=rng.permutation(len(x))
        for start in range(0,len(order),32):
            ids=order[start:start+32];batch=x[ids]
            err=probs(batch,m[ids],w);err[np.arange(len(ids)),y[ids]]-=1
            grad=np.bincount(batch.ravel(),weights=np.repeat(err.ravel(),4),minlength=len(w))/len(ids)
            acc+=grad**2;w-=.24*grad/np.sqrt(acc)
        v=probs(vx,vm,w)
        loss=float(-np.log(v[np.arange(len(v)),vy]).mean())
        history.append(dict(epoch=epoch+1,loss=loss,top1=float((v.argmax(axis=1)==vy).mean())))
        if loss<best:
            best=loss;np.save(OUT/'pattern.npy',w.astype('f'))
    (OUT/'train.json').write_text(json.dumps(dict(train=len(x),valid=len(vx),games=[52,12],history=history),indent=2))
if __name__=='__main__':train()
