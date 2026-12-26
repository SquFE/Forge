"""Fit a 30-32-16-1 value network with NumPy; all paths also work on Kaggle."""
import argparse
import gzip
import json
from pathlib import Path
import numpy as np
from board import decode, vcf
from features import features

ROOT = Path(__file__).resolve().parents[1]


def dataset(batch, split, lengths, gamma, output, monte_carlo=False):
    xs, ys, proofs, results = [], [], [], []
    with gzip.open(batch / (split + ".jsonl.gz"), "rt") as rows, gzip.open(
            output / (split + "-labels.jsonl.gz"), "wt") as labels:
        for line in rows:
            r = json.loads(line)
            side, ply, game, z = r["side"], r["ply"], r["game_id"], r["z"]
            stones = decode(r["board"])
            own, rival = stones[side-1], stones[2-side]
            move, length = (0, 0) if monte_carlo else vcf(own, rival)
            remaining = lengths[game] - ply
            y = gamma**(length-1) if length else z * gamma**(remaining-1)
            labels.write(json.dumps(dict(game_id=game, ply=ply, z_game=z, target=y,
                                         vcf_move=move.bit_length()-1 if length else None,
                                         vcf_plies=length or None)) + "\n")
            xs.append(features(own, rival, side))
            ys.append(y)
            proofs.append(bool(length))
            results.append(z)
    return np.stack(xs), np.array(ys, np.float32)[:, None], np.array(proofs), np.array(results)


def forward(x, params):
    w1, b1, w2, b2, w3, b3 = params
    h1 = np.maximum(0, x @ w1 + b1)
    h2 = np.maximum(0, h1 @ w2 + b2)
    return h1, h2, np.tanh(h2 @ w3 + b3)


def fit(train, valid, epochs, seed, initial=None, learning_rate=.001, on_epoch=None):
    x, y = train[:2]
    rng = np.random.default_rng(seed)
    params = []
    if initial is None:
        for inputs, outputs in [(30,32), (32,16), (16,1)]:
            params.extend([(rng.normal(size=(inputs,outputs))*np.sqrt(2/inputs)).astype("f"),
                           np.zeros(outputs, "f")])
    else:
        params = [p.copy() for p in initial]
    first = [np.zeros_like(p) for p in params]
    second = [np.zeros_like(p) for p in params]
    step, best_epoch, best_loss = 0, 0, float("inf")
    if initial is not None:
        best = [p.copy() for p in initial]
        best_loss = float(np.mean((forward(valid[0],initial)[2] - valid[1])**2))
    for epoch in range(1, epochs+1):
        order = rng.permutation(len(x))
        for start in range(0, len(x), 128):
            indices = order[start:start+128]
            xb = x[indices]
            h1, h2, pred = forward(xb, params)
            d3 = (2/len(xb)) * (pred-y[indices]) * (1-pred**2)
            d2 = (d3 @ params[4].T) * (h2 > 0)
            d1 = (d2 @ params[2].T) * (h1 > 0)
            grads = [xb.T @ d1, d1.sum(0), h1.T @ d2, d2.sum(0), h2.T @ d3, d3.sum(0)]
            step += 1
            for p, m, v, g in zip(params, first, second, grads):
                m *= .9
                m += .1*g
                v *= .999
                v += .001*g*g
                p -= learning_rate*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-8)
        loss = float(np.mean((forward(valid[0],params)[2] - valid[1])**2))
        if loss < best_loss:
            best_loss, best_epoch = loss, epoch
            best = [p.copy() for p in params]
        if on_epoch is not None:
            on_epoch(epoch, best_epoch, best)
        if epoch - best_epoch >= 10:
            break
    return best, best_epoch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=ROOT/"data/pilot-v1")
    parser.add_argument("--out", type=Path, default=ROOT/"training/runs/baseline-v1")
    parser.add_argument("--gamma", type=float, default=.99)
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--hint-mc", action="store_true", help="Train V4 from actual hint self-play returns")
    args = parser.parse_args()
    if not 0 < args.gamma <= 1 or args.epochs < 1:
        parser.error("require 0 < gamma <= 1 and positive epochs")
    if args.hint_mc:
        if args.out.resolve() == (ROOT/"training/runs/baseline-v1").resolve():
            parser.error("provide a separate --out directory for V4")
        meta = json.loads((args.data/"source.json").read_text())
        if meta.get("tier") != "hint" or meta["profile"]["noise"] != 0:
            parser.error("expected deterministic hint self-play dataset")
    args.out.mkdir(exist_ok=True, parents=True)
    games = [json.loads(line) for line in (args.data/"games.jsonl").read_text().splitlines()]
    lengths = {r["id"]:len(r["moves"]) for r in games}
    train, valid = [dataset(args.data, s, lengths, args.gamma, args.out, args.hint_mc) for s in ("train","valid")]
    params, epoch = fit(train, valid, args.epochs, 42)
    np.savez(args.out/"value.npz", *params)
    report = dict(gamma=args.gamma, seed=42, best_epoch=epoch, vcf_limit_plies=0 if args.hint_mc else 5)
    if args.hint_mc:
        report.update(target="discounted_terminal_result", initialization="random", source="hint self-play")
    for split, (x,y,proof,z) in zip(("train","valid"),(train, valid)):
        pred = forward(x,params)[2]
        error = (pred-y).ravel()**2
        report[split] = dict(positions=len(x), proofs=int(proof.sum()),
                             corrections=int(np.sum(proof & (z != 1))),
                             mse=float(error.mean()), zero_mse=float(np.mean(y**2)),
                             decisive_game_mse=float(error[z != 0].mean()) if any(z != 0) else None)
    (args.out/"metrics.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
