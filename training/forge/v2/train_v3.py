"""Train Forge v3 (116-d spatial+quadrant+hotspot features, pure high-node Rapfi dataset,
multi-seed + EMA selection) and export with the winning s_budget 2-way TT search engine.
"""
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
sys.path.insert(0, str(HERE))
from export_v3 import render_v3

INITIAL = [66, 65, 77, 78]


def load_v3_datasets(paths, lib):
    raw_rows = []
    for path, weight in paths:
        opener = gzip.open if str(path).endswith('.gz') else open
        with opener(path, 'rt') as f:
            for line in f:
                if not line.strip():
                    continue
                game = json.loads(line)
                valid = int(bool(game['valid']))
                for r in game['rows']:
                    if r[2] is not None and r[2] != 'VAL_NONE':
                        raw_rows.append((r[0], r[1], r[2], valid, weight))
    n_max = len(raw_rows)
    x = np.empty((n_max, 116), 'f')
    a = np.empty((n_max, 144, 44), 'f')
    mask = np.empty((n_max, 144), 'f')
    s_arr = np.empty(n_max, np.int32)
    y_arr = np.empty(n_max, np.int32)
    v_arr = np.empty(n_max, np.int32)
    z_arr = np.empty(n_max, 'f')
    w_arr = np.empty(n_max, 'f')

    n = 0
    for moves, q, score, valid, wt in raw_rows:
        seq = bytes(INITIAL + moves)
        lib.position(seq, len(seq))
        if not lib.extract_v3(ct.c_void_p(x[n].ctypes.data),
                              ct.c_void_p(a[n].ctypes.data),
                              ct.c_void_p(mask[n].ctypes.data)):
            continue
        if isinstance(score, (int, float)):
            target = float(score)
        else:
            target = (1.0 if score.startswith('+') else -1.0) if 'M' in score else float(np.tanh(int(score) / 400.0))
        s_arr[n] = 1 + len(seq) % 2
        y_arr[n] = int(q)
        v_arr[n] = valid
        z_arr[n] = target
        w_arr[n] = wt
        n += 1
    return x[:n], a[:n], mask[:n], s_arr[:n], y_arr[:n], v_arr[:n], z_arr[:n], w_arr[:n]


def transform_x(x):
    xl = x.copy()
    xl[:, :100] = np.log1p(np.maximum(0.0, xl[:, :100]))
    return xl


