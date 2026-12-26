"""Rebuild the standalone OJ loss viewer from matches/oj-submission-*/."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATCHES = ROOT / "matches"


def load_versions():
    versions = {1: {"status": "编译错误", "games": []}, 2: {"status": "编译错误", "games": []}}
    for path in sorted(MATCHES.glob("oj-submission-*/losses.jsonl")):
        number = int(path.parent.name.rsplit("-", 1)[1])
        index = json.loads(path.with_name("index.json").read_text(encoding="utf-8"))
        rounds = {item["id"]: item for item in index["rounds"]}
        games = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            game = json.loads(line)
            meta = rounds[game["round_id"]]
            games.append({**game, "url": meta["round_url"], "round": meta["round"],
                          "opponent": meta.get("opponent", "")})
        ids = {game["round_id"] for game in games}
        if len(ids) != len(games) or ids != set(rounds):
            raise ValueError(f"{path}: 棋谱与单局索引不一致")
        versions[number] = {"status": "", "games": games, "snapshot": index.get("snapshot_utc")}
    return [{"number": number, **versions[number]} for number in sorted(versions, reverse=True)]


if __name__ == "__main__":
    data = json.dumps(load_versions(), ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    template = Path(__file__).with_name("replays.template.html").read_text(encoding="utf-8")
    output = MATCHES / "败谱回放.html"
    output.write_text(template.replace("{{ARCHIVE}}", data), encoding="utf-8")
    print(output)
