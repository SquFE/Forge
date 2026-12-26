"""Shared offline summary for the two version reports. Results are always relative to the left player."""
from collections import Counter
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATCHES = ROOT / "matches/forge"
START = ''.join('1' if p in (66, 77) else '2' if p in (65, 78) else '0' for p in range(144))
NAMES = {'forge': 'Forge', 'pns': '旧 PNS/VCT', 'pnsVct': '旧 PNS/VCT', 'puct': '旧 PUCT',
         'policy': '策略第 8 轮', 'policyRound8': '策略第 8 轮', 'rapfi': 'Rapfi',
         'no_puct': '关闭 PUCT', 'no_vct': '关闭 VCT'}


def read(name):
    return [json.loads(line) for line in (MATCHES / (name+'.jsonl')).read_text().splitlines() if line]


def wdl(games, side=0):
    tally = Counter(0 if g['winner']==0 else 1 if g['winner']==g['side'] else -1
                    for g in games if not side or g['side']==side)
    return tuple(tally[i] for i in (1, 0, -1))


def rate(games, side=0):
    w, d, l = wdl(games, side)
    return f'{w/(w+d+l):.1%}'


def distribution(games):
    w,d,l = wdl(games)
    return f'{w} 胜 {d} 和 {l} 负'


def outcome_row(title, games, idx):
    w,d,l = wdl(games)
    n = len(games)
    def cell(side):
        a,b,c = wdl(games,side)
        return (f'<td><strong>{rate(games,side)}</strong>'
                f'<small>{a} / {b} / {c}</small></td>')
    return f'''<tr><th scope="row">{title}<small>{n} 局</small></th>
<td><strong>{rate(games)}</strong><span class="fg-track"><i style="width:{rate(games)}"></i></span></td>
{cell(1)}{cell(2)}<td>{w} / {d} / {l}</td><td>{(w+.5*d)/n:.1%}</td>
<td><button data-game="{idx}" aria-label="回放 {title}">回放 ↗</button></td></tr>'''


def mini_board(moves):
    # Reconstruct the actual course position, including the four preset stones.
    preset = {p:int(c) for p,c in enumerate(START) if c!='0'}
    cells = []
    for p in range(144):
        if p in moves:
            k = moves.index(p)
            cls = 'black' if k%2==0 else 'white'
            cells.append(f'<b class="{cls}{" latest" if k+1==len(moves) else ""}">{k+1}</b>')
        elif p in preset:
            cells.append('<b class="black"></b>' if preset[p]==1 else '<b class="white"></b>')
        else:
            cells.append('<i></i>')
    return '<div class="fg-board" role="img" aria-label="中央四子开局，执白对 Rapfi 第六手局面">'+''.join(cells)+'</div>'