def train_value_v3(x, s, valid, z, sample_w, h1=48, h2=24, epochs=55, lr=0.0022, wd=2e-3, drop=0.08, seeds=(101, 202)):
    tr_idx = np.flatnonzero(valid == 0)
    va_idx = np.flatnonzero(valid == 1)
    xl = transform_x(x)
    mu = xl[tr_idx].mean(0)
    sd = xl[tr_idx].std(0).clip(0.25)
    xn = (xl - mu) / sd
    d = xn.shape[1]

    global_best_mse = 1e9
    global_best_ep = 0
    global_best_params = None

    for seed in seeds:
        rng = np.random.default_rng(seed)
        w1 = rng.normal(0, np.sqrt(2.0 / d), (d, h1)).astype('f')
        b1 = np.zeros(h1, 'f')
        w2 = rng.normal(0, np.sqrt(2.0 / h1), (h1, h2)).astype('f')
        b2 = np.zeros(h2, 'f')
        w3 = rng.normal(0, np.sqrt(1.0 / h2), (h2, 2)).astype('f')
        b3 = np.zeros(2, 'f')
        params = [w1, b1, w2, b2, w3, b3]
        ema = [p.copy() for p in params]
        ms = [np.zeros_like(p) for p in params]
        vs = [np.zeros_like(p) for p in params]

        def eval_with(ps, idx):
            a1 = np.maximum(0.0, xn[idx] @ ps[0] + ps[1])
            a2 = np.maximum(0.0, a1 @ ps[2] + ps[3])
            out2 = a2 @ ps[4] + ps[5]
            return np.tanh(out2[np.arange(len(idx)), s[idx] - 1])

        step = 0
        for ep in range(1, epochs + 1):
            cur_lr = lr * 0.5 * (1.0 + np.cos(np.pi * (ep - 1) / epochs))
            order = rng.permutation(tr_idx)
            for st in range(0, len(order), 256):
                idx = order[st:st + 256]
                xb, sb, yb, wb = xn[idx], s[idx], z[idx], sample_w[idx]
                a1 = np.maximum(0.0, xb @ w1 + b1)
                if drop > 0:
                    m1 = (rng.random(a1.shape) >= drop).astype('f') / (1.0 - drop)
                    a1d = a1 * m1
                else:
                    a1d = a1
                a2 = np.maximum(0.0, a1d @ w2 + b2)
                out2 = a2 @ w3 + b3
                col = sb - 1
                pred = np.tanh(out2[np.arange(len(idx)), col])
                err = wb * (pred - yb) * (1.0 - pred * pred) * (2.0 / wb.sum())
                dout2 = np.zeros((len(idx), 2), 'f')
                dout2[np.arange(len(idx)), col] = err
                gw3 = a2.T @ dout2 + wd * w3
                gb3 = dout2.sum(0)
                da2 = (dout2 @ w3.T) * (a2 > 0)
                gw2 = a1d.T @ da2 + wd * w2
                gb2 = da2.sum(0)
                da1 = (da2 @ w2.T) * (a1 > 0)
                if drop > 0:
                    da1 *= m1
                gw1 = xb.T @ da1 + wd * w1
                gb1 = da1.sum(0)
                step += 1
                for p, ep_p, m, v, g in zip(params, ema, ms, vs, [gw1, gb1, gw2, gb2, gw3, gb3]):
                    m[:] = 0.9 * m + 0.1 * g
                    v[:] = 0.999 * v + 0.001 * g * g
                    p -= cur_lr * (m / (1.0 - 0.9 ** step)) / (np.sqrt(v / (1.0 - 0.999 ** step)) + 1e-8)
                    if ep >= 10:
                        ep_p[:] = 0.995 * ep_p + 0.005 * p
                    else:
                        ep_p[:] = p
            for cand in (params, ema) if ep >= 10 else (params,):
                va_mse = float(np.mean((eval_with(cand, va_idx) - z[va_idx]) ** 2))
                if va_mse < global_best_mse:
                    global_best_mse = va_mse
                    global_best_ep = ep
                    global_best_params = [p.copy() for p in cand]

    w1, b1, w2, b2, w3, b3 = global_best_params
    w1_eff = (w1 / sd[:, None]).astype('f')
    b1_eff = (b1 - np.einsum('i,ij->j', mu, w1_eff)).astype('f')

    a1 = np.maximum(0.0, np.einsum('ni,ij->nj', xl[va_idx], w1_eff) + b1_eff)
    a2 = np.maximum(0.0, np.einsum('ni,ij->nj', a1, w2) + b2)
    out2 = np.einsum('ni,ij->nj', a2, w3) + b3
    pred_fold = np.tanh(out2[np.arange(len(va_idx)), s[va_idx] - 1])
    fold_mse = float(np.mean((pred_fold - z[va_idx]) ** 2))
    assert abs(fold_mse - global_best_mse) < 1e-4, (fold_mse, global_best_mse)

    b_mse = float(np.mean((pred_fold[s[va_idx] == 1] - z[va_idx[s[va_idx] == 1]]) ** 2))
    w_mse = float(np.mean((pred_fold[s[va_idx] == 2] - z[va_idx[s[va_idx] == 2]]) ** 2))
    info = dict(train=int(len(tr_idx)), valid=int(len(va_idx)), epoch=global_best_ep,
                h1=h1, h2=h2, mse=fold_mse, black_mse=b_mse, white_mse=w_mse)
    return [w1_eff, b1_eff, w2, b2, w3, b3], info


