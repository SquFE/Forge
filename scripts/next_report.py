"""Generate the continuation dashboard directly from paired matches and checkpoints."""
import json
from pathlib import Path
from forge_report import outcome_row,wdl,rate,distribution

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'training/runs/forge-next'
MATCH=ROOT/'matches/forge-next'
LABELS={'white':'Value + White 12','value':'Value 12','zero':'Zero 8','policy':'自弈 Policy 8','v3':'Value 3','forge':'原版 Forge','rapfi':'Rapfi'}
NOTES={'white':'从 Value 3 分出，冻结原版黑棋，只回归白方搜索值。白方搜索使用独立价值网。',
       'value':'以搜索后的局面评分继续训练共享价值网。第 12 轮验证误差没有下降，沿用第 11 轮参数。',
       'zero':'从 Zero 3 续训，在分色线性策略上增加 40 → 8 → 1 的非线性修正，学习 PUCT 访问分布。价值目标混合 50% 终局、30% 搜索和 20% Rapfi 估分。',
       'policy':'从 Policy 3 续训。用自弈终局胜负做蒙特卡洛回归，每往前一手乘 0.99。只改价值网，通过下一轮搜索间接改进策略。'}


def read(kind,name,opp):
    path=MATCH/f'{kind}-{name}.jsonl'
    return [g for g in map(json.loads,path.read_text().splitlines()) if g['opponent']==opp]


def curve(name):
    folder=DATA/name
    rows=[(int(p.parent.name),json.loads(p.read_text())) for p in folder.glob('*/metrics.json')]
    rows.sort()
    top=max(m['mse'][0] for r,m in rows)
    svg='<svg viewBox="0 0 290 110" style="width:100%;height:auto" role="img" aria-label="逐轮验证均方误差">'
    for j,color in enumerate(['#bb8434','#206b56']):
        pts=[(18+i*254/(len(rows)-1),78-68*m['mse'][j]/top) for i,(r,m) in enumerate(rows)]
        svg+=f'<polyline points="{" ".join(f"{x:.2f},{y:.2f}" for x,y in pts)}" stroke="{color}" stroke-width="2" fill="none"/>'
        for (x,y),(r,m) in zip(pts,rows):
            svg+=f'<circle cx="{x}" cy="{y}" r="3" fill="{color}"><title>第 {r} 轮　{m["mse"][0]:.4f} → {m["mse"][1]:.4f}</title></circle>'
            if j:
                svg+=f'<text x="{x}" y="99" font-size="12" text-anchor="middle" fill="#456155">{r}</text>'
    before,after=rows[-1][1]['mse']
    return f'''<article><h3><a href="training/runs/forge-next/{name}/player.cpp">{LABELS[name]} ↗</a></h3>
<p>{NOTES[name]}</p>{svg}</svg><small>末轮 MSE　{before:.4f} → {after:.4f}</small>
<details><summary>查看 {len(rows)*160:,} 盘的逐轮指标</summary><table><tr><th>轮次</th><th>训练样本</th><th>更新前</th><th>更新后</th></tr>
{''.join(f'<tr><td>{r}</td><td>{m["train"]}</td><td>{m["mse"][0]:.4f}</td><td>{m["mse"][1]:.4f}</td></tr>' for r,m in rows)}</table></details></article>'''


