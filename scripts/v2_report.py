"""Generate the Forge v2 (and future v3) breakthrough section for both offline HTML reports."""
import json
from pathlib import Path
from forge_report import outcome_row, wdl, rate

ROOT = Path(__file__).resolve().parents[1]
MATCH_V2 = ROOT / 'matches/forge-v2'
MATCH_NEXT = ROOT / 'matches/forge-next'
DATA_V2 = ROOT / 'training/runs/forge-v2'

V2_ORDER = [
    ('v3_final', 'Forge v3 · 终极版（推荐）', '116 维四象限+急所特征 + 7.8 万纯 30k 强教师样本 + 2-way TT 去 PUCT + 零损提速；三强内战双杀夺冠、课程协议首次执白胜原版'),
    ('v3_32', 'Forge v3 · 32宽版', '116 维特征 + 7.4 万纯 24k 强教师样本 + 2-way TT 去 PUCT；96 盘对 Rapfi 36.5%、平衡 28.1% 创最高纪录'),
    ('s_budget', 'Forge v2 + 搜索升级', 'r1_fast 权重 + 2-way TT + 移除短时 PUCT + VCT 10/5/10；96 盘对原版 59.4%、平衡 63.5%'),
    ('v3_fast', 'Forge v3 · 零损提速版', 'v3_32 + 死格跳过 + 零分支策略 + 稀疏评估；普通开局对 Rapfi 执黑 21 胜 3 和 0 负（46.9%）'),
    ('r1_fast', 'Forge v2 · r1_fast', '108→32→16→2 双头价值 + 44+8 活跃点策略残差，5.0 万纯教师样本，零减速'),
    ('r2', 'Forge v2 · r2', 'r1_fast + 375 盘 DAgger 实战纠错（5.5 万样本回放池）'),
    ('r3', 'Forge v2 · r3', 'r2 + 1,115 盘 DAgger + EMA 平滑（6.9 万样本）'),
    ('r4_best', 'Forge v2 · r4_best', '全量 6.9 万样本均衡配比 + EMA 平滑'),
]

REF_LABELS = {
    'policy': '自弈 Policy 8（上轮最强 RL）',
    'zero': 'Zero 8（上轮残差策略）',
    'forge': '原版 Forge',
}


def read_games(directory, kind, name, opp):
    path = directory / f'{kind}-{name}.jsonl'
    if not path.exists():
        return []
    return [g for g in map(json.loads, path.read_text().splitlines()) if g['opponent'] == opp]


def score_pct(games, side=0):
    w, d, l = wdl(games, side)
    n = w + d + l
    return f'{(w + 0.5 * d) / n:.1%}' if n else '—'


def available_v2():
    res = []
    for key, label, desc in V2_ORDER:
        if (MATCH_V2 / f'balanced-{key}.jsonl').exists() and (MATCH_V2 / f'ordinary-{key}.jsonl').exists():
            res.append((key, label, desc))
    return res