def build():
    ordinary = read('paired')
    balanced = read('balanced')
    course = read('course')+read('recheck')
    ablation = read('ablation')
    alt = read('short-budget/paired') + read('short-budget/balanced')
    old = read('pns-rapfi')
    old_bal = read('pns-balanced')
    groups, panels = [], []

    def vs(gs, rival):
        return [g for g in gs if g['opponent']==rival]

    def panel(label, note, rows, conclusion):
        i = len(panels)
        body = []
        for title, games in rows:
            assert games and Counter(tuple(g['opening']) for g in games if g['side']==1)==Counter(
                tuple(g['opening']) for g in games if g['side']==2)
            body.append(outcome_row(title, games, len(groups)))
            groups.append(dict(label=label+' · '+title, games=games))
        panels.append(f'''<section id="fg-set-{i}" class="fg-set" {"" if i==0 else "hidden"}>
<p>{note}</p><div class="fg-scroll"><table><thead><tr><th>对局 · 左方视角</th><th>胜率</th>
<th>● 执黑胜率</th><th>○ 执白胜率</th><th>胜 / 和 / 负</th><th>得分率</th><th>棋谱</th></tr></thead>
<tbody>{"".join(body)}</tbody></table></div><p class="fg-result">{conclusion}</p></section>''')

    rap = vs(ordinary,'rapfi')
    pns = vs(ordinary,'pns')
    panel('普通开局', '课程开局加 24 个中央四手开局，每个开局交换执色。自研引擎每手预算 40 ms，Rapfi 每手目标 6 万节点。',
          [('Forge 对 '+NAMES[n], vs(ordinary,n)) for n in ('pns','puct','policy','rapfi')] +
          [('旧 PNS/VCT 对 Rapfi',old)],
          f'同样对阵 Rapfi，Forge 执黑比旧 PNS/VCT 多赢 {wdl(rap,1)[0]-wdl(old,1)[0]} 局，执白都没赢。总胜率的提升来自黑棋。')
    panel('平衡开局', 'Rapfi 以 2.4 万节点筛出估分绝对值不超过 90 的 24 个开局，双方换色。自研引擎每手预算 100 ms，Rapfi 每手目标 10 万节点。',
          [('Forge 对旧 PNS/VCT',vs(balanced,'pns')),('Forge 对 Rapfi',vs(balanced,'rapfi')),('旧 PNS/VCT 对 Rapfi',old_bal)],
          f'Forge 执白对旧 PNS/VCT 拿到 {distribution([g for g in vs(balanced,"pns") if g["side"]==2])}，对 Rapfi 只赢 {wdl(vs(balanced,"rapfi"),2)[0]} 局。平衡组改变了开局和预算，不能把差值全归给训练。')
    course_idx = len(groups)
    panel('课程复测', '中央四子固定开局，使用原始程序和课程协议，换色重复两轮。Forge 每手最多 1.45 秒，Rapfi 每手目标 150 万节点。下表是本地复测，未提交 OJ。',
          [('Forge 对 '+NAMES[n],vs(course,n)) for n in ('rapfi','pnsVct','policyRound8')],
          '同一个开局打了两遍，主要检验程序能否稳定发挥。即便四局全胜，也不能据此预测排行榜成绩。')
    panel('模块消融', '同样的 24 个平衡开局，每手预算 40 ms。完整 Forge 分别迎战仅关闭 PUCT 或仅关闭 VCT 的自己。',
          [('完整版本 对 '+NAMES[n],vs(ablation,n)) for n in ('no_puct','no_vct')],
          '完整版本对关闭 PUCT 的版本仅多赢一局，对关闭 VCT 的版本少赢三局。现有样本不足以确认两个模块单独带来稳定提升。')
    panel('预算实验', '同一组内使用相同开局和对手。实验版缩短 VCT 搜索时间，复用已证杀结果，并调整 PUCT 对强制挡五的估值。两版各自与 Rapfi 对弈。',
          [('普通组 · Forge',rap),('普通组 · 实验版', [g for g in vs(alt,'rapfi') if g['ms']==40]),
           ('平衡组 · Forge',vs(balanced,'rapfi')),('平衡组 · 实验版',[g for g in vs(alt,'rapfi') if g['ms']==100])],
          '实验版在平衡组多守和四局，普通组少赢两局。两组结果方向不同，暂时保留原预算。')
    prior = [json.loads(line) for line in (ROOT/'training/runs/alternatives/games.jsonl').read_text().splitlines()]
    routes = []
    for name,title,idea,choice in [
        ('pns','证明数 VCT + PVS','优先展开最容易证明杀棋或推翻杀棋的分支，再从对方杀法中找防点。','保留作算杀对照，重点查漏掉的反击。'),
        ('guard','九手战术复核','先用常规搜索选点，再单独检查九手内的强制威胁，必要时换防点。','适合复查漏防，实战表现与参照持平。'),
        ('puct','独立 PUCT','让搜索树分配模拟次数，用访问最多的落点直接决策。','单独选点较弱，优先试作主搜索的排序助手。')]:
        games = [g for g in prior if g['name']==name]
        idx = len(groups)
        groups.append(dict(label=title+' 对原排序 6×10',games=games))
        routes.append(f'''<article><div class="fg-head"><h3>{title}</h3><button data-game="{idx}">回放 ↗</button></div>
<p>{idea}</p><p><b>胜率 {rate(games)}</b>　{distribution(games)}　<span>执黑 {rate(games,1)}　执白 {rate(games,2)}</span></p>
<small>{choice}</small></article>''')
    tabs = ''.join(f'<button aria-pressed="{str(i==0).lower()}" aria-controls="fg-set-{i}">{label}</button>'
                   for i,label in enumerate(('普通开局','平衡开局','课程复测','模块消融','预算实验')))
    white = json.loads((ROOT/'training/forge/metrics.json').read_text())['white']
    cases = vs(course,'rapfi')
    loss_index = next(i for i,g in enumerate(cases) if g['side']==2 and g['winner']==1)
    moves = cases[loss_index]['moves']
    losses = [json.loads(s) for s in (ROOT/'matches/oj-submission-003/losses.jsonl').read_text().splitlines()]
    freq = sum(g['own_side']==2 and g['moves'][:2]==[52,91] for g in losses)
    values = dict(ROUTES="".join(routes), TABS=tabs, PANELS=''.join(panels), BLACK=rate(rap,1), WHITE=rate(rap,2),
                  PNS=rate(pns), RIVAL=rate(rap), TRAIN=f'{white["train"]:,}', VALID=f'{white["valid"]:,}',
                  TOP1=f'{white["top1"]:.1%}', TOP8=f'{white["top8"]:.1%}', BOARD=mini_board(moves[:6]),
                  FREQ=str(freq), LOSSES=str(len(losses)), GROUP=str(course_idx), GAME=str(loss_index),
                  PUCT=distribution(vs(ablation,'no_puct')), VCT=distribution(vs(ablation,'no_vct')))
    html = Path(__file__).with_name('forge.template.html').read_text()
    for key,val in values.items():
        html = html.replace('{{'+key+'}}',val)
    assert '{{' not in html
    from next_report import dashboard
    from v2_report import dashboard_v2
    html = html.replace('<section id="forge">','<section id="forge">'+dashboard_v2(groups)+dashboard(groups))
    return html, groups


def guide_games(groups):
    result = []
    for group in groups:
        games = []
        for i,g in enumerate(group['games'],1):
            s,w,m = g['side'],g['winner'],g['moves']
            verdict = '和' if not w else '胜' if s==w else '负'
            label = f'#{i} · 左方执{"黑" if s==1 else "白"} · {verdict} · {len(m)} 手'
            games.append(dict(t=label,b=START,m=m,s=s,w=w,offset=len(g['opening'])))
        result.append(dict(name=f'{group["label"]}（{len(games)}）', games=games))
    return result


def atlas_games(groups):
    return [dict(number=100+i,label=group['label'],games=[
        dict(round=j,own_side=g['side'],winner=g['winner'],moves=g['moves'],initial_board=START,
             opponent=NAMES[g['opponent']] if 'opponent' in g else '原排序 6×10',offset=len(g['opening'])) for j,g in enumerate(group['games'],1)])
        for i,group in enumerate(groups)]
