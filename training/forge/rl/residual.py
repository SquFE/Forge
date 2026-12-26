"""Two small policy residuals on top of the frozen Zero-3 linear logits."""
import numpy as np
from run import cpp,export


def initialize():
    rng=np.random.default_rng(2112)
    return [rng.normal(0,.16,(2,40,8)).astype('f'),np.zeros((2,8),'f'),np.zeros((2,8),'f')]


def render(params):
    src=export(params[:7],False)
    w,b,v=params[7:]
    const=f'const float W[2][40][8]={cpp(w)}, B[2][8]={cpp(b)}, V[2][8]={cpp(v)};\n'
    src=src.replace('struct Pattern {',const+'struct Pattern {\n    float projection[2][2][8];')
    src=src.replace('a.prior[t][r]+=model.policy[t][r*F+j]*x[j];','''{
                a.prior[t][r]+=model.policy[t][r*F+j]*x[j];
                for(int h=0;h<8;++h) a.projection[t][r][h]+=W[t][r*F+j][h]*x[j];
            }''')
    return src.replace('    return v;\n}\n\nstruct Danger','''    int t=s-1;
    for(int h=0;h<8;++h){
        float u=B[t][h]+a.projection[t][0][h]+b.projection[t][1][h];
        for(int j=0;j<4;++j) u+=W[t][36+j][h]*z[j];
        v+=max(0.f,u)*V[t][h];
    }
    return v;
}

struct Danger''')


def optimize(params,rows,metrics,r):
    rng=np.random.default_rng(2100+r)
    out=[a.copy() for a in params[7:]]
    for side in range(2):
        part=[row for row in rows if row[1]==side+1]
        x=np.stack([row[3] for row in part])
        y=np.stack([row[5] for row in part])
        raw=np.einsum('ijk,k->ij',x,params[0][side])+np.stack([row[4] for row in part])
        valid=np.array([row[0] for row in part])
        w,b,v=[a[side].copy() for a in out]
        def batch(i,update=False):
            a=x[i].reshape(-1,40)
            h=np.maximum(0,np.einsum('ij,jk->ik',a,w)+b)
            logits=raw[i]+np.einsum('ij,j->i',h,v).reshape(-1,144)
            lp=logits-logits.max(1,keepdims=True)
            lp-=np.log(np.exp(lp).sum(1,keepdims=True))
            if update:
                d=(np.exp(lp)-y[i]).reshape(-1)/len(i)
                dh=(h>0)*d[:,None]*v
                grads=[np.einsum('ij,ik->jk',a,dh),dh.sum(0),np.einsum('ij,i->j',h,d)]
                for p,m,q,g in zip((w,b,v),mom,var,grads):
                    m[:]=.9*m+.1*g
                    q[:]=.999*q+.001*g*g
                    p-=.002*m/(np.sqrt(q)+1e-6)
            return float(-(y[i]*lp).sum()/len(i))
        mom=[np.zeros_like(p) for p in (w,b,v)]
        var=[np.zeros_like(p) for p in (w,b,v)]
        before=best=batch(np.flatnonzero(valid))
        for _ in range(6):
            order=rng.permutation(np.flatnonzero(~valid))
            for j in range(0,len(order),64):
                batch(order[j:j+64],True)
            loss=batch(np.flatnonzero(valid))
            if loss<best:
                best=loss
                for dst,p in zip(out,(w,b,v)): dst[side]=p
        metrics['ce'+str(side+1)]=[before,best]
    return out
