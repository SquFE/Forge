"""Build the standalone candidate-trial comparison and replay its losses by search profile."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "training/runs/candidate-trial"
START = "".join("1" if p in (66,77) else "2" if p in (65,78) else "0" for p in range(144))
NAMES = ["原排序","同档优先防守","防守保留名额","试下后评估威胁"]


def build():
    r = json.loads((RUN/"metrics.json").read_text())
    games = [json.loads(line) for line in (RUN/"arena.jsonl").read_text().splitlines()]
    groups, rows = [], []
    for i,(name,(rule,depth,width,_)) in enumerate(r["configs"].items(),1):
        label = f"{NAMES[rule]} · {depth}×{width}"
        arena = r["arena"][name]
        win,draw,loss = [arena["counts"].get(k,0) for k in ("win","draw","loss")]
        n = win+draw+loss
        white = arena["by_side"]["2"]
        rows.append(f"<tr><th>{label}</th><td>{win} / {draw} / {loss}</td><td>"
                    f"<meter min='0' max='{n}' value='{win+draw/2}'></meter> {(win+draw/2)/n:.1%}</td>"
                    f"<td>{white.get('win',0)} / {white.get('draw',0)} / {white.get('loss',0)}</td>"
                    f"<td>{arena['p95_ms']:.1f} ms</td></tr>")
        losses = sorted((g for g in games if g["profile"]==name and g["winner"]==3-g["own_side"]),
                        key=lambda g:(g["opening"],g["own_side"]))
        assert len(losses)==loss
        groups.append(dict(number=-i,label=label,status="",games=[
            dict(own_side=g["own_side"],winner=g["winner"],round=j,moves=g["moves"],initial_board=START,
                 opponent="冻结的 OJ 第 3 次提交"+(" · 固定前四手" if g["opening"] else " · 标准开局"))
            for j,g in enumerate(losses,1)]))
    summary = f"""<section class="panel" style="margin-bottom:16px;overflow-x:auto">
<h2>候选规则与搜索深度</h2><p class="muted">每组 {r['pairs']} 个相同开局，交换黑白。得分率按胜 1、和 0.5、负 0 计算。</p>
<table><thead><tr><th>规则 · 深度×宽度</th><th>胜 / 和 / 负</th><th>得分率</th><th>执白胜 / 和 / 负</th><th>每步 P95</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<p>本轮同预算对照中，6×10 的原排序与试下后评估威胁得分接近。后者执白输得更少，每步耗时更高。</p>
<p>全部规则在 500 道留出题上都命中标注点。旧版已覆盖直接成五和必堵点；第 17、29 局第 8 手的已知预防点，在四个主配置里都未进入候选。</p>
<p class="muted">训练使用 5 个 epoch，所有配置共用微调后的黑白价值网。以下按实验配置查看败局。</p></section>"""
    template = Path(__file__).with_name("replays.template.html").read_text()
    html = template.replace("OJ 对局档案","本地换色对局").replace("五子棋 · 败谱回放","五子棋 · 候选规则实验")
    html = html.replace("<main>","<main>"+summary).replace("</style>","table{border-collapse:collapse;margin:12px 0;width:100%;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:6px;border-bottom:1px solid #deded4;white-space:nowrap}meter{width:64px}</style>")
    (RUN/"实验回放.html").write_text(html.replace("{{ARCHIVE}}",json.dumps(groups,ensure_ascii=False,separators=(",",":"))))


if __name__=="__main__":
    build()
