"""Replay held-out labels through the actual embedded C++ weights."""
import ctypes as ct
import gzip
import json
import subprocess
import tempfile
from pathlib import Path
import numpy as np
from rapfi import INITIAL

HERE = Path(__file__).resolve().parent


def check(lib):
    lib.setup()
    lib.prediction.restype = ct.c_float
    counts = {1:[],2:[]}
    errors = []
    buf = np.empty(30+144*41, dtype='f')
    scores = np.empty(144, dtype='f')
    with gzip.open(HERE/'labels.jsonl.gz') as inp:
        for line in inp:
            game = json.loads(line)
            if not game['valid']:
                continue
            for moves, q, score in game['rows']:
                if not score:
                    continue
                seq = bytes(INITIAL+moves)
                lib.position(seq,len(seq))
                if not lib.extract(*(ct.c_void_p(buf[i:].ctypes.data) for i in (0,30,30+144*40))):
                    continue
                pred = lib.prediction(ct.c_void_p(scores.ctypes.data))
                target = (1 if score.startswith('+') else -1) if 'M' in score else np.tanh(int(score)/400)
                errors.append((pred-target)**2)
                assert np.isfinite(scores).all() and scores[q]>-1e6
                logits = scores-scores.max()
                counts[1+len(seq)%2].append(float(np.log(np.exp(logits).sum())-logits[q]))
    metrics = json.loads((HERE/'metrics.json').read_text())
    for s,name in [(1,'black'),(2,'white')]:
        assert len(counts[s])==metrics[name]['valid']
        np.testing.assert_allclose(np.mean(counts[s]),metrics[name]['loss'],atol=1e-5)
    np.testing.assert_allclose(np.mean(errors),metrics['value']['mse'],atol=1e-5)
    print('C++ validation OK',len(errors),'positions, MSE',np.mean(errors))


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        so = Path(tmp)/'features.so'
        subprocess.run(['c++','-std=c++17','-O2','-shared','-fPIC',HERE/'features.cpp','-o',so],check=True)
        check(ct.CDLL(str(so)))
