"""Train the white V3-style player against frozen black checkpoints."""
import argparse
import json
from pathlib import Path
import random
import shutil
import tempfile

import numpy as np

from rl_common import RUNS, V3, build_engine, load, opening_key, openings, play
from train import fit

WHITE_START = RUNS/"rl-value/round-004/white.npz"
BLACK_MODELS = (RUNS/"rl-policy/round-008/black.npz", V3[0],
                RUNS/"rl-value/round-004/black.npz")
BLACK_SLOTS = (0, 2, 3)


def previous_openings():
    seen = set()
    for method in ("rl-policy", "rl-value"):
        for path in (RUNS/method).glob("round-*/*.jsonl"):
            with path.open() as stream:
                for line in stream:
                    seen.add(opening_key(json.loads(line)["opening"]))
    return seen


def white_dataset(records, win_reward):
    features, labels = [], []
    for winner, rows in records:
        x = np.stack(rows)[:, 3:]
        # Feature 29 is one on black-to-move nodes, including the first sampled ply.
        white_return = (0., -1., win_reward)[winner]
        y = np.where(x[:, 29] == 1, -white_return, white_return)
        features.append(x)
        labels.append(y.astype(np.float32))
    return np.concatenate(features), np.concatenate(labels)[:, None]


def white_wdl(winners):
    return [winners.count(2), winners.count(0), winners.count(1)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--games", type=int, default=512, help="training games per round")
    parser.add_argument("--validation", type=int, default=48, help="games for epoch selection")
    parser.add_argument("--arena", type=int, default=120, help="games for checkpoint selection")
    parser.add_argument("--test", type=int, default=192, help="independent final paired comparison")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--win-reward", type=float, default=.25)
    parser.add_argument("--seed", type=int, default=71043)
    parser.add_argument("--out", type=Path, default=RUNS/"rl-white-defense")
    parser.add_argument("--resume-from", type=Path, help="continue an existing run into a new output directory")
    args = parser.parse_args()
    config = {k:v for k,v in vars(args).items() if k not in ("out", "resume_from")}
    if min(args.rounds, args.games, args.validation, args.arena, args.test, args.epochs) < 1:
        parser.error("sample counts, rounds and epochs must be positive")
    if not 0 < args.win_reward <= 1:
        parser.error("win reward must be in (0, 1]")
    if args.out.exists():
        parser.error("output exists; select a new --out for a new run")

    rng, seen = random.Random(args.seed), previous_openings()
    def schedule(n, collect):
        return [(BLACK_SLOTS[i % 3], 1, int(collect), op)
                for i, op in enumerate(openings(rng, seen, n))]

    arena, test = schedule(args.arena, False), schedule(args.test, False)
    initial = load(WHITE_START)
    frozen = [load(p) for p in BLACK_MODELS]
    args.out.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        temp = Path(tmp)
        folder = temp/"result"
        folder.mkdir()
        binary = build_engine(temp)
        def games(white, plan):
            models = [frozen[0], white, frozen[1], frozen[2]]
            return play(binary, temp/"weights.bin", models, plan, gamma=1, depth=4)

        def evaluate(white, plan):
            return [winner for winner, _ in games(white, plan)]

        arena_results = [evaluate(initial, arena)]
        current = initial
        reports = []
        if args.resume_from:
            source = args.resume_from
            prior = json.loads((source/"metrics.json").read_text())
            completed = len(prior["rounds"])
            if config != dict(prior["config"], rounds=args.rounds) or not 0 < completed < args.rounds:
                parser.error("continuation requires the same settings and a larger round count")
            saved = [json.loads(line) for line in (source/"selection.jsonl").read_text().splitlines()]
            if [(r["black_slot"], r["opening"]) for r in saved] != [(b,o) for b,_,_,o in arena]:
                parser.error("selection openings changed")
            arena_results = [list(w) for w in zip(*(r["winners"] for r in saved))]
            reports = prior["rounds"].copy()
            for iteration in range(1, completed+1):
                name = f"round-{iteration:03d}"
                plan = schedule(args.games, True) + schedule(args.validation, True)
                history = [json.loads(line) for line in (source/name/"games.jsonl").read_text().splitlines()]
                if [(r["black_slot"], r["opening"]) for r in history] != [(b,o) for b,_,_,o in plan]:
                    parser.error(f"cannot reproduce opening sequence for {name}")
                shutil.copytree(source/name, folder/name)
            current = load(folder/f"round-{completed:03d}"/"white.npz")
        for iteration in range(len(reports)+1, args.rounds+1):
            train_plan = schedule(args.games, True)
            valid_plan = schedule(args.validation, True)
            plan = train_plan + valid_plan
            records = games(current, plan)
            train = white_dataset(records[:args.games], args.win_reward)
            valid = white_dataset(records[args.games:], args.win_reward)
            current, epoch = fit(train, valid, args.epochs, args.seed+iteration,
                                 initial=current, learning_rate=.0003)
            checkpoint = folder/f"round-{iteration:03d}"
            checkpoint.mkdir()
            np.savez(checkpoint/"white.npz", *current)
            scores = evaluate(current, arena)
            arena_results.append(scores)
            reports.append(dict(round=iteration, best_epoch=int(epoch), train_positions=len(train[0]),
                                validation_positions=len(valid[0]), arena_wdl=white_wdl(scores)))
            with (checkpoint/"games.jsonl").open("w") as out:
                for i, ((black, _, _, op), (winner, rows)) in enumerate(zip(plan, records)):
                    print(json.dumps(dict(split="train" if i<args.games else "validation",
                                          opening=op, black_slot=black, winner=winner,
                                          moves=[int(r[0]) for r in rows])), file=out)
            print(reports[-1], flush=True)

        # Compare the best trained candidate with its initializer on untouched openings.
        best = min(range(1, len(arena_results)),
                   key=lambda i: (arena_results[i].count(1), -arena_results[i].count(2), i))
        selected = folder/"selected"
        selected.mkdir()
        shutil.copyfile(BLACK_MODELS[0], selected/"black.npz")
        shutil.copyfile(folder/f"round-{best:03d}"/"white.npz", selected/"white.npz")
        before = evaluate(initial, test)
        after = evaluate(load(selected/"white.npz"), test)
        final = after if best == args.rounds else evaluate(current, test)
        for name, plan, results in [("selection", arena, arena_results),
                                    ("test", test, [before, after, final])]:
            with (folder/(name+".jsonl")).open("w") as out:
                for i, (black, _, _, op) in enumerate(plan):
                    print(json.dumps(dict(opening=op, black_slot=black,
                                          winners=[r[i] for r in results])), file=out)
        report = dict(config=config, gamma=1, depth=4, width=8, learning_rate=.0003,
                      white_initial=str(WHITE_START.relative_to(RUNS)),
                      frozen_black={slot:str(p.relative_to(RUNS)) for slot,p in zip(BLACK_SLOTS, BLACK_MODELS)},
                      baseline_arena_wdl=white_wdl(arena_results[0]), rounds=reports,
                      selected_training_round=best, baseline_test_wdl=white_wdl(before),
                      selected_test_wdl=white_wdl(after), final_test_wdl=white_wdl(final),
                      test_columns=["initial", f"round-{best:03d}", f"round-{args.rounds:03d}"])
        (folder/"metrics.json").write_text(json.dumps(report, indent=2)+"\n")
        folder.rename(args.out)
        print("Test W/D/L:", report["baseline_test_wdl"], "->", report["selected_test_wdl"])


if __name__ == "__main__":
    main()
