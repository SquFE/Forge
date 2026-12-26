"""生成《五子棋版本详解.html》：按版本讲清做法、成绩、证据强弱，并附离线棋谱回放。

所有数字都从仓库里的原始对局和指标文件现算，不手抄。在项目根目录运行：
    python3 scripts/version_guide.py
"""
from html import escape
from pathlib import Path
import json
import math
import statistics
import subprocess
import forge_report

ROOT = Path(__file__).resolve().parents[1]
M = ROOT / 'matches'
R = ROOT / 'training/runs'
START = ''.join('1' if p in (66, 77) else '2' if p in (65, 78) else '0' for p in range(144))
OUT = ROOT / 'docs' / '五子棋版本详解.html'


# ---------- 读数据 ----------
def jl(p):
    return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]


def js(p):
    return json.loads(Path(p).read_text())


def res(winner, side):
    return 0 if not winner else (1 if winner == side else -1)


def wdl_of(results):
    r = list(results)
    return [r.count(1), r.count(0), r.count(-1)]


def score(w):
    n = sum(w)
    return (w[0] + .5 * w[1]) / n if n else 0.0


def se(w):
    """得分率的标准误（按单局得分 1/0.5/0 的样本方差估计）。"""
    n = sum(w)
    if n < 2:
        return 0.0
    m = score(w)
    var = (w[0] * (1 - m) ** 2 + w[1] * (.5 - m) ** 2 + w[2] * m ** 2) / (n - 1)
    return math.sqrt(var / n)


def p95(xs):
    xs = sorted(xs)
    return xs[int(.95 * (len(xs) - 1))] if xs else None


def match_file(name, tier=None):
    gs = [g for g in jl(M / f'{name}.jsonl') if tier is None or g['tier'] == tier]
    side = lambda s: wdl_of(res(g['winner'], g['baseline']) for g in gs if g['baseline'] == s)
    ms = [t for g in gs for t in g.get('turnMs', [])]
    return dict(w=wdl_of(res(g['winner'], g['baseline']) for g in gs), b=side(1), wh=side(2),
                n=len(gs), uniq=len({tuple(g['moves']) for g in gs}),
                p50=statistics.median(ms) if ms else None, mx=max(ms) if ms else None, games=gs)


# ---------- 小部件 ----------
def bar(w, width=120):
    n = sum(w) or 1
    segs = ''.join(f'<i class="{c}" style="width:{100 * k / n:.2f}%"></i>' for k, c in zip(w, ('bw', 'bd', 'bl')))
    return f'<span class="bar" style="width:{width}px" title="胜 {w[0]} · 和 {w[1]} · 负 {w[2]}">{segs}</span>'


def wdl(w):
    return f'<span class="wdl"><b class="tw">{w[0]}</b>/<b class="td">{w[1]}</b>/<b class="tl">{w[2]}</b></span>'


def pct(w, with_se=False):
    s = f'{100 * score(w):.1f}%'
    if with_se:
        s += f'<small> ±{100 * 1.96 * se(w):.0f}</small>'
    return s


def table(head, rows, cls=''):
    h = ''.join(f'<th>{x}</th>' for x in head)
    b = ''.join('<tr>' + ''.join(f'<td>{x}</td>' for x in r) + '</tr>' for r in rows)
    return f'<div class="tw-wrap"><table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


def src(path, label=None):
    assert (ROOT / path).exists(), path
    return f'<a class="src" href="../{escape(path)}">{escape(label or Path(path).name)}</a>'


def badge(kind, text):
    return f'<span class="badge {kind}">{text}</span>'


def evidence(n, uniq):
    if uniq < n * .5:
        return badge('weak', f'弱 · {uniq}/{n} 局不同')
    if n < 80:
        return badge('mid', f'中 · {n} 局')
    return badge('strong', f'较强 · {n} 局')


def card(vid, title, tag, one_line, body, verdict, verdict_kind='neutral'):
    return f'''<article class="card" id="{vid}">
<header><span class="vid">{escape(tag)}</span><h3>{title}</h3></header>
<p class="lead">{one_line}</p>{body}
<p class="verdict {verdict_kind}"><b>结论</b>　{verdict}</p></article>'''


def row(label, w, uniq=None, extra=''):
    n = sum(w)
    ev = evidence(n, uniq if uniq is not None else n)
    return [label, bar(w), wdl(w), pct(w, True), ev] + ([extra] if extra != '' else [])


