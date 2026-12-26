"""Quick architecture ablation on existing labels.jsonl.gz (same 28,897 split)."""
import ctypes as ct
import gzip
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
FORGE = HERE.parent
ROOT = FORGE.parent.parent
INITIAL = [66, 65, 77, 78]


def load_data():
    with tempfile.TemporaryDirectory() as tmp:
        so = str(Path(tmp) / 'features_v2.so')
        subprocess.run(['c++', '-std=c++17', '-O3', '-shared', '-fPIC', HERE / 'features_v2.cpp', '-o', so], check=True)
        lib = ct.CDLL(so)
        lib.position.restype = ct.c_uint64
        lib.setup()

        rows = [(*r, game['valid']) for line in gzip.open(FORGE / 'labels.jsonl.gz')
                for game in [json.loads(line)] for r in game['rows'] if r[2] is not None]
        x = np.empty((len(rows), 108), 'f')
        a = np.empty((len(rows), 144, 44), 'f')
        mask = np.empty((len(rows), 144), 'f')
        meta = []
        for moves, q, score, valid in rows:
            seq = bytes(INITIAL + moves)
            lib.position(seq, len(seq))
            idx = len(meta)
            if not lib.extract_v2(ct.c_void_p(x[idx].ctypes.data),
                                  ct.c_void_p(a[idx].ctypes.data),
                                  ct.c_void_p(mask[idx].ctypes.data)):
                continue
            target = (1.0 if score.startswith('+') else -1.0) if 'M' in score else float(np.tanh(int(score) / 400.0))
            meta.append((1 + len(seq) % 2, q, valid, target))
        n = len(meta)
        return x[:n], a[:n], mask[:n], np.array(meta)


def train_value_v2(x, s, valid, z, h1=64, h2=32, epochs=50, lr=0.002, wd=1e-4, seed=42):
    rng = np.random.default_rng(seed)
    tr_idx = np.flatnonzero(valid == 0)
    va_idx = np.flatnonzero(valid == 1)
    mu = x[tr_idx].mean(0)
    sd = x[tr_idx].std(0).clip(0.25)
    xn = (x - mu) / sd

    d = x.shape[1]
    w1 = rng.normal(0, np.sqrt(2.0 / d), (d, h1)).astype('f')
    b1 = np.zeros(h1, 'f')
    w2 = rng.normal(0, np.sqrt(2.0 / h1), (h1, h2)).astype('f')
    b2 = np.zeros(h2, 'f')
    w3 = rng.normal(0, np.sqrt(1.0 / h2), (h2, 2)).astype('f')
    b3 = np.zeros(2, 'f')
    params = [w1, b1, w2, b2, w3, b3]
    ms = [np.zeros_like(p) for p in params]
    vs = [np.zeros_like(p) for p in params]

    def forward(xb, sb):
        z1 = xb @ w1 + b1
        a1 = np.maximum(0.0, z1)
        z2 = a1 @ w2 + b2
        a2 = np.maximum(0.0, z2)
        out2 = a2 @ w3 + b3
        col = (sb - 1).astype(int)
        logits = out2[np.arange(len(sb)), col]
        pred = np.tanh(logits)
        return a1, a2, col, pred

    step = 0
    best_mse = 1e9
    best_ep = 0
    for ep in range(1, epochs + 1):
        # cosine lr
        cur_lr = lr * 0.5 * (1.0 + np.cos(np.pi * (ep - 1) / epochs))
        order = rng.permutation(tr_idx)
        for st in range(0, len(order), 256):
            idx = order[st:st + 256]
            xb, sb, yb = xn[idx], s[idx], z[idx]
            a1, a2, col, pred = forward(xb, sb)
            err = (pred - yb) * (1.0 - pred * pred) * (2.0 / len(idx))
            dout2 = np.zeros((len(idx), 2), 'f')
            dout2[np.arange(len(idx)), col] = err
            gw3 = a2.T @ dout2 + wd * w3
            gb3 = dout2.sum(0)
            da2 = (dout2 @ w3.T) * (a2 > 0)
            gw2 = a1.T @ da2 + wd * w2
            gb2 = da2.sum(0)
            da1 = (da2 @ w2.T) * (a1 > 0)
            gw1 = xb.T @ da1 + wd * w1
            gb1 = da1.sum(0)
            grads = [gw1, gb1, gw2, gb2, gw3, gb3]
            step += 1
            for p, m, v, g in zip(params, ms, vs, grads):
                m[:] = 0.9 * m + 0.1 * g
                v[:] = 0.999 * v + 0.001 * g * g
                mh = m / (1.0 - 0.9 ** step)
                vh = v / (1.0 - 0.999 ** step)
                p -= cur_lr * mh / (np.sqrt(vh) + 1e-8)
        _, _, _, va_pred = forward(xn[va_idx], s[va_idx])
        va_mse = float(np.mean((va_pred - z[va_idx]) ** 2))
        if va_mse < best_mse:
            best_mse = va_mse
            best_ep = ep
    va_b = va_idx[s[va_idx] == 1]
    va_w = va_idx[s[va_idx] == 2]
    _, _, _, pb = forward(xn[va_b], s[va_b])
    _, _, _, pw = forward(xn[va_w], s[va_w])
    print(f'Value v2 (108->{h1}->{h2}->2): best_ep={best_ep}, valid_MSE={best_mse:.5f} '
          f'(baseline=0.12272), B_mse={np.mean((pb-z[va_b])**2):.5f}, W_mse={np.mean((pw-z[va_w])**2):.5f}')