def dashboard(groups):
    def register(label,games):
        idx=len(groups)
        groups.append(dict(label=label,games=games))
        return idx
    tabs=panels=''
    for i,(kind,label) in enumerate([('balanced','平衡开局'),('ordinary','普通开局'),('course','课程开局')]):
        tabs+=f'<button aria-controls="next{i}" aria-pressed="{str(i==0).lower()}">{label}</button>'
        rows=''
        for opp in ('forge','rapfi'):
            for n in LABELS:
                if n=='rapfi' or n=='forge' and opp=='forge' or n=='v3' and kind=='course': continue
                games=read(kind,n,opp)
                title=LABELS[n]+' 对 '+LABELS[opp]
                rows+=outcome_row(title,games,register(label+' · '+title,games))
        note=('固定四子开局，各换色一次。使用课程程序自身计时，Rapfi 目标 150 万节点。按盘面计胜负，原版 Forge 执白时 Rapfi 有一手用时 2,001.81 ms。' if kind=='course' else
              '24 个新开局，各换色一次。每手 40 ms，Rapfi 目标 6 万节点。'+('先由 Rapfi 用 2.4 万节点选出估分绝对值 ≤ 90 的开局。' if kind=='balanced' else '中央随机追加四手。'))
        panels+=f'''<section class="fg-set" id="next{i}" {'' if not i else 'hidden'}><p>{note}</p>
<div class="fg-scroll"><table><thead><tr><th>左方视角</th><th>胜率</th><th>执黑胜率</th><th>执白胜率</th><th>胜 / 和 / 负</th><th>得分率</th><th>棋谱</th></tr></thead>
<tbody>{rows}</tbody></table></div></section>'''
    line=''
    line_games=[]
    for n in ('white','value','zero','policy','forge'):
        gs=read('line',n,'rapfi')
        line_games.extend(gs)
        cells=''
        for p in (41,64,76):
            sub=[g for g in gs if g['opening'][-1]==p]
            idx=register(f'{LABELS[n]} 白 {p} 对 Rapfi · 3 / 12 / 60 万节点',sub)
            cells+=f'<td><button data-game="{idx}" data-ply="6">{ " / ".join(map(str,wdl(sub)))} ↗</button></td>'
        if n!='forge':
            extra=read('line',n,'forge')
            idx=register(f'{LABELS[n]} 白 41 / 64 / 76 对原版',extra)
            cells+=f'<td><button data-game="{idx}" data-ply="6">{ " / ".join(map(str,wdl(extra)))} ↗</button></td>'
        else:
            cells+='<td>—</td>'
        line+=f'<tr><th>{LABELS[n]}</th>{cells}</tr>'
    white=read('balanced','white','forge')
    val=read('balanced','value','forge')
    totals=''
    for n in ('white','value','zero','policy','v3','forge'):
        cells=''
        for opp in ('forge','rapfi'):
            if n==opp:
                cells+='<td>—</td><td>—</td>'
                continue
            games=read('ordinary',n,opp)+read('balanced',n,opp)
            for side in (0,2):
                w,d,l=wdl(games,side)
                cells+=f'<td><strong>{rate(games,side)}</strong><small>{w} / {d} / {l}</small></td>'
        totals+=f'<tr><th>{LABELS[n]}</th>{cells}</tr>'
    return f'''<style>
#forge .nx-cards{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:22px;margin-top:16px}}
#forge .nx-cards article{{border-top:2px solid #c7d8cd;padding-top:12px;min-width:0}}
#forge .nx-cards p{{font-size:14px;min-height:78px;margin-top:8px}}
#forge .nx-cards summary{{font-size:13px;cursor:pointer;color:#26614f;margin-top:8px}}
#forge .nx-cards details{{overflow:auto}}
#forge .nx-cards td,#forge .nx-cards th{{padding:4px;font-size:12px}}
@media(max-width:760px){{#forge .nx-cards{{grid-template-columns:1fr}}#forge .nx-cards p{{min-height:auto}}}}
</style>
<div class="fg-hero"><div><div class="fg-kicker">FORGE　/　自弈续训 · 4,480 盘</div>
<h2>白棋专项在平衡开局赢得更多</h2>
<p>对原版 Forge 执白，各打 24 盘。白棋专项赢了 {wdl(white,2)[0]} 盘，共享价值网赢了 {wdl(val,2)[0]} 盘。Value 3 也赢了 10 盘。普通开局下，白棋专项 0 胜 1 和 23 负，尚未显示稳定提升。</p></div>
<div class="fg-numbers"><div><span>Value + White 12 · 白胜率</span><b>{rate(white,2)}</b></div><div><span>Value 12 · 白胜率</span><b>{rate(val,2)}</b></div></div></div>
<div class="fg-box" id="rl-results"><div class="fg-head"><h2>三路续训 · 换色实测</h2><div class="fg-switch">{tabs}</div></div>{panels}
<p class="fg-def">三项数字为胜 / 和 / 负。胜率只计胜局，得分率将和局计半胜。Value 3 是上轮检查点，在同一批新开局复测。<span class="fg-more">左滑查看棋谱。</span></p></div>
<div class="fg-box"><h2>普通和平衡开局合计 · 胜率</h2>
<div class="fg-scroll"><table><thead><tr><th>版本</th><th>对原版 · 96 盘</th><th>其中执白 · 48 盘</th><th>对 Rapfi · 96 盘</th><th>其中执白 · 48 盘</th></tr></thead><tbody>{totals}</tbody></table></div>
<p>自弈 Policy 8 对原版 40 胜 23 和 33 负，得分率 53.6%。执白 6 胜 14 和 28 负，比白棋专项少赢 4 盘，多和 12 盘。对 Rapfi 执白仅 1 胜 1 和 46 负。</p>
<p>Zero 8 对原版 Forge 为 45 胜 12 和 39 负，得分率 53.1%。对 Rapfi 为 27 胜 5 和 64 负，执白仅 1 胜 1 和 46 负。短时测试的领先幅度有限，暂时保留原版。</p>
<p>Value 3 对原版得分率 53.1%，到第 12 轮降至 42.7%。更贴近搜索评分，并不保证实战变强。</p></div>
<div class="fg-box" id="rl-learning"><h2>三路训练与白棋专项各学了什么？</h2>
<p class="fg-def">横轴为轮次。<b style="color:#946121">金线为更新前</b>，<b style="color:#206b56">绿线为更新后</b>。每轮换一批验证局面，纵轴各自缩放，只比较同轮的两点。数值越低，越接近该轮训练目标。</p>
<div class="nx-cards">{''.join(curve(n) for n in NOTES)}</div></div>
<div class="fg-box"><h2>白棋第六手 · 换个防点能守住吗？</h2>
<p class="fg-def">固定前五手 52、53、88、99、63，预置白棋第六手，再分别迎战 3 万、12 万、60 万节点的 Rapfi。每格为白方胜 / 和 / 负，点击可从第六手开始回放。前三列对 Rapfi 共 {distribution(line_games)}，仍不能证明该局面必败。</p>
<div class="fg-scroll"><table><thead><tr><th>执白引擎</th><th>白 41</th><th>白 64</th><th>白 76</th><th>对原版 · 三手合计</th></tr></thead>{line}</table></div></div>
<h2 id="history">原版 Forge · 历史对照</h2>'''