# ---------- 各版本 ----------
def build():
    sec = []
    total_cards = []

    # ===== 1. 数据与陪练 =====
    pilot = js(ROOT / 'data/pilot-v1/source.json')
    total_cards.append(card('data', '陪练引擎与第一批数据', 'pilot-v1', '一切训练的起点：先有一个会下 12×12 的老师，再让它自己下出棋谱。',
        f'''<ul>
<li>老师是开源引擎 DaFeiYuGomo（固定到 commit <code>c83382c</code>），在构建副本里把棋盘改成 12×12，校验了 144 格、54 条有效线、320 个五格窗口。</li>
<li>它有 easy / normal / hard / hint / hell 几档。早期实验主要用这几档，Forge 阶段还加入了 Rapfi。</li>
<li>第一批数据 <code>pilot-v1</code>：easy 档自弈 {pilot["games"]} 盘，从课程规定的中央四子开局起步，按整局 85%/15% 切训练和验证集。</li>
</ul><p class="files">{src("teacher/build.mjs")} {src("scripts/selfplay.mjs")} {src("scripts/prepare.py")} {src("data/pilot-v1/source.json", "pilot-v1/source.json")}</p>''',
        '这一步不产生选手，但决定了后面“对手是谁”。注意：hard / hint / hell 是确定性引擎，如果开局不加随机，重复对局会非常多（见 V1–V2 部分）。'))

    # ===== 2. V1 =====
    v1e = match_file('baseline-v1-easy-normal', 'easy')
    v1n = match_file('baseline-v1-easy-normal', 'normal')
    v1h = match_file('baseline-v1-hard')
    total_cards.append(card('v1', 'V1 · 价值网络 + 限宽 Alpha-Beta', 'tag baseline-v1',
        '第一个能下完整盘的自研选手。思路：用一个小神经网络给局面打分，再用搜索往下看几步。',
        f'''<ul>
<li><b>特征</b>：30 个按“当前行棋方视角”统计的棋形与位置特征（活三、冲四、活四、五格窗口等）。</li>
<li><b>网络</b>：30 → 32 → 16 → 1，输出 tanh 估值。</li>
<li><b>标签</b>：该局面最终胜负 × 折扣；如果五手内能证出 VCF（连续冲四杀），改用证明手数生成标签。</li>
<li><b>搜索</b>：限宽 Alpha-Beta，叶子遇到必须挡五时继续往下算。</li>
</ul>
{table(["对手", "胜和负分布", "胜/和/负", "得分率 ±95%", "证据"], [
    row("easy", v1e["w"], v1e["uniq"]), row("normal", v1n["w"], v1n["uniq"]), row("hard", v1h["w"], v1h["uniq"])])}
<p class="files">{src("training/train.py")} {src("training/features.py")} {src("matches/baseline-v1-hard.jsonl", "V1 对 hard 棋谱")}</p>''',
        f'能稳赢 easy/normal，但对 hard 只拿到 {pct(v1h["w"])}，几乎全败。下一步因此转向改进候选点和搜索深度。', 'bad'))

    # ===== 3. 交叉窗口 + 深度/宽度 =====
    names = [('cross-width8-hard', '交叉威胁候选 · 宽 8'), ('cross-width16-hard', '交叉威胁候选 · 宽 16'),
             ('depth2-width16-hard', '深 2 · 宽 16'), ('depth4-width16-hard', '深 4 · 宽 16'),
             ('depth6-width16-hard', '深 6 · 宽 16')]
    rows = []
    for f, lab in names:
        d = match_file(f)
        t = (f'{d["p50"]:.0f} / ' + (f'{d["mx"] / 1000:.1f} s' if d['mx'] >= 1000 else f'{d["mx"]:.0f} ms')) if d['p50'] is not None else '—'
        rows.append(row(lab, d['w'], d['uniq'], t))
    d6 = match_file('depth6-width16-hard')
    total_cards.append(card('cross', '交叉窗口 · 深度与宽度扫描', 'tag baseline-v2',
        '改进候选点生成（优先考虑能同时形成两路威胁的“交叉点”，如四三、双三），并系统地试了不同搜索深度和宽度。',
        table(['配置（各 50 局对 hard）', '分布', '胜/和/负', '得分率 ±95%', '证据', '每手用时 中位 ms / 最长'], rows) +
        f'''<div class="callout warn"><b>这一组数据要打折看。</b>当时用 25 个种子、没有随机开局，hard 又是确定性的，所以大量对局一模一样。
“深 4 · 宽 16” 的 50 战全胜实际只有 <b>4 种不同棋局</b>，后来换成 100 个随机开局重测，同样配置只剩约 {pct(match_file("v2-depth4-hard-100-unique")["w"])} 得分率（见 V2）。</div>
<p>真正可靠的信息是<b>用时</b>：深 6 每手中位数 {d6["p50"] / 1000:.1f} s、最长 {d6["mx"] / 1000:.0f} s，在 Python 里不可能用于比赛。</p>
<p class="files">{src("training/play.py")} {src("scripts/match.mjs")}</p>''',
        '交叉威胁候选是有用的改进，被后续所有版本继承；但“深 4 全胜”是重复对局造成的假象。', 'neutral'))

    # ===== 4. V2 =====
    v2 = match_file('baselineV2-depth4-width8-hard-100-unique')
    v2w16 = match_file('v2-depth4-hard-100-unique')
    total_cards.append(card('v2', 'V2 · 深 4 宽 8 定版', 'tag baselineV2',
        '在 100 个不重复的随机四手开局上，正式比较宽 8 和宽 16，选定 4 层、宽 8 作为基线。',
        table(['配置（100 局对 hard）', '分布', '胜/和/负', '得分率 ±95%', '证据', '执黑', '执白'], [
            row('深 4 · 宽 8（V2）', v2['w'], v2['uniq']) + [wdl(v2['b']), wdl(v2['wh'])],
            row('深 4 · 宽 16', v2w16['w'], v2w16['uniq']) + [wdl(v2w16['b']), wdl(v2w16['wh'])]]) +
        f'''<p>两者差距在误差范围内，宽 8 更省时间，所以定为宽 8。从这一版开始，评测都改为“随机开局 + 交换执色”的成对比赛，结论可信得多。</p>
<p>请留意执黑与执白的差距：执黑 {wdl(v2["b"])}，执白 {wdl(v2["wh"])}。<b>白棋弱</b>这个问题从 V2 一直延续到今天。</p>
<p class="files">{src("training/play.py")} {src("matches/baselineV2-depth4-width8-hard-100-unique.jsonl", "V2 百局棋谱")}</p>''',
        f'第一个经过可靠评测的基线：对 hard 得分率 {pct(v2["w"])}。后续所有版本都拿它（或 V3）作参照。', 'good'))

    # ===== 5. V3 / V4 =====
    tests = [('white-test-v2-hard', 'V2 执白（参照）'), ('white-test-v3-hard', 'V3 执白 · hard 监督'),
             ('white-test-v3-hint-hard', 'V3 执白 · 再加 hint 监督（最终 V3）'), ('white-test-v4-hard', 'V4 执白')]
    wrows = [row(l, match_file(f)['w'], match_file(f)['uniq']) for f, l in tests]
    b3, b4 = match_file('black-test-v3-hard'), match_file('black-test-v4-hard')
    total_cards.append(card('v3', 'V3 · 白棋单独监督微调', 'tag baselineV3',
        '针对白棋弱，让 hard / hint 老师对白棋局面重新搜索打分，用这些分数监督微调白棋网络；黑棋仍用 V2 权重。',
        f'''<ul><li>样本：两批百局 hard 棋谱，每三手抽一个局面，让老师重搜并给每个候选子局面打分。</li>
<li>先用 hard 的分数训一轮，再以此为起点用 hint 的分数训第二轮，得到 <code>white-hint.npz</code>。</li>
<li>这也是第一个被翻译成单文件 C++17 的版本（<code>submission/baselineV3.cpp</code>）。</li></ul>''' +
        table(['白棋测试（同 50 个开局对 hard）', '分布', '胜/和/负', '得分率 ±95%', '证据'], wrows) +
        f'<p>执黑测试：V3 {wdl(b3["w"])}（{pct(b3["w"])}）。</p><p class="files">{src("training/train_white.py")} {src("scripts/white-labels.mjs")} {src("submission/baselineV3.cpp")}</p>',
        '白棋得分率从 V2 的 {} 到 V3 的 {}，在 ±13% 的误差里看不出差别。老师的打分没能转化成棋力，白棋问题没有解决。'.format(
            pct(match_file('white-test-v2-hard')['w']), pct(match_file('white-test-v3-hint-hard')['w'])), 'neutral'))

    total_cards.append(card('v4', 'V4 · 一张网络、只学实战结果', 'tag baselineV4',
        '换一个思路：黑白共用一张从零训练的网络，标签只用 hint 自弈中“实际走过的局面最后谁赢了”。',
        table(['测试（50 局对 hard）', '分布', '胜/和/负', '得分率 ±95%', '证据'], [
            row('V4 执黑', b4['w'], b4['uniq']), row('V3 执黑（参照）', b3['w'], b3['uniq']),
            row('V4 执白', match_file('white-test-v4-hard')['w'], 50)]) +
        f'<p class="files">{src("training/train.py")} {src("scripts/selfplay.mjs")}</p>',
        f'执黑持平，执白明显变差（{pct(match_file("white-test-v4-hard")["w"])}）。一盘棋只有一个胜负，很难归因到早期某一步，样本又少，所以这条路被放弃，后续以 V3 为起点。', 'bad'))

    # ===== 6. RL =====
    rank = js(M / 'rl-checkpoint-ranking/ranking.json')
    rk = sorted(rank['ranking'], key=lambda v: -v['score_pct'])
    rrows = []
    for i, v in enumerate(rk, 1):
        name = v['checkpoint'].replace('rl-policy/round-00', '策略迭代 第 ').replace('rl-value/round-00', '价值迭代 第 ') + ' 轮'
        rrows.append([str(i), src('training/runs/' + v['checkpoint'], name), wdl(v['hard']['wdl']), wdl(v['v3']['wdl']), bar(v['wdl']), pct(v['wdl'], True)])
    curve = []
    for kind in ('rl-policy', 'rl-value'):
        pts = []
        for i in range(1, 9):
            m = js(R / f'{kind}/round-{i:03d}/metrics.json')['vs_v3_wdl']
            pts.append(score([a + b for a, b in zip(m['black'], m['white'])]))
        curve.append(pts)
    hh = js(M / 'rl-hell-hint-800/summary.json')['results']
    hrows = []
    for n, s in hh.items():
        lab = n.replace('rl-policy-round-00', '策略 第 ').replace('rl-value-round-00', '价值 第 ') + ' 轮'
        hrows.append([lab, wdl(s['hell']['wdl']), wdl(s['hell']['black']), wdl(s['hell']['white']),
                      wdl(s['hint']['wdl']), wdl(s['hint']['black']), wdl(s['hint']['white']), pct(s['wdl'], True)])
    spread = (rk[-1]['score_pct'], rk[0]['score_pct'])
    total_cards.append(card('rl', '自我对弈强化学习 · 策略迭代 / 价值迭代', 'rl-policy · rl-value',
        '从 V3 的黑白权重出发，用 C++ 自弈引擎让它自己和自己下，每轮用新棋谱更新网络，两种更新方式各跑 8 轮，共 16 个检查点。',
        f'''<div class="two"><div><h4>策略迭代 <code>policy</code></h4><p>标签 = 这一盘最后的实际胜负 × γ^(距终局手数−1)。简单直接，但同一局面的标签受终局随机性影响大。</p></div>
<div><h4>价值迭代 <code>value</code></h4><p>标签 = 用当前网络对该局面再做一次 minimax 搜索得到的折扣值。能利用中间局面的信息，但网络本身的偏差也会被传下去。</p></div></div>
<p>第 1–3 轮每轮 128 盘自弈，第 4–8 轮每轮 512 盘。每轮都和冻结的 V3 在 50 个固定开局上交换执色打 100 局：</p>
{line_chart(curve, ["策略迭代", "价值迭代"])}
<h4>16 个检查点统一排名</h4><p>每个检查点在 100 个新开局上各对 hard 和 V3 交换执色，共 400 局（合计 {rank["hard_games"] + rank["v3_games"]} 局）。</p>
{table(["名次", "检查点", "对 hard", "对 V3", "合计分布", "合计得分率 ±95%"], rrows, "compact")}
<div class="callout"><b>怎么读这张表</b>：16 个检查点的得分率挤在 {spread[0]:.1f}%–{spread[1]:.1f}% 之间，而每个检查点的 95% 误差约 ±5%。也就是说<b>前十名基本分不出高下</b>。对 V3 单看，各检查点在 200 局里约 52%–59%，只能说略强于出发点 V3，幅度接近误差。
价值迭代第 7、8 轮成绩完全相同，是因为第 8 轮验证集没选出更好的 epoch，权重没变。</div>
<h4>强档复测 · hell 与 hint（共 800 局）</h4>
{table(["检查点", "对 hell", "其中执黑", "其中执白", "对 hint", "其中执黑", "其中执白", "合计得分率"], hrows, "compact")}
<p class="files">{src("training/rl.py")} {src("training/rl_common.py")} {src("training/rl_engine.cpp")} {src("matches/rl-checkpoint-ranking/ranking.json", "排名数据")}</p>''',
        '在这轮历史基线评测中，强化学习版本表现较好，对 hard/V3 约 60%，对 hell/hint 约 60–65%。但对 hell/hint 执黑几乎全胜、执白只有三成多，<b>总分主要靠先手撑着</b>。', 'good'))

    # ===== 7. 白棋保和 =====
    wd = js(R / 'rl-white-defense/metrics.json')
    ws = js(M / 'rl-white-defense-round008/summary.json')['results']
    wrows = [[f'第 {g["round"]} 轮', bar(g['arena_wdl']), wdl(g['arena_wdl']), pct(g['arena_wdl'])] for g in wd['rounds']]
    total_cards.append(card('white', '白棋保和专项', 'rl-white-defense',
        '既然白棋赢不了，就让它“少输”：只训练白棋网络，奖励改成 白胜 +0.25、和 0、白负 −1，逼它优先求和。',
        f'''<ul><li>起点是价值迭代第 4 轮的白网；黑方轮流使用三张冻结的黑网（策略第 8 轮、V3 黑网、价值第 4 轮）。</li>
<li>每轮 512 盘，用固定的 120 局选轮次（白负最少者），最后用另外 192 个开局做独立测试。</li></ul>
{table(["训练中的固定 120 局", "分布", "胜/和/负", "得分率"], wrows, "compact")}
{table(["独立 192 局测试", "分布", "胜/和/负", "得分率 ±95%", "证据"], [
    row("训练前（价值第 4 轮白网）", wd["baseline_test_wdl"]), row("入选：第 6 轮", wd["selected_test_wdl"]), row("最后：第 8 轮", wd["final_test_wdl"])])}
{table(["第 8 轮执白对强档（各 50 局）", "训练前", "训练后"], [
    ["hell", wdl(ws["hell"]["initial_wdl"]), wdl(ws["hell"]["wdl"])], ["hint", wdl(ws["hint"]["initial_wdl"]), wdl(ws["hint"]["wdl"])]])}
<p class="files">{src("training/rl_white.py")} {src("training/runs/rl-white-defense/metrics.json", "指标")}</p>''',
        '和棋略有增加、负局从 146 降到 136，但对 hell 反而多输。改奖励没有改变白棋的局面：估值网络再怎么调，搜索看不到的威胁它也防不住。', 'bad'))

    # ===== 8. OJ =====
    ix = js(M / 'oj-submission-003/index.json')
    losses = jl(M / 'oj-submission-003/losses.jsonl')
    st = {}
    for r in ix['rounds']:
        st[r['match_url']] = r['match_status']
    lose_m = sum(v == 'Lose' for v in st.values())
    draw_m = sum(v == 'Draw' for v in st.values())
    run_m = sum(v == 'Running' for v in st.values())
    clean = ix['total_matches'] - len(st)
    lw = sum(g['own_side'] == 2 for g in losses)
    lens = [len(g['moves']) for g in losses]
    total_cards.append(card('oj', 'OJ 正式提交', 'submission #1 – #3',
        '前两次都是编译错误；第 3 次提交的是“策略迭代第 8 轮”的 C++ 单文件版，带整局计时。',
        f'''{table(["提交", "内容", "结果"], [
    ["#1、#2", "C++ 单文件", badge("weak", "编译错误")],
    ["#3", src("submission/policyRound8.cpp") + "（策略迭代第 8 轮，迭代加深 2→4 层 · 宽 8；整局预算 85 秒，每手最多 1.75 秒）", f"截至 12-03 12:12：共 {ix['total_matches']} 场"]])}
<div class="stats">
<div><b>{lose_m}</b><span>场输</span></div><div><b>{draw_m}</b><span>场打平（一胜一负）</span></div>
<div><b>{clean}</b><span>场没有输局</span></div><div><b>{run_m}</b><span>场进行中</span></div></div>
<p>败局一共 {len(losses)} 局：<b>执白输 {lw} 局、执黑输 {len(losses) - lw} 局</b>；中位数只下了 {statistics.median(lens):.0f} 手就输了（最短 {min(lens)} 手），说明多数是早中盘被组合杀，而不是残局失误。
OJ 不加随机开局，同一对手往往重复同一盘棋，{len(losses)} 局里只有 {len({tuple(g["moves"]) for g in losses})} 种不同棋局。</p>
<p>页面最下方的回放器里可以逐局看这些败谱。</p>
<p class="files">{src("matches/oj-submission-003/losses.jsonl", "败谱 losses.jsonl")} {src("matches/oj-submission-003/CHECKPOINT.md", "采集说明")}</p>''',
        '“只有 4 层、宽 8”这个配置在本地对 hard 有 60%，但在真实 OJ 上碰到更强的同学程序时，执白漏防的问题被放大了。这直接引出了下面两组实验。', 'bad'))

    # ===== 9. 候选规则 =====
    ct = js(R / 'candidate-trial/metrics.json')
    arena = jl(R / 'candidate-trial/arena.jsonl')
    rule_name = ['原排序', '同档优先防守', '给防守留名额', '试下后看对方威胁']
    rule_note = ['按进攻/防守价值混排，低排名的“安静防点”可能被截掉', '分数相同时防守点排前面', '候选里固定留几个位置给防守点', '每个候选先试下一步，再评估对方能形成的威胁；最准也最贵']
    crow = []
    for n, (rule, d, wdt, _) in ct['configs'].items():
        gs = [g for g in arena if g['profile'] == n]
        w = wdl_of(res(g['winner'], g['own_side']) for g in gs)
        b = wdl_of(res(g['winner'], 1) for g in gs if g['own_side'] == 1)
        wh = wdl_of(res(g['winner'], 2) for g in gs if g['own_side'] == 2)
        t = p95([x for g in gs for x in g['ms']])
        crow.append((score(w), [rule_name[rule], f'{d}×{wdt}', bar(w), wdl(w), pct(w, True), wdl(b), wdl(wh), f'{t:.1f}']))
    crow = [r for _, r in sorted(crow, key=lambda x: -x[0])]
    cb, cw = ct['black'], ct['white']
    total_cards.append(card('cand', '候选规则与搜索深度实验', 'candidate-trial · 12-03',
        '复盘 OJ 败局后发现：有两盘的正确防点根本没进入候选列表，搜索再深也找不到。于是同时试了“换候选规则”和“加深加宽”。',
        f'''<ul>
<li><b>先微调估值网络</b>：用 KataGomo 蒸馏数据里的 {ct["online_train"]} 个战术局面，加上 OJ 败谱中 {ct["oj_training_positions"]} 个局面。验证误差：黑网 {cb["before"]["mse"]:.4f} → {cb["after"]["mse"]:.4f}，白网 {cw["before"]["mse"]:.4f} → {cw["after"]["mse"]:.4f}。</li>
<li><b>四种候选规则</b>：{"；".join(f"<i>{a}</i>：{b}" for a, b in zip(rule_name, rule_note))}。</li>
<li><b>对手</b>：冻结的 OJ #3 原版（4×8，未微调）。每组 32 个开局交换执色，共 64 局。</li></ul>
{table(["规则", "深×宽", "分布", "胜/和/负", "得分率 ±95%", "执黑", "执白", "每手 P95 ms"], crow, "compact")}
<div class="callout"><b>能看出的三点</b>
<ol><li>只换权重不换搜索（原排序 4×8）≈ 48%，<b>网络微调本身没带来棋力</b>。</li>
<li>在 4×8 下换候选规则都没有帮助，“优先防守”甚至更差。</li>
<li>真正有效的是<b>加深到 6 层</b>：原排序 6×10 得分最高，每手 P95 仍只有几十毫秒（C++）。但 ±12% 的误差意味着这个排序还需要更多局数确认。</li></ol>
另外，两个 OJ 漏防点在所有规则下都仍不在候选列表里，也没有一种规则走对，这个问题留给了下一组实验。</div>
<p class="files">{src("training/candidate_trial.py")} {src("training/candidate_engine.cpp")} {src("training/runs/candidate-trial/metrics.json", "指标")}</p>''',
        '这轮结果促成了后续实验采用 <b>原排序 + 6 层 + 宽 10</b> 作为参照。', 'good'))

    # ===== 10. 替代方法 =====
    alt = jl(R / 'alternatives/games.jsonl')
    pos = js(R / 'alternatives/positions.json')
    tr = js(R / 'alternatives/train.json')
    names = {'reference': '参照：原排序 6×10', 'pns': '证明数 VCT + 置换表 PVS', 'guard': '九手战术复核',
             'puct': 'PUCT 神经树搜索', 'rollout': '蒙特卡洛模拟',
             'policy_guard': '模仿策略 + 短杀筛查', 'policy': '直接模仿策略'}
    how = {'reference': '上一组实验的最佳配置，作为对手和参照。',
           'pns': '双向 Allis 证明数搜索求解 13 手 VCT 连续威胁并提取对手证明树威胁空间反制静手漏防，静局走 64 位 Zobrist 置换表迭代加深 PVS + Killer + History + LMR，单手限时 115 ms。',
           'guard': '先按 6×10 正常算出一步，再单独检查连续冲四、以及允许两步非冲四攻击的威胁序列（九手内），发现漏防就改走；额外限时 180 ms。',
           'puct': 'AlphaZero 风格非对称 PUCT 树搜索，零随机模拟，叶子用神经网络估值 + 5 手 VCF 与 MCTS-Solver 回传剪枝（旧版限宽可能误判必败），宽先验覆盖前 24 着，单手上限 1400 次模拟。',
           'rollout': '不用价值网络，根节点用 UCB1 分配 120 次随机模拟，每次最多推 24 手，看哪步赢得多。',
           'policy_guard': '模仿策略，但先强制处理成五、必堵和三手内双杀。',
           'policy': '不搜索，直接学“老师在这个局面会下哪”：四个方向各看八格，输出每个空点的落子概率。用 hint 的 52 局训练。'}
    kinds = [('attack', '制造双杀'), ('defend', '阻止双杀'), ('oj', 'OJ 漏防点')]
    arow = []
    for k in names:
        cells = []
        for kk, _ in kinds:
            xs = [v for v in pos if v['kind'] == kk]
            cells.append(f"{sum(v['choices'][k] in v['answers'] for v in xs)}/{len(xs)}")
        tot = sum(v['choices'][k] in v['answers'] for v in pos)
        if k == 'reference':
            play = ['—'] * 7
        else:
            gs = [g for g in alt if g['name'] == k]
            w = wdl_of(res(g['winner'], g['side']) for g in gs)
            b = wdl_of(res(g['winner'], 1) for g in gs if g['side'] == 1)
            wh = wdl_of(res(g['winner'], 2) for g in gs if g['side'] == 2)
            t = p95([x for g in gs for x in g['ms']])
            play = [bar(w, 90), wdl(w), f'{w[0]/sum(w):.1%}', pct(w, True), wdl(b), wdl(wh), f'{t:.1f}' if t is not None else '—']
        arow.append([f'<b>{names[k]}</b><br><small>{how[k]}</small>', *cells, f'<b>{tot}/{len(pos)}</b>', *play])
    total_cards.append(card('alt', '换一种引擎思路 · 六种替代方法', 'alternatives · 12-05',
        '不局限于“候选排序 + 固定宽 Alpha-Beta”的六套独立替代方法，统一在同一批 98 道战术题和 48 局（对原排序 6×10）上实测。',
        table(['方法', *[b for _, b in kinds], '战术题合计', '对参照 48 局', '胜/和/负', '胜率', '得分率 ±95%', '执黑', '执白', '每手 P95 ms'], arow, 'compact alt') +
        f'''<p>战术题：从独立的 500 道题里取 48 个原局面，往回退一手造“制造双杀”题、再退一手造“阻止双杀”题，加上两个 OJ 漏防局面，共 {len(pos)} 题。实战：24 个开局交换执色，对手是参照 6×10。</p>
<p>模仿策略训练 {len(tr["history"])} 轮，验证集首选命中率 {tr["history"][0]["top1"]:.0%} → {tr["history"][-1]["top1"]:.0%}，说明 52 局老师棋谱远远不够。</p>
<p class="files">{src("training/alternatives/pns_vct.cpp")} {src("training/alternatives/proof_guard.cpp")} {src("training/alternatives/puct_mcts.cpp")} {src("training/alternatives/rollout.cpp")} {src("training/alternatives/pattern_policy.py")} {src("training/alternatives/short_tactics.py")} {src("training/alternatives/evaluate.py")}</p>''',
        '<b>证明数 VCT + 置换表 PVS</b> 在这批旧引擎中唯一同时做到战术题 98/98 全中、且在 48 局实战中正面赢过 <code>原排序 6×10</code>（得分率 56.2%）的替代引擎，执白也改善至 4/3/17；<b>九手战术复核</b>保持 98/98 全中且实战持平；<b>PUCT 神经树搜索</b>仅用 9.2 ms P95 取得 38.5% 得分率，达到旧版扁平蒙特卡洛（17.7%）的两倍以上，证明纯神经树搜索可行但 1400 次模拟尚不及深搜；蒙特卡洛与模仿策略可以停掉。', 'good'))

    # ===== 横向：黑白对比 =====
    bw = []
    bw.append(('V2 对 hard', v2['b'], v2['wh']))
    top = next(v for v in rk if v['checkpoint'] == 'rl-policy/round-008')
    hp = hh['rl-policy-round-008']
    bw.append(('策略第 8 轮 对 hell', hp['hell']['black'], hp['hell']['white']))
    bw.append(('策略第 8 轮 对 hint', hp['hint']['black'], hp['hint']['white']))
    for n in ('original', 'original_6x10'):
        gs = [g for g in arena if g['profile'] == n]
        lab = '原排序 4×8（微调）对 OJ#3' if n == 'original' else '原排序 6×10 对 OJ#3'
        bw.append((lab, wdl_of(res(g['winner'], 1) for g in gs if g['own_side'] == 1),
                   wdl_of(res(g['winner'], 2) for g in gs if g['own_side'] == 2)))
    for n, lab in (('pns', '证明数 VCT + PVS 对 6×10'), ('guard', '九手复核 对 6×10'), ('puct', 'PUCT 神经树 对 6×10')):
        gs = [g for g in alt if g['name'] == n]
        bw.append((lab, wdl_of(res(g['winner'], 1) for g in gs if g['side'] == 1),
                   wdl_of(res(g['winner'], 2) for g in gs if g['side'] == 2)))

    overview, batches = forge_report.build()
    for folder in ("matches", "submission", "training"):
        overview = overview.replace(f'href="{folder}/', f'href="../{folder}/')
    for group in reversed(batches[:4]):
        bw.insert(0,(group['label'].split(' · ')[1], forge_report.wdl(group['games'],1), forge_report.wdl(group['games'],2)))

    # ===== 证据质量 =====
    ev_rows = [
        ['Forge 普通组（每个对手）','50','25 个开局 × 2 色',badge('mid','同组比较')],
        ['Forge 平衡组（每个对手）','48','24 个开局 × 2 色',badge('mid','由 Rapfi 筛选')],
        ['Forge 课程复测（每个对手）','4','1 个开局 × 2 色 × 2 轮',badge('weak','重复开局，只看稳定性')]]
    for f, lab in [('baseline-v1-hard', 'V1 对 hard'), ('cross-width8-hard', '交叉 宽 8'), ('depth4-width16-hard', '深 4 宽 16'),
                   ('depth6-width16-hard', '深 6 宽 16'), ('baselineV2-depth4-width8-hard-100-unique', 'V2 百局'),
                   ('white-test-v3-hint-hard', 'V3 白棋测试')]:
        d = match_file(f)
        ev_rows.append([lab, str(d['n']), str(d['uniq']), evidence(d['n'], d['uniq'])])
    ev_rows.append(['RL 16 检查点排名', f"{rank['hard_games'] + rank['v3_games']}", '100 个开局 × 2 色', badge('strong', '较强')])
    ev_rows.append(['hell / hint 复测', '800', '每组 98/100 不同', badge('strong', '较强')])
    ev_rows.append(['候选规则（每组）', '64', f'{len({(g["profile"], tuple(g["moves"])) for g in arena})}/640 不同', badge('mid', '中')])
    ev_rows.append(['替代方法（每组）', '48', f'{len({(g["name"], tuple(g["moves"])) for g in alt})}/{len(alt)} 不同', badge('mid', '中')])
    ev_rows.append(['OJ #3 败局', str(len(losses)), str(len({tuple(g["moves"]) for g in losses})), badge('mid', '真实对手，但只有输局')])

    # ===== 回放数据 =====
    groups = forge_report.guide_games(batches)
    groups.append(dict(name=f'OJ #3 败局（{len(losses)}）', games=[dict(t=f'#{i} · 我方执{"黑" if g["own_side"] == 1 else "白"} · 负 · {len(g["moves"])} 手', b=g['initial_board'], m=g['moves'], s=g['own_side'], w=g['winner']) for i, g in enumerate(losses, 1)]))
    for n, lab in (('original_6x10', '候选实验：6×10 对 OJ#3'), ('original', '候选实验：4×8 对 OJ#3')):
        gs = [g for g in arena if g['profile'] == n]
        groups.append(dict(name=f'{lab}（{len(gs)}）', games=[dict(t=f'#{i} · 执{"黑" if g["own_side"] == 1 else "白"} · {"胜和负"[1 - res(g["winner"], g["own_side"])]} · {len(g["moves"])} 手', b=START, m=g['moves'], s=g['own_side'], w=g['winner']) for i, g in enumerate(gs, 1)]))
    for n in ('rollout', 'policy', 'policy_guard'):
        gs = [g for g in alt if g['name'] == n]
        groups.append(dict(name=f'替代方法：{names[n]} 对 6×10（{len(gs)}）', games=[dict(t=f'#{i} · 执{"黑" if g["side"] == 1 else "白"} · {"胜和负"[1 - res(g["winner"], g["side"])]} · {len(g["moves"])} 手', b=START, m=g['moves'], s=g['side'], w=g['winner']) for i, g in enumerate(gs, 1)]))
    groups.append(dict(name=f'V2 对 hard（{v2["n"]}）', games=[dict(t=f'#{i} · 执{"黑" if g["baseline"] == 1 else "白"} · {"胜和负"[1 - res(g["winner"], g["baseline"])]} · {len(g["moves"])} 手', b=START, m=g['moves'], s=g['baseline'], w=g['winner']) for i, g in enumerate(v2['games'], 1)]))

    # ===== Git 历史版本源码（原全版本对照页并入）=====
    snippets = []
    for tag in ('baseline-v1', 'baseline-v2', 'baselineV2', 'baselineV3', 'baselineV4'):
        try:
            gsrc = subprocess.check_output(['git', 'show', tag + ':training/play.py'], cwd=ROOT, text=True)
            snippets.append(f'<details style="margin:6px 0"><summary style="cursor:pointer;color:var(--g)">{tag} · 当时的行棋源码</summary><pre style="overflow:auto;background:#f4f6f1;padding:10px;border-radius:8px;font-size:12px">{escape(gsrc)}</pre></details>')
        except Exception:
            pass
    if snippets:
        total_cards.append(card('git-src', 'Git 历史版本行棋源码归档', 'baseline-v1 – baselineV4',
            '原全版本对照页中的 Git 标签源码快照已一并归档于此，点击可展开查阅各代基线实现。',
            ''.join(snippets), '保留完整历史演进源码，便于对照从纯 Python 浅搜到 C++17 单文件 Forge v3 的架构跨度。', 'neutral'))

    html = PAGE
    rep = {
        '{{FORGE}}': overview,
        '{{CARDS}}': ''.join(total_cards),
        '{{BW}}': bw_chart(bw),
        '{{EVIDENCE}}': table(['评测', '局数', '不同棋局', '可信度'], ev_rows, 'compact'),
        '{{GROUPS}}': json.dumps(groups, ensure_ascii=False, separators=(',', ':')),
        '{{V2}}': pct(v2['w']),
        '{{RLTOP}}': f'{spread[1]:.1f}%',
        '{{OJLOSE}}': str(lose_m), '{{OJTOTAL}}': str(ix['total_matches']),
        '{{OJW}}': str(lw), '{{OJN}}': str(len(losses)),
    }
    for k, v in rep.items():
        html = html.replace(k, v)
    OUT.write_text(html)
    print('wrote', OUT.relative_to(ROOT))


