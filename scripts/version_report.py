"""Generate the offline version atlas, with source links, evidence and individual replays."""
from collections import Counter
from html import escape
from pathlib import Path
import json
import statistics
import subprocess
import forge_report

ROOT=Path(__file__).resolve().parents[1]
MATCH=ROOT/'matches'
RUN=ROOT/'training/runs'
ALT=RUN/'alternatives'
NAMES={'pns':'旧 PNS/VCT + PVS','puct':'旧 PUCT 神经树','reference':'原排序 6×10','guard':'九手战术复核','policy':'直接模仿策略','policy_guard':'模仿策略＋短杀筛查','rollout':'蒙特卡洛模拟'}
START=''.join('1' if p in (66,77) else '2' if p in (65,78) else '0' for p in range(144))
def read(p):return json.loads(p.read_text())
def lines(p):return [json.loads(s) for s in p.read_text().splitlines() if s]
def link(p,label):
    p=Path(p)
    assert (ROOT/p).exists(),p
    return f'<a href="{escape(str(p))}">{escape(label)}</a>'
def wdl(vals):
    a=list(vals)
    return [a.count(k) for k in (1,0,-1)]
def result(g,side):return 0 if not g['winner'] else 1 if g['winner']==side else -1
def fraction(w):
    n=sum(w)
    return (w[0]+w[1]*.5)/n if n else 0
def bar(w):
    return '<span class="resultbar">'+''.join(f'<i style="width:{100*n/sum(w):.3f}%;background:{color}"></i>' for n,color in zip(w,['#286756','#d9b468','#c5cec8']))+'</span>'
def counts(w):return ' / '.join(map(str,w))
def table(head,rows):
    return '<div class="scroll"><table><thead><tr>'+''.join(f'<th>{v}</th>' for v in head)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{v}</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table></div>'
def panel(title,body,opened=False):
    return f'<details class="panel segment" {"open" if opened else ""}><summary>{title}</summary>{body}</details>'
def code(p):return link(p,'源码')
def plotline(seq):
    lo,hi=min(seq),max(seq)
    points=' '.join(f'{8+i*204/(len(seq)-1):.1f},{42-(v-lo)*34/(hi-lo or 1):.1f}' for i,v in enumerate(seq))
    return f'<svg viewBox="0 0 220 50" width="220" height="50" role="img" aria-label="各轮验证交叉熵"><polyline points="{points}" fill="none" stroke="#286756" stroke-width="3"/></svg>'

