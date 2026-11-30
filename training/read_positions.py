"""Stream pre-move boards, absolute side and side-to-move game outcomes."""
import gzip
import json


def positions(batch, split):
    if split not in ("train", "valid"):
        raise ValueError("split must be train or valid")
    with gzip.open(batch / (split + ".jsonl.gz"), "rt", encoding="utf-8") as data:
        for line in data:
            row = json.loads(line)
            cells = list(map(int, row["board"]))
            yield [cells[i:i + 12] for i in range(0, 144, 12)], row["side"], row["z"]
