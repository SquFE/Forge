"""Audit labels, exported C++ predictions, game termination, split isolation and pair counts."""
import json
from collections import Counter
import numpy as np
from run import HERE, INITIAL, MODES, OUT, compile_lib, export, ptr, tempfile, won, ct
from evaluate import MATCH, summarize, opening_key
from verify import replay


def read(p):
    return [json.loads(line) for line in p.read_text().splitlines()]


def train_check(name,root=OUT,first=1,last=3):
    continued=first>1
    if continued:
        cases=json.loads((root/'cases.json').read_text())['train'][:last-first+1]
    else:
        cases=json.loads((root/'train.json').read_text())
    src=(root/name/'player.cpp').read_text()
    with np.load(root/name/str(last)/'model.npz') as f:
        if continued and name=='zero':
            from residual import render
            assert src==render([f[f'arr_{i}'] for i in range(10)])
        else:
            assert src==export([f[f'arr_{i}'] for i in range(7)],name=='white')
    src+='''
extern "C" float predict(int s,float *logits) {
    us=s;
    for(int p=0;p<M;++p) logits[p]=board[p]?-1e6f:policy(s,p);
    return evaluate(s);
}
'''
    with tempfile.TemporaryDirectory() as tmp:
        lib,_=compile_lib(src,tmp)
        lib.predict.restype=ct.c_float
        err=[]; ce={1:[],2:[]}
        for r,seqs in enumerate(cases,first):
            folder=root/name/str(r)
            games=read(folder/'games.jsonl')
            assert [g['opening'] for g in games]==seqs
            metrics=json.loads((folder/'metrics.json').read_text())
            for i,g in enumerate(games):
                assert g['valid']==(i%10==0)
                seq=g['moves']
                assert seq[:4]==g['opening']
                targets={t[0]:t for t in g['targets']}
                lib.resetGame()
                for j,p in enumerate(seq):
                    s=1+j%2
                    assert 0<=p<144 and p not in INITIAL+seq[:j]
                    assert won(INITIAL+seq[:j+1])==(j+1==len(seq) and g['winner']==s)
                    if j in targets:
                        _,y,v,*rest=targets[j]
                        z=0 if not g['winner'] else 1 if g['winner']==s else -1
                        if name=='zero':
                            t,pi=rest
                            assert abs(sum(pi.values())-1)<.0001
                            expected=.5*z+.3*v+.2*(t if t is not None else v)
                        elif name=='value' or (continued and name=='white'):
                            assert name!='white' or s==2
                            expected=.99*v
                        else:
                            assert name!='white' or s==2
                            expected=z*.99**(len(seq)-1-j)
                        assert abs(y-expected)<2e-6
                        if r==last and g['valid']:
                            logits=np.empty(144,'f')
                            err.append((lib.predict(s,ptr(logits))-y)**2)
                            if name=='zero':
                                logits-=logits.max()
                                logs=logits-np.log(np.exp(logits).sum())
                                ce[s].append(-sum(logs[int(p)]*v for p,v in pi.items()))
                    lib.put(p,s)
                assert g['winner'] or len(seq)==140
        assert len(err)==metrics['valid']
        np.testing.assert_allclose(np.mean(err),metrics['mse'][1],atol=1e-5)
        if name=='zero':
            for s in (1,2):
                np.testing.assert_allclose(np.mean(ce[s]),metrics['ce'+str(s)][1],atol=5e-5)
        print(name,len(err),np.mean(err),flush=True)


if __name__=='__main__':
    for n in MODES:
        train_check(n)
    seqs=sum(json.loads((OUT/'train.json').read_text()),[])
    for path in [OUT/'heldout.json',OUT/'balanced.json']:
        seqs+=json.loads(path.read_text())
    assert len({opening_key(o) for o in seqs})==len(seqs)==552
    for folder,size in [(MATCH,624),(MATCH/'balanced',432)]:
        games=read(folder/'arena.jsonl')
        assert summarize(games)==json.loads((folder/'summary.json').read_text())
        assert len(games)==size
        pairs=Counter((g['us'],g['opponent'],tuple(g['opening']),g['side']) for g in games)
        assert all(n==1 and pairs[a,b,o,3-s]==1 for (a,b,o,s),n in pairs.items())
        for g in games:
            replay(g)
    games=read(MATCH/'course.jsonl')
    assert len(games)==8
    for g in games:
        replay(g)
        for ts in g['times']:
            assert sum(ts)<90000 and max(ts)<2000
    print('Passed 1920 self-play and 1064 comparison games')