def build():
    games=lines(ALT/'games.jsonl');test=read(ALT/'positions.json');tr=read(ALT/'train.json')
    overview, batches=forge_report.build()
    sections=[];groups=forge_report.atlas_games(batches);rows=[]
    for i,n in enumerate(('pns','puct','guard','rollout','policy','policy_guard')):
        gs=sorted((g for g in games if g['name']==n),key=lambda g:(g['opening'],g['side']))
        w=wdl(result(g,g['side']) for g in gs)
        black,white=[wdl(result(g,s) for g in gs if g['side']==s) for s in (1,2)]
        times=sorted(ms for g in gs for ms in g['ms'])
        rows.append([NAMES[n],bar(w),counts(w),f'{w[0]/sum(w):.1%}',f'{fraction(w):.1%}',counts(black),counts(white),f'{times[int(.95*(len(times)-1))]:.1f}'])
        if n not in ('pns','puct','guard'):
            groups.append(dict(number=-i-1,label=NAMES[n],games=[dict(round=j,own_side=g['side'],winner=g['winner'],moves=g['moves'],initial_board=START,opponent='原排序 6×10') for j,g in enumerate(gs,1)]))
    sections.append('<section class="panel segment"><h2>历史实验 · 六种方法对原排序 6×10</h2><p>2026 年 12 月 5 日 · 24 个开局，各换色一次。对手采用上一轮微调权重、原排序、深度 6、宽度 10。每个配置独立打 48 局。</p>'+table(['引擎','胜 · 和 · 负','胜 / 和 / 负','胜率','得分率','执黑','执白','每手 P95（ms）'],rows)+'<p>这组实验里，旧 PNS/VCT 的总得分领先，九手复核与参照打平。旧 PUCT 单独选点的结果，不能直接当作它在 Forge 内辅助排序的收益。</p></section>')
    rows=[]
    for n in NAMES:
        cells=[]
        for k in ('attack','defend','oj'):
            xs=[v for v in test if v['kind']==k]
            cells.append(f"{sum(v['choices'][n] in v['answers'] for v in xs)} / {len(xs)}")
        coords=['（%d，%d）'%divmod(v['choices'][n],12) for v in test if v['kind']=='oj']
        rows.append([NAMES[n],*cells,*coords])
    sections.append(panel('局面诊断 · 双杀与提前防守',table(['引擎','制造双杀','阻止下一手双杀','已知防点命中','第 17 局','第 29 局'],rows)+'<p>从独立 500 题中取 48 个不同原局面，撤回一手构造攻击题，再撤回一手构造防守题。每题枚举合法应手并独立计算可接受落点。两题一组，共 96 题，衡量的是短期威胁。OJ 两题单列，只考查能否走出此前找到的预防点，不能证明随后一定守和。</p>',True))
    desc=[
        ('旧 PNS/VCT + PVS','用证明数选择优先展开的攻防节点，搜连续威胁；平静局面转入主变搜索','能从对手的杀棋路线寻找防点，限制防守候选数时可能漏掉反击。','training/alternatives/pns_vct.cpp'),
        ('旧 PUCT 神经树','用先验分配 1,400 次模拟，叶子结合神经网络和连续冲四检查','可把多次模拟集中在有希望的分支，旧版会误把限宽后的全败当作必败。','training/alternatives/puct_mcts.cpp'),
        ('原排序 6×10','候选打分、VCF、Alpha-Beta 与价值网络','上一轮得分率最高；在本轮 96 道短杀题上全中。根节点宽度限制会漏掉安静防点。','training/candidate_engine.cpp'),
        ('九手战术复核','先算 6×10，再检查连续冲四和允许两步非冲四攻击的威胁序列','能跳出前十候选；对非强制攻击逐个验防守应手。额外复核限时 180 ms，未找到杀法的局面仍有不确定性。','training/alternatives/proof_guard.cpp'),
        ('直接模仿策略','四个方向各看八格，学习每个空点的落子概率','全盘直接选点，推理轻。有限教师棋谱对陌生防守覆盖较少。','training/alternatives/pattern_policy.py'),
        ('模仿策略＋短杀筛查','优先从成五、必堵和三手双杀应对集合中选点','在短杀题上改善显著；较长的威胁链仍由局部策略判断。','training/alternatives/short_tactics.py'),
        ('蒙特卡洛模拟','根节点 UCB1 分配 120 次模拟，每次最多推演 24 手','能通过后续对局采样识别组合威胁。固定 12 个初始分支、截断局面记零，罕见的强制反击容易漏算。','training/alternatives/rollout.cpp')]
    hist=tr['history'];best=min(hist,key=lambda x:x['loss'])
    sections.append(panel('历史方法的代码、优势与局限',table(['版本','做法','优势与局限','实现'],[[a,b,c,code(d)] for a,b,c,d in desc])+f'<p>模仿策略用 Hint 的 52 局、{tr["train"]} 个实际落子训练，另 12 局、{tr["valid"]} 手验证。训练 12 轮，按验证交叉熵选第 {best["epoch"]} 轮。教师落点首选命中率由 {hist[0]["top1"]:.1%} 升到 {best["top1"]:.1%}。模拟引擎按局面采样，无训练权重。</p>'+plotline([v['loss'] for v in hist])+f'<small>验证交叉熵　{hist[0]["loss"]:.2f} → {hist[-1]["loss"]:.2f}</small><p>'+link('training/runs/alternatives/pattern.npy','策略权重')+' · '+code('training/alternatives/evaluate.py')+'</p>',True))
    rows=[]
    for p in sorted(MATCH.glob('*.jsonl')):
        gs=lines(p)
        for tier in sorted({v['tier'] for v in gs}):
            part=[v for v in gs if v['tier']==tier]
            w=wdl(result(g,g['baseline']) for g in part)
            rows.append([link(p.relative_to(ROOT),p.stem),tier,len(part),counts(w),bar(w),f'{fraction(w):.1%}'])
    base_notes=[('V1','折扣终局回归，VCF 修正；计算轻，弱点是候选与搜索较浅。','training/train.py'),
                ('交叉窗口 / V2','优先四三、双三，调整宽度与深度；限宽可控制耗时，早期防点容易被截掉。','training/play.py'),
                ('监督 V3 · Hard / Hint','执白微调教师搜索分；能学习对手的中局判断，标签依赖教师。','training/train_white.py'),
                ('V4','只回归 Hint 自弈实际手的折扣终局结果；目标直接，但单条轨迹难定早期失误。','training/train.py'),
                ('OJ 提交 #3','提交序号 V3 使用策略迭代第 8 轮的 C++ 实现；有整局时钟。败谱归档仅含输掉的单局。','submission/policyRound8.cpp')]
    sections.append(panel('基线与 OJ 提交 · V1 至 V4',table(['版本','做法与取舍','代码'],[[n,t,code(p)] for n,t,p in base_notes])+code('submission/baselineV3.cpp')+' · '+link('matches/败谱回放.html','OJ 败谱及分析')+table(['历史批次','对手','局数','胜 / 和 / 负','分布','得分率'],rows)))
    snippets=[]
    for tag in ('baseline-v1','baseline-v2','baselineV2','baselineV3','baselineV4'):
        src=subprocess.check_output(['git','show',tag+':training/play.py'],cwd=ROOT,text=True)
        snippets.append('<details><summary>'+tag+' · 当时的行棋源码</summary><pre>'+escape(src)+'</pre></details>')
    sections.append(panel('Git 历史版本源码', ''.join(snippets)))
    rows=[]
    for v in sorted(read(MATCH/'rl-checkpoint-ranking/ranking.json')['ranking'],key=lambda v:v['checkpoint']):
        rows.append([link('training/runs/'+v['checkpoint'],v['checkpoint']),counts(v['hard']['wdl']),counts(v['v3']['wdl']),bar(v['wdl']),f"{v['score_pct']:.1f}%"])
    sections.append(panel('策略迭代与价值迭代 · 全部 16 个检查点','<p>策略迭代用搜索策略的自弈结果更新价值，受终局样本波动影响。价值迭代用搜索回传作目标，可利用中间局面，同时会传递估值偏差。每个检查点分别对 Hard 和监督 V3 各打 200 局。</p>'+code('training/rl.py')+' · '+code('training/rl_engine.cpp')+table(['检查点及权重','对 Hard','对监督 V3','合计胜和负','合计得分率'],rows)))
    rows=[]
    for n,stats in read(MATCH/'rl-hell-hint-800/summary.json')['results'].items():
        rows.append([n,counts(stats['hell']['wdl']),counts(stats['hint']['wdl'])])
    sections.append(panel('强档对手复测 · Hell 与 Hint',table(['检查点','对 Hell · 胜和负','对 Hint · 胜和负'],rows)+'<p>四个检查点各与两档对手打 100 局，共 800 局。</p>'))
    w=read(RUN/'rl-white-defense/metrics.json')
    rows=[[link(f'training/runs/rl-white-defense/round-{g["round"]:03d}',str(g['round'])),counts(g['arena_wdl']),bar(g['arena_wdl'])] for g in w['rounds']]
    strong=read(MATCH/'rl-white-defense-round008/summary.json')['results']
    sections.append(panel('白方保和专项 · 全部 8 轮','<p>白胜 +0.25、和 0、白负 −1；目标倾向少输，会牺牲一部分胜局。训练内选第 6 轮。独立 192 局测试的胜 / 和 / 负：初始 '+counts(w['baseline_test_wdl'])+'，第 6 轮 '+counts(w['selected_test_wdl'])+'，第 8 轮 '+counts(w['final_test_wdl'])+'。第 8 轮执白对 Hell 为 '+counts(strong['hell']['wdl'])+'，对 Hint 为 '+counts(strong['hint']['wdl'])+'。</p>'+code('training/rl_white.py')+table(['轮次及权重','固定 120 局 · 胜和负','分布'],rows)))
    prev=read(RUN/'candidate-trial/metrics.json');labels=['原排序','同档优先防守','防守保留名额','试下后评估威胁'];notes=['保留进攻先手，低排名防点易漏','同档竞争时优先防守，进攻节奏可能放慢','保证部分候选用于防守，牺牲普通名额','能评估落子后对手威胁，根节点成本较高']
    rows=[]
    for n,(rule,d,width,_) in prev['configs'].items():
        a=prev['arena'][n];v=[a['counts'].get(k,0) for k in ('win','draw','loss')]
        rows.append([labels[rule],f'{d}×{width}',notes[rule],counts(v),bar(v),f'{fraction(v):.1%}'])
    sections.append(panel('上一轮候选规则 · 全部 10 组配置','<p>32 个开局换色，对手为冻结的 OJ 第 3 次提交。当前实验对手采用微调权重和 6×10。胜率应在同一批对手和开局内比较。</p>'+code('training/candidate_engine.cpp')+' · '+link('training/runs/candidate-trial/实验回放.html','640 局实验汇总与败谱')+table(['规则','搜索','取舍','胜 / 和 / 负','分布','得分率'],rows)))
    tpl=(ROOT/'scripts/replays.template.html').read_text()
    tpl=tpl.replace('<main>','<main>'+overview+'<details class="panel segment"><summary>历史版本与实验数据</summary>'+''.join(sections)+'</details><h2 id="replay" style="margin:20px 0 8px">棋谱回放</h2>').replace('五子棋 · 败谱回放','五子棋 · 全版本对照').replace('OJ 对局档案','<a style="color:inherit" href="五子棋版本详解.html">算法与版本详解 ↗</a>').replace(' 数据汇总 · ',' 对局汇总 · ').replace(' 局败谱',' 局棋谱').replace('败谱 · ','棋谱 · ').replace('color[g.own_side] + "负 · "', 'color[g.own_side] + (g.winner===0?"和":g.winner===g.own_side?"胜":"负") + " · "').replace('color[game.winner] + "胜"', '(game.winner?color[game.winner]+"胜":"和棋")')
    # Match outcomes vary here; loss-only statistics in the OJ template are inapplicable.
    tpl=tpl.replace('el("overview").hidden = !v.games.length;', 'el("overview").hidden = true;').replace('renderOverview(); listGames();','listGames();').replace('color[game.winner] + "胜 · 第 " + game.round + " 小局"', '(game.winner?color[game.winner]+"胜":"和棋") + " · 第 " + game.round + " 局"')
    tpl=tpl.replace('<nav id="versions" aria-label="提交版本"></nav>', '<select id="versions" aria-label="选择对局组" style="max-width:100%;margin-bottom:12px"></select>')
    a=tpl.index('  for (const b of el("versions").children)')
    b=tpl.index('  el("empty").hidden',a)
    tpl=tpl[:a]+'  el("versions").value=String(v.number);\n'+tpl[b:]
    a=tpl.index('for(const v of archive){')
    b=tpl.index('el("side").onchange',a)
    tpl=tpl[:a]+'''for(const v of archive) el("versions").add(new Option(v.label+" · "+v.games.length+" 局",v.number));
el("versions").onchange=()=>openVersion(archive.find(v=>v.number===Number(el("versions").value)));
window.openForgeReplay=(group,index,step)=>{
  openVersion(archive[group]); openGame(index); setPly(step||game.offset||0);
};
'''+tpl[b:]
    tpl=tpl.replace('  setPly(0);','  if(game.offset) el("gameMeta").textContent+=" · 前 "+game.offset+" 手为追加开局"; setPly(game.offset||0);')
    tpl=tpl.replace('我方执','左方执').replace('单局败谱','单局棋谱')
    css='''.segment{margin:0 0 12px}.segment summary{font-size:18px;font-weight:650;cursor:pointer}.segment p{margin:9px 0}.scroll{overflow-x:auto;margin:10px 0}table{border-collapse:collapse;width:100%;font-size:14px}td,th{text-align:left;padding:7px 9px;border-bottom:1px solid #dbe0d6}th{color:#45634e}pre{overflow:auto;max-height:400px}.resultbar{display:flex;width:90px;height:10px;border-radius:4px;overflow:hidden}.resultbar i{height:100%}svg{vertical-align:middle}'''
    (ROOT/'五子棋全版本对照.html').write_text(tpl.replace('</style>',css+'</style>').replace('{{ARCHIVE}}',json.dumps(groups,ensure_ascii=False,separators=(',',':'))))
if __name__=='__main__':build()
