"""Replay course games independently and export side-to-move value targets."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import random


def replay(game):
    board = [0] * 144
    for row, col, color in [(5, 6, 1), (6, 5, 1), (5, 5, 2), (6, 6, 2)]:
        board[row * 12 + col] = color
    rows = []
    moves = game["moves"]
    winner = None
    for ply, move in enumerate(moves):
        side = 1 + ply % 2
        if winner is not None or type(move) is not int or not 0 <= move < 144 or board[move]:
            raise ValueError(f"Illegal move at {game['id']} ply {ply}")
        rows.append(dict(game_id=game["id"], ply=ply, board="".join(map(str, board)),
                         side=side, move=move))
        board[move] = side
        row, col = divmod(move, 12)
        for dr, dc in [(0, 1), (1, 0), (1, 1), (1, -1)]:
            length = 1
            for sign in [-1, 1]:
                r, c = row + sign * dr, col + sign * dc
                while 0 <= r < 12 and 0 <= c < 12 and board[r * 12 + c] == side:
                    length += 1
                    r += sign * dr
                    c += sign * dc
            if length >= 5:
                winner = side
                break
    if winner is None and 0 not in board:
        winner = 0
    if winner is None or winner != game["winner"]:
        raise ValueError(f"Incorrect or missing terminal result in {game['id']}")
    for row in rows:
        row["z"] = 0 if not winner else (1 if row["side"] == winner else -1)
    return rows


def prepare(batch):
    raw = (batch / "games.jsonl").read_bytes()
    records = [json.loads(line) for line in raw.splitlines()]
    meta = json.loads((batch / "source.json").read_text())
    if len(records) != meta["games"] or len({g["id"] for g in records}) != len(records):
        raise ValueError("Missing or duplicate game IDs")
    seen = set()
    unique = []
    for game in records:
        rows = replay(game)
        if meta.get("tier") == "hint":
            if game.get("teacherFromPly") != 4 or len(rows) <= 4:
                raise ValueError("Expected four book plies followed by hint self-play")
            rows = rows[game["teacherFromPly"]:]
        key = tuple(game["moves"])
        if key not in seen:
            seen.add(key)
            unique.append(rows)
    random.Random(42).shuffle(unique)
    n_valid = max(1, round(len(unique) * 0.15))
    if n_valid >= len(unique):
        raise ValueError("Need at least two distinct games")
    groups = {"train": unique[n_valid:], "valid": unique[:n_valid]}
    summary = dict(raw_games=len(records), unique_games=len(unique),
                   results=dict(Counter(g["winner"] for g in records)),
                   raw_positions=sum(len(g["moves"]) for g in records),
                   games_sha256=hashlib.sha256(raw).hexdigest(), splits={})
    train_states = set()
    for split, games in groups.items():
        count = skipped = 0
        dest = batch / (split + ".jsonl.gz")
        with gzip.GzipFile(str(dest), "wb", mtime=0) as out:
            for rows in games:
                for row in rows:
                    key = row["board"], row["side"]
                    if split == "train":
                        train_states.add(key)
                    elif key in train_states:
                        skipped += 1
                        continue
                    out.write((json.dumps(row, separators=(",", ":")) + "\n").encode())
                    count += 1
        summary["splits"][split] = dict(games=len(games), positions=count,
                                         shared_positions_removed=skipped)
    (batch / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("batch", type=Path)
    prepare(parser.parse_args().batch)