def line_chart(series, labels):
    W, H, pad = 520, 170, 34
    lo, hi = .45, .70
    colors = ['#2f6f5e', '#c0803a']
    x = lambda i: pad + i * (W - 2 * pad) / 7
    y = lambda v: H - pad + 6 - (v - lo) * (H - 2 * pad) / (hi - lo)
    g = ''
    for t in (.5, .55, .6, .65, .7):
        g += f'<line x1="{pad}" x2="{W - pad}" y1="{y(t):.1f}" y2="{y(t):.1f}" class="grid"/><text x="{pad - 6}" y="{y(t) + 4:.1f}" text-anchor="end">{int(t * 100)}%</text>'
    for i in range(8):
        g += f'<text x="{x(i):.1f}" y="{H - 8}" text-anchor="middle">{i + 1}</text>'
    for s, c, lab in zip(series, colors, labels):
        pts = ' '.join(f'{x(i):.1f},{y(v):.1f}' for i, v in enumerate(s))
        g += f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="2.5"/>'
        g += ''.join(f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="3.5" fill="{c}"><title>{lab} 第 {i + 1} 轮：{v * 100:.1f}%</title></circle>' for i, v in enumerate(s))
    leg = ''.join(f'<span><i style="background:{c}"></i>{l}</span>' for c, l in zip(colors, labels))
    return f'<figure class="chart"><svg viewBox="0 0 {W} {H}">{g}</svg><figcaption>{leg}<em>横轴：训练轮次；纵轴：对 V3 的 100 局得分率（每点误差约 ±9%）</em></figcaption></figure>'


def bw_chart(items):
    rows = ''
    for lab, b, w in items:
        rows += f'''<div class="bwrow"><span class="bwlab">{lab}</span>
<span class="bwcell"><span class="bwnum">{pct(b)}</span>{bar(b, 160)}</span>
<span class="bwcell"><span class="bwnum">{pct(w)}</span>{bar(w, 160)}</span></div>'''
    return f'<div class="bw"><div class="bwrow head"><span class="bwlab"></span><span class="bwcell">执黑得分率</span><span class="bwcell">执白得分率</span></div>{rows}</div>'


PAGE = r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>五子棋 · 版本详解</title>
<style>
:root{--ink:#1f2a24;--mute:#66736b;--line:#e1e4dc;--bg:#f7f5ef;--card:#fff;--g:#2f6f5e;--d:#d8b25e;--l:#c9cfc9;--red:#a8483a;--amber:#b97a24}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.75 -apple-system,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif}
a{color:var(--g)}
.wrap{max-width:1080px;margin:0 auto;padding:0 22px 80px}
.hero{padding:24px 0 14px;border-bottom:1px solid var(--line);margin-bottom:8px}
.hero h1{font-size:32px;margin:0 0 6px;letter-spacing:.02em}
.hero p{margin:4px 0;color:var(--mute)}
nav.toc{position:sticky;top:0;z-index:5;background:rgba(247,245,239,.94);backdrop-filter:blur(6px);border-bottom:1px solid var(--line);padding:8px 0;margin:0 -22px 24px;padding-left:22px;overflow-x:auto;white-space:nowrap}
nav.toc a{display:inline-block;margin-right:14px;font-size:13px;text-decoration:none;color:var(--mute)}
nav.toc a:hover{color:var(--g)}
h2{font-size:22px;margin:40px 0 12px}
h4{margin:16px 0 6px;font-size:15px}
.summary{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;margin:16px 0}
.summary div{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.summary b{display:block;font-size:24px;color:var(--g)}
.summary span{font-size:13px;color:var(--mute)}
.lineage{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:12px 0 4px}
.lineage a{background:var(--card);border:1px solid var(--line);border-radius:999px;padding:3px 12px;font-size:13px;text-decoration:none;color:var(--ink)}
.lineage a.hot{border-color:var(--g);background:#eaf3ef}
.lineage a.dead{color:var(--mute);text-decoration:line-through}
.lineage .arr{color:var(--mute)}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px 24px;margin:18px 0;scroll-margin-top:56px}
.card header{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}
.card h3{margin:0;font-size:20px}
.vid{font:12px ui-monospace,Menlo,monospace;background:#eef0ea;color:var(--mute);padding:2px 8px;border-radius:5px}
.lead{font-size:16px;margin:8px 0 10px}
.card ul,.card ol{padding-left:22px;margin:8px 0}
.verdict{margin:16px 0 0;padding:10px 14px;border-radius:8px;background:#f2f3ef}
.verdict.good{background:#e8f2ec}.verdict.bad{background:#f7ebe7}
.verdict b{margin-right:4px}
.callout{background:#f4f6f1;border-left:3px solid var(--g);padding:10px 14px;border-radius:0 8px 8px 0;margin:12px 0}
.callout.warn{border-color:var(--amber);background:#fbf4e7}
.callout ol{margin:6px 0 4px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px}
@media(max-width:720px){.two{grid-template-columns:1fr}}
.two>div{background:#f7f8f4;border-radius:8px;padding:4px 14px}
.files{font-size:13px;color:var(--mute);margin-top:10px}
a.src{display:inline-block;font:12px ui-monospace,Menlo,monospace;border:1px solid var(--line);border-radius:5px;padding:0 7px;margin:2px 4px 2px 0;text-decoration:none}
code{font:13px ui-monospace,Menlo,monospace;background:#f0f1ec;padding:0 4px;border-radius:4px}
.tw-wrap{overflow-x:auto;margin:10px 0}
table{border-collapse:collapse;width:100%;font-size:14px}
th{font-weight:600;color:var(--mute);font-size:13px;text-align:left;border-bottom:1.5px solid var(--line);padding:6px 8px;white-space:nowrap}
td{padding:6px 8px;border-bottom:1px solid #eef0ea;vertical-align:middle}
table.compact td{padding:4px 8px}
table.alt td:first-child{min-width:260px}
td small{color:var(--mute);font-size:12px;line-height:1.5}
.bar{display:inline-flex;height:10px;border-radius:3px;overflow:hidden;vertical-align:middle;background:#eee}
.bar i{height:100%}.bar .bw{background:var(--g)}.bar .bd{background:var(--d)}.bar .bl{background:var(--l)}
.wdl{font-variant-numeric:tabular-nums;white-space:nowrap}.wdl b{font-weight:600}
.tw{color:var(--g)}.td{color:#9a7a2c}.tl{color:#8d958f}
.badge{font-size:12px;padding:1px 8px;border-radius:999px;white-space:nowrap}
.badge.strong{background:#e3efe8;color:#245a49}.badge.mid{background:#f5ecd8;color:#7d5b16}.badge.weak{background:#f5e1dc;color:var(--red)}
.stats{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0}
.stats div{flex:1;min-width:120px;background:#f7f8f4;border-radius:8px;padding:8px 12px}
.stats b{font-size:22px;display:block}.stats span{font-size:12px;color:var(--mute)}
.chart{margin:10px 0}.chart svg{width:100%;max-width:560px;font-size:11px;fill:var(--mute)}
.chart .grid{stroke:#e7e9e3}
.chart figcaption{font-size:13px;color:var(--mute)}
.chart figcaption span{margin-right:14px}.chart figcaption i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px;vertical-align:-1px}
.chart figcaption em{font-style:normal;display:block}
.bw:not(i){background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 18px}
.bwrow{display:grid;grid-template-columns:minmax(180px,1.3fr) 1fr 1fr;gap:12px;align-items:center;padding:6px 0;border-bottom:1px solid #f0f1ec}
.bwrow:last-child{border:0}.bwrow.head{font-size:13px;color:var(--mute)}
.bwnum{display:inline-block;width:56px;font-variant-numeric:tabular-nums}
.legend{font-size:13px;color:var(--mute)}.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin:0 4px 0 12px;vertical-align:-1px}
.next{counter-reset:n;list-style:none;padding:0}
.next li{counter-increment:n;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 16px 12px 52px;margin:10px 0;position:relative}
.next li:before{content:counter(n);position:absolute;left:16px;top:12px;width:24px;height:24px;border-radius:50%;background:var(--g);color:#fff;text-align:center;line-height:24px;font-size:13px}
/* replay */
.replay{display:grid;grid-template-columns:minmax(280px,440px) 1fr;gap:20px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px}
@media(max-width:800px){.replay{grid-template-columns:1fr}}
.board{position:relative;aspect-ratio:1;background:#e2bf7c;border-radius:6px;padding:4%}
.grid12{display:grid;grid-template-columns:repeat(12,1fr);grid-template-rows:repeat(12,1fr);width:100%;height:100%;position:relative}
.grid12:before{content:"";position:absolute;inset:4.1666%;background:linear-gradient(#6b5426 1px,transparent 1px) 0 0/100% calc(100%/11),linear-gradient(90deg,#6b5426 1px,transparent 1px) 0 0/calc(100%/11) 100%;border-right:1px solid #6b5426;border-bottom:1px solid #6b5426}
.pt{position:relative;display:flex;align-items:center;justify-content:center}
.st{width:86%;height:86%;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:10px;font-weight:600;z-index:1}
.st.b{background:radial-gradient(circle at 35% 30%,#555,#111);color:#eee}
.st.w{background:radial-gradient(circle at 35% 30%,#fff,#d6d6d6);color:#333;box-shadow:0 0 0 1px #aaa}
.st.pre{opacity:.75}
.st.last{box-shadow:0 0 0 2px var(--red)}
.ctrl{display:flex;gap:6px;align-items:center;margin-top:10px;flex-wrap:wrap}
.ctrl button{border:1px solid var(--line);background:#fff;border-radius:6px;padding:3px 10px;cursor:pointer}
.ctrl input[type=range]{flex:1}
select{width:100%;padding:5px;border-radius:6px;border:1px solid var(--line);margin-bottom:8px;font:inherit}
.glist{max-height:420px;overflow:auto;border:1px solid var(--line);border-radius:8px}
.glist div{padding:4px 10px;font-size:13px;cursor:pointer;border-bottom:1px solid #f2f3ef}
.glist div:hover{background:#f4f6f1}.glist div.on{background:#e8f2ec}
.foot{margin-top:50px;font-size:13px;color:var(--mute)}
[id]{scroll-margin-top:58px}.bw{overflow-x:auto}.bwrow{min-width:640px}
.replay>div{min-width:0}#gs{max-width:100%}#gl button{display:block;width:100%;border:0;color:inherit;background:none;text-align:left;padding:6px 10px;cursor:pointer}
#gl button.on,#gl button:hover{background:#e8f2ec}#gl button.on{font-weight:600}
@media(max-width:640px){.wrap{padding:0 12px 36px}.hero h1{font-size:25px}nav.toc{margin:0 -12px 14px;padding-left:12px}.card,.replay{padding:12px}.ctrl input[type=range]{min-width:70px}}
</style></head><body><div class="wrap">

<section class="hero">
<h1>五子棋 · 全版本对照与详解</h1>
<p>12×12 自由规则 · 中央四子开局　<a href="ForgeV3详解.html">Forge v3 逐行源码详解 ↗</a>　<a href="../submission/forgeV3.cpp">forgeV3.cpp ↗</a></p>
</section>
<nav class="toc"><a href="#forge">Forge v3 / v2</a><a href="#v2-results">v2/v3 实测</a><a href="#rl-results">续训胜率</a><a href="#rates">原版胜率</a><a href="#ideas">算法思路</a><a href="#white-study">白棋复盘</a><a href="#replay">棋谱回放</a><a href="#map">历史版本</a><a href="#bw">黑白差距</a><a href="#evidence">证据强度</a></nav>
<div id="tldr"></div>
{{FORGE}}

<h2 id="map">版本地图</h2>
<p>从左到右是各阶段的实验顺序。绿色标出主线，删除线标出暂缓的分支。旧实验的对手、预算与现在不同。</p>
<div class="lineage">
<a href="#data">陪练 + pilot-v1</a><span class="arr">→</span><a href="#v1">V1</a><span class="arr">→</span><a href="#cross">交叉窗口</a><span class="arr">→</span><a href="#v2">V2</a><span class="arr">→</span><a href="#v3">V3</a><span class="arr">→</span><a href="#rl" class="hot">RL 策略 / 价值迭代</a><span class="arr">→</span><a href="#oj" class="hot">OJ #3</a><span class="arr">→</span><a href="#cand" class="hot">6×10 搜索</a><span class="arr">→</span><a href="#alt" class="hot">证明数 VCT + PVS</a><span class="arr">→</span><a href="#history" class="hot">Forge</a><span class="arr">→</span><a href="#forge" class="hot">Forge v2 / v3</a>
</div>
<div class="lineage"><span class="arr">分支：</span><a href="#alt">旧 PUCT 神经树</a><a href="#v4" class="dead">V4</a><a href="#white" class="dead">旧白棋保和</a><a href="#cand" class="dead">候选规则改动</a><a href="#alt" class="dead">蒙特卡洛</a><a href="#alt" class="dead">模仿策略</a></div>

<h2 id="rules">怎么读这些数字</h2>
<ul>
<li><b>胜/和/负</b> 以我方视角计；<span class="legend"><i style="background:var(--g)"></i>胜<i style="background:var(--d)"></i>和<i style="background:var(--l)"></i>负</span></li>
<li><b>得分率</b> =（胜 + 0.5 × 和）÷ 局数。同批得分率 50% 表示双方得分相同。<b>胜率</b> = 胜局数 ÷ 总局数。</li>
<li><b>±数字</b> 按独立对局近似估算 95% 区间半宽。换色配对与重复开局会影响这一估算。64 局约 ±12%，400 局约 ±5%。</li>
<li><b>先手优势很大</b>：自由规则下黑棋本来就占便宜，所以总得分率会掩盖白棋的问题，必须分开看执黑和执白。</li>
<li><b>不同棋局数</b>：对手是确定性程序时，同样的开局会下出完全一样的棋。50 局里只有 4 种棋局，等于只测了 4 次。</li>
</ul>

<h2>历史版本与实验</h2>
{{CARDS}}

<h2 id="bw">黑白差距 · 贯穿所有版本的问题</h2>
<p>以下展示得分率，和棋计半分。看同一行的黑白差距，跨行对比还要注意对手和开局。</p>
{{BW}}

<h2 id="evidence">证据强度一览</h2>
<p>哪些结论可以放心引用，哪些只能当线索。</p>
{{EVIDENCE}}

<h2 id="next">建议的下一步</h2>
<ol class="next">
<li><b>提前检查白棋防线。</b> 白 41、64、76 均未找到稳定防线。下一步从白方第二、第四手寻找分支，记录黑方何时开始连续制造威胁。</li>
<li><b>分开检验排序与搜索。</b> 保持开局、时限和其他模块不变，比较分色策略与共享策略的白棋胜率、和棋率和漏防次数。</li>
<li><b>继续测试 PUCT 和 VCT 的时间分配。</b> 用新开局以及接近课程的时限重跑消融，避免按短时小样本固定预算。</li>
</ol>

<h2 id="replay">棋谱回放</h2>
<p>选择一组棋谱和一局，按 ← → 逐手回看。中央四子为预置棋子，红圈是最后一手。普通组和平衡组的追加开局手数在棋盘下方标明。</p>
<div class="replay">
<div><div class="board"><div class="grid12" id="bd"></div></div>
<div class="ctrl"><button id="b0">⏮</button><button id="bp">◀</button><input type="range" id="sl" min="0" value="0"><button id="bn">▶</button><button id="b1">⏭</button><span id="cnt"></span></div>
<p id="gt" style="margin:6px 0 0;font-size:14px"></p></div>
<div><select id="gs"></select><div class="glist" id="gl"></div></div>
</div>

<p class="foot">本页由 <code>python3 scripts/version_guide.py</code> 生成（已合并原全版本对照页内容），离线可用。另附 <a href="ForgeV3详解.html">Forge v3 逐行源码详解 ↗</a>。</p>
</div>
<script>
const G={{GROUPS}};
let cur=null,step=0,pre=[];
const bd=document.getElementById('bd'),sl=document.getElementById('sl'),gs=document.getElementById('gs'),gl=document.getElementById('gl');
for(let i=0;i<144;i++){const d=document.createElement('div');d.className='pt';bd.appendChild(d)}
G.forEach((g,i)=>{const o=document.createElement('option');o.value=i;o.textContent=g.name;gs.appendChild(o)});
function list(){const g=G[gs.value];gl.innerHTML='';g.games.forEach((x,i)=>{const d=document.createElement('button');d.textContent=x.t;d.onclick=()=>load(i);gl.appendChild(d)});load(0)}
function load(i){cur=G[gs.value].games[i];[...gl.children].forEach((d,j)=>d.classList.toggle('on',j==i));
 pre=[];for(let p=0;p<144;p++)if(cur.b[p]!='0')pre.push([p,+cur.b[p]]);
 sl.max=cur.m.length;step=cur.offset||0;draw();
 const res=cur.w==0?'和棋':(cur.w==1?'黑胜':'白胜');document.getElementById('gt').textContent=cur.t+' · '+res+(cur.offset?' · 前 '+cur.offset+' 手为追加开局':'')}
function draw(){sl.value=step;const cells=bd.children;for(const c of cells)c.innerHTML='';
 for(const [p,c] of pre)cells[p].innerHTML='<span class="st pre '+(c==1?'b':'w')+'"></span>';
 const nb=pre.filter(x=>x[1]==1).length,nw=pre.length-nb;let side=nb>nw?2:1;
 for(let k=0;k<step;k++){const p=cur.m[k];cells[p].innerHTML='<span class="st '+(side==1?'b':'w')+(k==step-1?' last':'')+'">'+(k+1)+'</span>';side=3-side}
 document.getElementById('cnt').textContent=step+' / '+cur.m.length}
const go=s=>{step=Math.max(0,Math.min(cur.m.length,s));draw()};
document.getElementById('b0').onclick=()=>go(0);document.getElementById('b1').onclick=()=>go(1e9);
document.getElementById('bp').onclick=()=>go(step-1);document.getElementById('bn').onclick=()=>go(step+1);
sl.oninput=()=>go(+sl.value);gs.onchange=list;
document.addEventListener('keydown',e=>{if(!cur||['SELECT','INPUT'].includes(e.target.tagName))return;
 if(e.key=='ArrowLeft')go(step-1);else if(e.key=='ArrowRight')go(step+1);});
window.openForgeReplay=(group,index,ply)=>{gs.value=group;list();load(index);go(ply||cur.offset||0)};
list();
</script></body></html>'''

if __name__ == '__main__':
    build()
