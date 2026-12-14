"""Fit separate move policies and a common value head, then embed all constants."""
import ctypes as ct
import gzip
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from book import transform
from rapfi import ROOT, INITIAL
sys.path.insert(0, str(ROOT/'training'))
from train import fit, forward

HERE = Path(__file__).resolve().parent
SOURCE = ROOT/'submission/forge.cpp'


def extract(lib):
    rows = [(*r, game['valid']) for line in gzip.open(HERE/'labels.jsonl.gz')
            for game in [json.loads(line)] for r in game['rows'] if r[2] is not None]
    arrays = [np.empty((len(rows), *shape), 'f') for shape in [(30,), (144, 40), (144,)]]
    meta = []
    for moves, q, score, valid in rows:
        seq = bytes(INITIAL+moves)
        lib.position(seq, len(seq))
        if not lib.extract(*(ct.c_void_p(a[len(meta)].ctypes.data) for a in arrays)):
            continue
        target = (1 if score.startswith('+') else -1) if 'M' in score else np.tanh(int(score)/400)
        meta.append((1+len(seq)%2, q, valid, target))
    print('Non-forced positions', len(meta), 'of', len(rows), flush=True)
    return [a[:len(meta)] for a in arrays], np.array(meta).T


def policy(x, mask, y, train, valid):
    rng = np.random.default_rng(1226)
    w, m, v = np.zeros((3, x.shape[-1]), dtype='f')
    step, best = 0, None

    def probabilities(batch):
        a = x[batch]
        logits = np.einsum('ijk,k->ij', a, w) + mask[batch]
        prob = np.exp(logits-logits.max(1, keepdims=True))
        return a, prob/prob.sum(1, keepdims=True)

    for epoch in range(32):
        order = rng.permutation(train)
        for start in range(0, len(train), 128):
            batch = order[start:start+128]
            a, d = probabilities(batch)
            d[np.arange(len(batch)), y[batch]] -= 1
            g = np.einsum('ij,ijk->k', d, a)/len(batch) + .0005*w
            step += 1
            m[:] = .9*m + .1*g
            v[:] = .999*v + .001*g*g
            w -= .05*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-8)
        _, p = probabilities(valid)
        actual = p[np.arange(len(p)), y[valid]]
        loss = float(-np.log(actual).mean())
        if not best or loss < best['loss']:
            weights = w.copy()
            best = dict(epoch=epoch+1, loss=loss, train=len(train), valid=len(valid),
                        top1=float((p.argmax(1)==y[valid]).mean()),
                        top8=float((np.argsort(-p)[:, :8]==y[valid, None]).any(1).mean()))
    print(best, flush=True)
    return weights, best


def cpp(x):
    if np.ndim(x) == 0:
        return f'{float(x):.8e}f'
    return '{'+(',\n' if np.ndim(x)>1 else ',').join(map(cpp, x))+'}'


def build(lib):
    (x, a, mask), (s, y, valid, z) = extract(lib)
    metrics, policies = {}, []
    for col, name in [(1, 'black'), (2, 'white')]:
        groups = [np.flatnonzero((s==col) & (valid==v)) for v in [0, 1]]
        w, metrics[name] = policy(a, mask, y.astype(int), *groups)
        policies.append(w)
    sel = valid==0
    mu, sd = x[sel].mean(0), x[sel].std(0).clip(.25)
    norm = (x-mu)/sd
    tr, va = [(norm[g], z[g, None].astype('f')) for g in (sel, ~sel)]
    net, epoch = fit(tr, va, 60, 1412)
    metrics['value'] = dict(epoch=epoch, mse=float(np.mean((forward(va[0],net)[2]-va[1])**2)))
    assert all(np.isfinite(w).all() for w in net)
    h = np.maximum(0, np.einsum('ij,jk->ik', va[0], net[0])+net[1])
    g = np.maximum(0, np.einsum('ij,jk->ik', h, net[2])+net[3])
    ycheck = np.tanh(np.einsum('ij,jk->ik', g, net[4])+net[5])
    np.testing.assert_allclose(ycheck, forward(va[0],net)[2], atol=1e-5)
    net[0] /= sd[:, None]
    net[1] -= mu @ net[0]
    net[-2:] = [net[-2].ravel(), net[-1][0]]
    entries = {}
    # Prefer a fresh full search from this exact prefix over a previous continuation.
    lines = json.loads((HERE/'book.json').read_text())
    for line in sorted(lines, key=lambda line: -len(line[0][0])):
        for moves, q, score in line:
            if score and score.startswith('-M'):
                continue
            for t in range(4):
                seq = bytes(INITIAL+[transform(p, t) for p in moves])
                entries.setdefault(lib.position(seq, len(seq)), transform(q, t))
    metrics['book'] = len(entries)
    code = 'const Model model={\n'+',\n'.join(map(cpp, [policies, *net]))+'};\n'
    code += 'const Opening book[]={\n'+''.join(f'{{0x{k:x}ULL,{q}}},\n' for k,q in sorted(entries.items()))+'};\n'
    source = SOURCE.read_text()
    SOURCE.write_text(source.split('// BEGIN learned')[0]+'// BEGIN learned\n'+code+
                      '// END learned'+source.split('// END learned')[1])
    (HERE/'metrics.json').write_text(json.dumps(metrics, indent=2)+'\n')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        so = str(Path(tmp)/'features.so')
        subprocess.run(['c++','-std=c++17','-O2','-shared','-fPIC',HERE/'features.cpp','-o',so],check=True)
        lib = ct.CDLL(so)
        lib.position.restype = ct.c_uint64
        lib.setup()
        build(lib)