def train_policy_v3(a, mask, s, y, valid, sample_w, hidden=8, epochs=28, lr=0.01, wd=1.5e-4, seed=505):
    active_all = (a[:, :, :36].sum(axis=2) > 0).astype('f')
    all_params = []
    info = {}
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
        best_p = None

        for ep in range(1, epochs + 1):
            cur_lr = lr * 0.5 * (1.0 + np.cos(np.pi * (ep - 1) / epochs))
            order = rng.permutation(tr)
            for st in range(0, len(order), 128):
                idx = order[st:st + 128]
                ab, mb, yb, wb = a[idx], mask[idx], y[idx], sample_w[idx]
                act = active_all[idx].reshape(-1)
                B = len(idx)
                af = ab.reshape(-1, fdim)
                h = np.maximum(0.0, af @ w1 + b1) * act[:, None]
                logits = (af @ w_lin + h @ w2).reshape(B, 144) + mb
                logits -= logits.max(1, keepdims=True)
                prob = np.exp(logits)
                prob /= prob.sum(1, keepdims=True)
                prob[np.arange(B), yb] -= 1.0
                prob *= (wb / wb.sum())[:, None]
                d = prob.reshape(-1)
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

            af = a[va].reshape(-1, fdim)
            act = active_all[va].reshape(-1)
            h = np.maximum(0.0, af @ w1 + b1) * act[:, None]
            logits = (af @ w_lin + h @ w2).reshape(len(va), 144) + mask[va]
            logits -= logits.max(1, keepdims=True)
            prob = np.exp(logits)
            prob /= prob.sum(1, keepdims=True)
            yv = y[va]
            loss = float(-np.log(prob[np.arange(len(va)), yv].clip(1e-9)).mean())
            top1 = float((prob.argmax(1) == yv).mean())
            top8 = float((np.argsort(-prob)[:, :8] == yv[:, None]).any(1).mean())
            if not best or loss < best['loss']:
                best = dict(epoch=ep, loss=loss, train=int(len(tr)), valid=int(len(va)), top1=top1, top8=top8)
                best_p = [p.copy() for p in params]
        info[name] = best
        all_params.append(best_p)
    return all_params, info


def verify_v3_cpp(src, sample_pos, val_params, pol_params):
    harness = '#define main forge_main\n' + src + '''
#undef main
extern "C" void v_setup(){init();}
extern "C" float v_eval(const unsigned char *moves, int n, float *pol_out) {
    clear_board();
    for(int i=0;i<n;++i) change(moves[i], 1+i%2);
    int s=1+n%2;
    for(int p=0;p<M;++p) pol_out[p]=board[p]?-1e6f:policy(s,p);
    return evaluate(s);
}
'''
    with tempfile.TemporaryDirectory() as tmp:
        c = Path(tmp) / 'v.cpp'
        so = Path(tmp) / 'v.so'
        exe = Path(tmp) / 'v_bin'
        (Path(tmp) / 'standalone.cpp').write_text(src)
        subprocess.run(['c++', '-O2', '-std=c++17', '-Wall', '-Wextra', Path(tmp) / 'standalone.cpp', '-o', exe], check=True)
        c.write_text(harness)
        subprocess.run(['c++', '-O2', '-std=c++17', '-shared', '-fPIC', c, '-o', so], check=True)
        lib = ct.CDLL(str(so))
        lib.v_eval.restype = ct.c_float
        lib.v_setup()

        w1, b1, w2, b2, w3, b3 = val_params
        max_v = max_p = 0.0
        for moves, x_py, a_py, mask_py, s in sample_pos:
            seq = bytes(INITIAL + moves)
            pol_cpp = np.empty(144, 'f')
            v_cpp = float(lib.v_eval(seq, len(seq), ct.c_void_p(pol_cpp.ctypes.data)))
            xl = transform_x(x_py[None, :])[0]
            h1 = np.maximum(0.0, xl @ w1 + b1)
            h2 = np.maximum(0.0, h1 @ w2 + b2)
            v_py = float(np.tanh((h2 @ w3 + b3)[s - 1]))
            max_v = max(max_v, abs(v_cpp - v_py))

            p_lin, p_w1, p_b1, p_w2 = pol_params[s - 1]
            act = (a_py[:, :36].sum(axis=1) > 0).astype('f')
            ph = np.maximum(0.0, a_py @ p_w1 + p_b1) * act[:, None]
            p_py = a_py @ p_lin + ph @ p_w2 + mask_py
            vm = mask_py > -1e5
            max_p = max(max_p, float(np.max(np.abs(pol_cpp[vm] - p_py[vm]))))
        print(f'C++ v3 verification ({len(sample_pos)} pos): max_v_err={max_v:.2e}, max_p_err={max_p:.2e}', flush=True)
        assert max_v < 1e-4 and max_p < 1e-4