def train_policy_v2(a, mask, s, y, valid, hidden=16, epochs=25, lr=0.01, wd=3e-4, seed=42):
    for col, name in [(1, 'black'), (2, 'white')]:
        rng = np.random.default_rng(seed + col)
        tr = np.flatnonzero((s == col) & (valid == 0))
        va = np.flatnonzero((s == col) & (valid == 1))
        fdim = a.shape[2]
        w_lin = np.zeros(fdim, 'f')
        w1 = rng.normal(0, 0.12, (fdim, hidden)).astype('f')
        b1 = np.zeros(hidden, 'f')
        w2 = np.zeros(hidden, 'f')
        params = [w_lin, w1, b1, w2]
        ms = [np.zeros_like(p) for p in params]
        vs = [np.zeros_like(p) for p in params]
        step = 0
        best = None
        for ep in range(1, epochs + 1):
            cur_lr = lr * 0.5 * (1.0 + np.cos(np.pi * (ep - 1) / epochs))
            order = rng.permutation(tr)
            for st in range(0, len(order), 128):
                idx = order[st:st + 128]
                ab = a[idx]  # (B, 144, 44)
                mb = mask[idx]
                yb = y[idx].astype(int)
                B = len(idx)
                af = ab.reshape(-1, fdim)
                h = np.maximum(0.0, af @ w1 + b1)
                logits = (af @ w_lin + h @ w2).reshape(B, 144) + mb
                logits -= logits.max(1, keepdims=True)
                prob = np.exp(logits)
                prob /= prob.sum(1, keepdims=True)
                prob[np.arange(B), yb] -= 1.0
                d = prob.reshape(-1) / B
                gw_lin = af.T @ d + wd * w_lin
                gw2 = h.T @ d + wd * w2
                dh = (h > 0) * (d[:, None] * w2[None, :])
                gw1 = af.T @ dh + wd * w1
                gb1 = dh.sum(0)
                step += 1
                for p, m, v, g in zip(params, ms, vs, [gw_lin, gw1, gb1, gw2]):
                    m[:] = 0.9 * m + 0.1 * g
                    v[:] = 0.999 * v + 0.001 * g * g
                    p -= cur_lr * (m / (1.0 - 0.9 ** step)) / (np.sqrt(v / (1.0 - 0.999 ** step)) + 1e-8)
            # eval
            af = a[va].reshape(-1, fdim)
            h = np.maximum(0.0, af @ w1 + b1)
            logits = (af @ w_lin + h @ w2).reshape(len(va), 144) + mask[va]
            logits -= logits.max(1, keepdims=True)
            prob = np.exp(logits)
            prob /= prob.sum(1, keepdims=True)
            yv = y[va].astype(int)
            loss = float(-np.log(prob[np.arange(len(va)), yv].clip(1e-9)).mean())
            top1 = float((prob.argmax(1) == yv).mean())
            top8 = float((np.argsort(-prob)[:, :8] == yv[:, None]).any(1).mean())
            if not best or loss < best['loss']:
                best = dict(ep=ep, loss=loss, top1=top1, top8=top8)
        print(f'Policy v2 {name} (44+{hidden}res): {best}')


if __name__ == '__main__':
    t0 = time.time()
    x, a, mask, meta = load_data()
    s, y, valid, z = meta[:, 0], meta[:, 1], meta[:, 2], meta[:, 3].astype('f')
    print(f'Loaded {len(x)} samples in {time.time()-t0:.1f}s')
    train_value_v2(x, s, valid, z, h1=64, h2=32)
    train_policy_v2(a, mask, s, y, valid, hidden=16)