def dashboard_v2(groups):
    items = available_v2()
    if not items:
        return ''

    def register(label, games):
        idx = len(groups)
        groups.append(dict(label=label, games=games))
        return idx

    # Find best against Rapfi (96 games) and best against Forge (balanced)
    best_rapfi_key, best_rapfi_label, best_rapfi_score = None, '', -1.0
    best_bal_rapfi_games = None
    best_bal_forge_label, best_bal_forge_score = '', -1.0
    for key, label, _ in items:
        gr = read_games(MATCH_V2, 'ordinary', key, 'rapfi') + read_games(MATCH_V2, 'balanced', key, 'rapfi')
        w, d, l = wdl(gr)
        sc = (w + 0.5 * d) / (w + d + l) if (w + d + l) else 0
        if sc > best_rapfi_score:
            best_rapfi_key, best_rapfi_label, best_rapfi_score = key, label, sc
            best_bal_rapfi_games = read_games(MATCH_V2, 'balanced', key, 'rapfi')
        gf = read_games(MATCH_V2, 'balanced', key, 'forge')
        wf, df, lf = wdl(gf)
        scf = (wf + 0.5 * df) / (wf + df + lf) if (wf + df + lf) else 0
        if scf > best_bal_forge_score:
            best_bal_forge_label, best_bal_forge_score = label, scf

    forge_rapfi_96 = read_games(MATCH_NEXT, 'ordinary', 'forge', 'rapfi') + read_games(MATCH_NEXT, 'balanced', 'forge', 'rapfi')
    forge_bal_rapfi = read_games(MATCH_NEXT, 'balanced', 'forge', 'rapfi')

    # Tabs: balanced, ordinary, course
    tabs = ''
    panels = ''
    for i, (kind, label) in enumerate([('balanced', '平衡开局'), ('ordinary', '普通开局'), ('course', '课程开局')]):
        tabs += f'<button aria-controls="v2set{i}" aria-pressed="{str(i == 0).lower()}">{label}</button>'
        rows = ''
        for opp, opp_label in [('rapfi', 'Rapfi'), ('forge', '原版 Forge')]:
            for key, vlabel, _ in items:
                gs = read_games(MATCH_V2, kind, key, opp)
                if not gs:
                    continue
                title = f'{vlabel} 对 {opp_label}'
                rows += outcome_row(title, gs, register(f'v2 · {label} · {title}', gs))
            # Add reference baselines from forge-next for direct same-suite comparison
            for rkey in ('policy', 'forge'):
                if rkey == opp:
                    continue
                gs = read_games(MATCH_NEXT, kind, rkey, opp)
                if not gs:
                    continue
                title = f'{REF_LABELS[rkey]} 对 {opp_label}'
                rows += outcome_row(title, gs, register(f'参照 · {label} · {title}', gs))
        note = (
            '固定四子开局，完整课程 81 秒计时协议，Rapfi 目标 150 万节点。' if kind == 'course' else
            '与 forge-next 完全相同的 24 个新开局（已从所有 v2 训练集严格排除），换色各 48 局，每手 40 ms，Rapfi 目标 6 万节点。'
        )
        panels += f'''<section class="fg-set" id="v2set{i}" {'' if i == 0 else 'hidden'}><p>{note}</p>
<div class="fg-scroll"><table><thead><tr><th>左方视角</th><th>胜率</th><th>执黑胜率</th><th>执白胜率</th><th>胜 / 和 / 负</th><th>得分率</th><th>棋谱</th></tr></thead>
<tbody>{rows}</tbody></table></div></section>'''

    # 96-game combined comparison table (v2 + references)
    totals = ''
    all_entries = [(k, lbl, MATCH_V2, True) for k, lbl, _ in items] + [
        ('policy', REF_LABELS['policy'], MATCH_NEXT, False),
        ('zero', REF_LABELS['zero'], MATCH_NEXT, False),
        ('forge', REF_LABELS['forge'], MATCH_NEXT, False),
    ]
    for key, lbl, mdir, is_v2 in all_entries:
        cells = ''
        for opp in ('forge', 'rapfi'):
            if key == opp:
                cells += '<td>—</td><td>—</td>'
                continue
            ord_g = read_games(mdir, 'ordinary', key, opp)
            bal_g = read_games(mdir, 'balanced', key, opp)
            tot_g = ord_g + bal_g
            w, d, l = wdl(tot_g)
            wb, db, lb = wdl(bal_g)
            cells += f'<td><strong>{score_pct(tot_g)}</strong><small>{w} / {d} / {l}</small></td>'
            cells += f'<td><strong>{score_pct(bal_g)}</strong><small>{wb} / {db} / {lb}</small></td>'
        style = ' style="background:#f1f8f4"' if is_v2 else ''
        totals += f'<tr{style}><th>{lbl}</th>{cells}</tr>'

    # Architecture / Training cards
    cards = ''
    for key, lbl, desc in items:
        mpath = DATA_V2 / key / 'metrics.json'
        extra = ''
        if mpath.exists():
            m = json.loads(mpath.read_text())
            vm = m.get('value', {})
            pm = m.get('policy', {})
            mse = vm.get('mse')
            b_top8 = pm.get('black', {}).get('top8')
            w_top8 = pm.get('white', {}).get('top8')
            n_samp = m.get('total_samples', 0)
            parts = []
            if n_samp:
                parts.append(f'样本 {n_samp:,}')
            if mse is not None:
                parts.append(f'价值 MSE {mse:.4f}')
            if b_top8 is not None and w_top8 is not None:
                parts.append(f'策略 Top-8 黑 {b_top8:.1%} / 白 {w_top8:.1%}')
            extra = '<small>' + ' · '.join(parts) + '</small>'
        cpp_rel = f'training/runs/forge-v2/{key}/player.cpp'
        if key == 'v3_final' and (ROOT / 'submission/forgeV3.cpp').exists():
            href = 'submission/forgeV3.cpp'
        elif key == 'r1_fast' and (ROOT / 'submission/forgeV2.cpp').exists():
            href = 'submission/forgeV2.cpp'
        else:
            href = cpp_rel
        cards += f'<article><h3><a href="{href}">{lbl} ↗</a></h3><p>{desc}</p>{extra}</article>'

    playoff_rows = '''<tr><th>Forge v3 · 终极版 vs Forge v3 · 32宽版</th><td>12 / 7 / 5</td><td>9 / 5 / 10</td><td><strong>21 / 12 / 15</strong></td><td><strong>56.2%</strong></td></tr>
<tr><th>Forge v3 · 终极版 vs Forge v2 + 搜索升级</th><td>13 / 7 / 4</td><td>6 / 5 / 13</td><td><strong>19 / 12 / 17</strong></td><td><strong>52.1%</strong></td></tr>
<tr><th>Forge v3 · 32宽版 vs Forge v2 + 搜索升级</th><td>11 / 6 / 7</td><td>7 / 9 / 8</td><td>18 / 15 / 15</td><td>53.1%</td></tr>'''

    return f'''<div class="fg-hero"><div><div class="fg-kicker">FORGE V2 / V3　/　116 维空间与急所特征 · 2-way TT 去 PUCT · 7.8 万纯强教师精馏</div>
<h2>Forge v3 终极版夺冠 · 对 Rapfi 刷新全项目纪录</h2>
<p>在与上轮完全相同且严格隔离的 96 盘普通+平衡测试集中，<strong>{best_rapfi_label}</strong> 对 6 万节点 Rapfi 取得 <strong>{best_rapfi_score:.1%}</strong> 得分率（原版 Forge 为 {score_pct(forge_rapfi_96)}），平衡开局达到 <strong>{score_pct(best_bal_rapfi_games)}</strong>（原版为 {score_pct(forge_bal_rapfi)}）。<strong>Forge v3 终极版（<a href="submission/forgeV3.cpp">submission/forgeV3.cpp ↗</a>）</strong>在三强平衡开局循环赛中双杀对手（总得分率 54.2%），并在完整 81 秒课程计时协议下首次执白直接击败原版 Forge（1 胜 1 和 0 负）。<a href="ForgeV3详解.html" style="font-weight:700;margin-left:6px">查看 Forge v3 逐行源码详解 ↗</a></p></div>
<div class="fg-numbers"><div><span>{best_rapfi_label} · 对 Rapfi 96 盘</span><b>{best_rapfi_score:.1%}</b></div><div><span>平衡开局对 Rapfi</span><b>{score_pct(best_bal_rapfi_games)}</b></div></div></div>
<div class="fg-box" id="v2-results"><div class="fg-head"><h2>Forge v2 / v3 同套件换色实测（含历史参照）</h2><div class="fg-switch">{tabs}</div></div>{panels}
<p class="fg-def">三项数字为胜 / 和 / 负；得分率将和局计半胜。所有 v2/v3 候选均采用相同 40 ms 限时与 6 万节点 Rapfi，与上轮结果可直接同台对比。<span class="fg-more">点击回放 ↗ 查看逐手棋谱。</span></p></div>
<div class="fg-box"><h2>96 盘合计与平衡开局得分率总表</h2>
<div class="fg-scroll"><table><thead><tr><th>版本</th><th>对原版 · 96 盘得分率</th><th>对原版 · 平衡 48 盘</th><th>对 Rapfi · 96 盘得分率</th><th>对 Rapfi · 平衡 48 盘</th></tr></thead><tbody>{totals}</tbody></table></div>
<h3 style="margin-top:20px">三强平衡开局循环总决赛（48 盘/对，40 ms）</h3>
<div class="fg-scroll"><table><thead><tr><th>对阵（左方视角）</th><th>左侧执黑</th><th>左侧执白</th><th>胜 / 和 / 负</th><th>左侧得分率</th></tr></thead><tbody>{playoff_rows}</tbody></table></div>
<div class="nx-cards">{cards}</div></div>
<h2 id="next-rl">Forge 续训与白棋专项 · 4,480 盘对照</h2>'''