def main():
    name = sys.argv[1]
    h1 = int(sys.argv[2])
    h2 = int(sys.argv[3])
    ph = int(sys.argv[4])
    out_dir = ROOT / 'training/runs/forge-v2' / name
    out_dir.mkdir(parents=True, exist_ok=True)

    specs = [
        (FORGE / 'labels.jsonl.gz', 1.0),
        (ROOT / 'training/runs/forge-v2/extra_labels.jsonl.gz', 1.2),
        (ROOT / 'training/runs/forge-v2/pure_24k.jsonl.gz', 1.4),
    ]
    p30 = ROOT / 'training/runs/forge-v2/v3_pure30k.jsonl.gz'
    if p30.exists():
        specs.append((p30, 1.8))
    t0 = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        so = str(Path(tmp) / 'features_v3.so')
        subprocess.run(['c++', '-std=c++17', '-O3', '-shared', '-fPIC', HERE / 'features_v3.cpp', '-o', so], check=True)
        lib = ct.CDLL(so)
        lib.position.restype = ct.c_uint64
        lib.setup()
        x, a, mask, s, y, valid, z, wt = load_v3_datasets(specs, lib)

        # Grab 64 sample positions for C++ verification
        sample_pos = []
        with gzip.open(FORGE / 'labels.jsonl.gz', 'rt') as f:
            for line in f:
                for r in json.loads(line)['rows']:
                    if r[2] is None: continue
                    seq = bytes(INITIAL + r[0])
                    lib.position(seq, len(seq))
                    xv = np.empty(116, 'f'); av = np.empty((144, 44), 'f'); mv = np.empty(144, 'f')
                    if lib.extract_v3(ct.c_void_p(xv.ctypes.data), ct.c_void_p(av.ctypes.data), ct.c_void_p(mv.ctypes.data)):
                        sample_pos.append((r[0], xv, av, mv, 1 + len(seq) % 2))
                        if len(sample_pos) >= 64: break
                if len(sample_pos) >= 64: break

    print(f'Extracted {len(x)} pure-teacher positions (train={(valid==0).sum()}, valid={(valid==1).sum()}) in {time.time()-t0:.1f}s', flush=True)
    val_params, val_info = train_value_v3(x, s, valid, z, wt, h1=h1, h2=h2, epochs=60, lr=0.0015, wd=1.2e-3, drop=0.05, seeds=(101, 202, 303))
    print('Value v3:', val_info, flush=True)
    pol_params, pol_info = train_policy_v3(a, mask, s, y, valid, wt, hidden=ph, epochs=30, lr=0.009, wd=1.5e-4, seed=505)
    print('Policy v3:', pol_info, flush=True)

    src = render_v3(val_params, pol_params)
    verify_v3_cpp(src, sample_pos, val_params, pol_params)
    (out_dir / 'player.cpp').write_text(src)
    (out_dir / 'metrics.json').write_text(json.dumps(dict(value=val_info, policy=pol_info, total_samples=int(len(x))), indent=2) + '\n')
    np.savez(out_dir / 'model.npz', *val_params, *[p for sp in pol_params for p in sp])
    print(f'Saved {out_dir / "player.cpp"} ({len(src)} bytes) in {time.time()-t0:.1f}s', flush=True)


if __name__ == '__main__':
    main()
