"""Generate ForgeV3详解.html: a dedicated, self-contained technical deep-dive into submission/forgeV3.cpp."""
from html import escape
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CPP_PATH = ROOT / 'submission/forgeV3.cpp'
OUT_HTML = ROOT / 'docs' / 'ForgeV3详解.html'


def code_block(lines, start, end, title=''):
    """Render 1-indexed [start, end] lines from submission/forgeV3.cpp with line numbers."""
    rows = []
    for ln in range(start, end + 1):
        text = lines[ln - 1].replace('\t', '    ')
        rows.append(f'<span class="ln">{ln:>3}</span>{escape(text)}')
    head = f'<div class="code-head"><span>{escape(title)}</span><span>submission/forgeV3.cpp · L{start}–L{end}</span></div>' if title else ''
    return f'<div class="code-box">{head}<pre><code>' + '\n'.join(rows) + '</code></pre></div>'


def svg_board_rings():
    """12x12 board showing 3 spatial rings + 4 quadrants."""
    cells = []
    colors = ['#cbe5d8', '#e5f0e8', '#f4f1e8']
    for r in range(12):
        for c in range(12):
            d = max(abs(2 * r - 11), abs(2 * c - 11))
            rg = 0 if d <= 3 else (1 if d <= 7 else 2)
            x, y = 24 + c * 22, 24 + r * 22
            cells.append(f'<rect x="{x}" y="{y}" width="21" height="21" rx="3" fill="{colors[rg]}" stroke="#d4ddd6" stroke-width="0.8"/>')
    # Quadrant divider lines
    mid = 24 + 6 * 22 - 0.5
    div = (f'<line x1="{mid}" y1="20" x2="{mid}" y2="{24+12*22+4}" stroke="#b97a29" stroke-width="2" stroke-dasharray="5,4"/>'
           f'<line x1="20" y1="{mid}" x2="{24+12*22+4}" y2="{mid}" stroke="#b97a29" stroke-width="2" stroke-dasharray="5,4"/>')
    # Initial 4 stones
    stones = [(5, 6, '#1a2822'), (6, 5, '#1a2822'), (5, 5, '#ffffff'), (6, 6, '#ffffff')]
    st_svg = ''.join(f'<circle cx="{24+c*22+10.5}" cy="{24+r*22+10.5}" r="7.5" fill="{col}" stroke="#1a2822" stroke-width="1.3"/>' for r, c, col in stones)
    legend = '''
    <g transform="translate(304,34)" font-size="13" fill="#23372f">
      <text y="0" font-weight="700" font-size="14">空间圈层 ring[p]</text>
      <rect y="14" width="16" height="16" rx="3" fill="#cbe5d8" stroke="#99bba9"/><text x="24" y="27">ring 0 · 内核 4×4（天元核心区）</text>
      <rect y="40" width="16" height="16" rx="3" fill="#e5f0e8" stroke="#b5ccc0"/><text x="24" y="53">ring 1 · 中腹 8×8（主战场）</text>
      <rect y="66" width="16" height="16" rx="3" fill="#f4f1e8" stroke="#d4ddd6"/><text x="24" y="79">ring 2 · 外圈 12×12（边角区）</text>
      <text y="118" font-weight="700" font-size="14">四象限集中度 quad[p]</text>
      <line x1="0" y1="134" x2="22" y2="134" stroke="#b97a29" stroke-width="2.2" stroke-dasharray="5,3"/>
      <text x="28" y="138">虚线划分四个 6×6 象限</text>
      <text y="162" fill="#4f665c" font-size="12">统计 max(q) 与 max(q)−min(q)</text>
      <text y="180" fill="#4f665c" font-size="12">天然满足 D4 旋转/镜像不变性，</text>
      <text y="198" fill="#4f665c" font-size="12">用于识别“局部兵力以多打少”。</text>
      <text y="232" font-weight="700" font-size="14">攻防急所 Max-Pooling</text>
      <text y="252" fill="#4f665c" font-size="12">max(grp_my)、max(grp_op)、</text>
      <text y="270" fill="#4f665c" font-size="12">max(grp_my+grp_op) 与强威胁差。</text>
    </g>'''
    return f'<svg viewBox="0 0 560 310" class="diagram" role="img" aria-label="12x12空间圈层与四象限图解">{"".join(cells)}{div}{st_svg}{legend}</svg>'


def svg_pipeline():
    """Choose() pipeline & time budget diagram."""
    return '''<svg viewBox="0 0 780 215" class="diagram" role="img" aria-label="choose决策流水线与时间预算分配">
  <defs>
    <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M0,1 L9,5 L0,9 z" fill="#1e5c4a"/>
    </marker>
  </defs>
  <g font-size="12.5" font-family="system-ui, -apple-system, sans-serif">
    <rect x="10" y="22" width="112" height="58" rx="10" fill="#eef6f1" stroke="#1e5c4a" stroke-width="1.5"/>
    <text x="66" y="46" text-anchor="middle" font-weight="700" fill="#164437">1. 即时战术</text>
    <text x="66" y="65" text-anchor="middle" fill="#466056" font-size="11">成五 / 必挡 / 双杀</text>

    <line x1="122" y1="51" x2="146" y2="51" stroke="#1e5c4a" stroke-width="1.6" marker-end="url(#arr)"/>

    <rect x="148" y="22" width="112" height="58" rx="10" fill="#eef6f1" stroke="#1e5c4a" stroke-width="1.5"/>
    <text x="204" y="46" text-anchor="middle" font-weight="700" fill="#164437">2. 开局表</text>
    <text x="204" y="65" text-anchor="middle" fill="#466056" font-size="11">1,301 局面二分</text>

    <line x1="260" y1="51" x2="284" y2="51" stroke="#1e5c4a" stroke-width="1.6" marker-end="url(#arr)"/>

    <rect x="286" y="22" width="128" height="58" rx="10" fill="#fdf5e8" stroke="#b97a29" stroke-width="1.5"/>
    <text x="350" y="46" text-anchor="middle" font-weight="700" fill="#7c4e12">3. 进攻 VCT</text>
    <text x="350" y="65" text-anchor="middle" fill="#7c4e12" font-size="11">预算 10% · dep≤17</text>

    <line x1="414" y1="51" x2="438" y2="51" stroke="#1e5c4a" stroke-width="1.6" marker-end="url(#arr)"/>

    <rect x="440" y="22" width="142" height="58" rx="10" fill="#fdf5e8" stroke="#b97a29" stroke-width="1.5"/>
    <text x="511" y="46" text-anchor="middle" font-weight="700" fill="#7c4e12">4. 防守探测+筛查</text>
    <text x="511" y="65" text-anchor="middle" fill="#7c4e12" font-size="11">5% 探测 + 10% 过滤</text>

    <line x1="582" y1="51" x2="606" y2="51" stroke="#1e5c4a" stroke-width="1.6" marker-end="url(#arr)"/>

    <rect x="608" y="16" width="162" height="70" rx="10" fill="#1e5c4a" stroke="#164437" stroke-width="1.5"/>
    <text x="689" y="45" text-anchor="middle" font-weight="700" fill="#ffffff" font-size="13.5">5. 迭代加深 PVS</text>
    <text x="689" y="66" text-anchor="middle" fill="#d3efe3" font-size="11.5">主力预算 ~75% · 2-way TT</text>

    <!-- Time budget bar -->
    <text x="12" y="128" font-weight="700" fill="#23372f" font-size="13">单步时间预算分配对比（v3 移除短时 PUCT，将约 75% 时间集中给主力 PVS）</text>
    <rect x="12" y="142" width="76" height="28" rx="4" fill="#d39642"/>
    <text x="50" y="160" text-anchor="middle" fill="#fff" font-weight="700" font-size="11.5">进攻 10%</text>
    <rect x="90" y="142" width="38" height="28" rx="4" fill="#c07f2e"/>
    <text x="109" y="160" text-anchor="middle" fill="#fff" font-weight="700" font-size="11">5%</text>
    <rect x="130" y="142" width="76" height="28" rx="4" fill="#a86a1f"/>
    <text x="168" y="160" text-anchor="middle" fill="#fff" font-weight="700" font-size="11.5">筛查 10%</text>
    <rect x="208" y="142" width="560" height="28" rx="4" fill="#1e5c4a"/>
    <text x="488" y="160" text-anchor="middle" fill="#fff" font-weight="700" font-size="12.5">主力迭代加深 PVS（约 75% 预算 · 2-way 深度优先 TT + 死格跳过 + LMR）</text>
    <text x="12" y="194" fill="#5b6f66" font-size="11.5">注：若第 1、2、3 步直接找到必杀或命中开局表，则立即返回；若第 4 步未探测到对手杀棋，则跳过筛查，PVS 预算最高可达 ~85%。</text>
  </g>
</svg>'''


def svg_window_lut():
    """9-cell directional window -> 16-bit code -> 11-ary pattern table."""
    boxes = []
    labels = ['-4', '-3', '-2', '-1', '中心p', '+1', '+2', '+3', '+4']
    for i, lb in enumerate(labels):
        x = 20 + i * 62
        is_c = (i == 4)
        fill = '#1e5c4a' if is_c else '#f4f1e8'
        fg = '#fff' if is_c else '#23372f'
        boxes.append(f'<rect x="{x}" y="20" width="56" height="36" rx="6" fill="{fill}" stroke="#1e5c4a" stroke-width="1.2"/>')
        boxes.append(f'<text x="{x+28}" y="42" text-anchor="middle" font-size="12" font-weight="{"700" if is_c else "500"}" fill="{fg}">{lb}</text>')
        if not is_c:
            bit_idx = i if i < 4 else i - 1
            boxes.append(f'<text x="{x+28}" y="70" text-anchor="middle" font-size="10.5" fill="#6b7e75">2b[{bit_idx*2}:{bit_idx*2+1}]</text>')
    flow = '''
    <g font-size="12.5" fill="#23372f">
      <rect x="20" y="92" width="190" height="44" rx="8" fill="#eef6f1" stroke="#1e5c4a"/>
      <text x="115" y="111" text-anchor="middle" font-weight="700">16-bit 方向码 code[p][d]</text>
      <text x="115" y="128" text-anchor="middle" font-size="11" fill="#4f665c">8 个邻居 × 2 bit = 65,536 种</text>

      <text x="225" y="118" font-size="16" fill="#1e5c4a">→</text>

      <rect x="246" y="92" width="165" height="44" rx="8" fill="#eef6f1" stroke="#1e5c4a"/>
      <text x="328" y="111" text-anchor="middle" font-weight="700">lut[s][code] 查表</text>
      <text x="328" y="128" text-anchor="middle" font-size="11" fill="#4f665c">单方向 0..10 共 11 档</text>

      <text x="426" y="118" font-size="16" fill="#1e5c4a">→</text>

      <rect x="446" y="92" width="234" height="44" rx="8" fill="#fdf5e8" stroke="#b97a29"/>
      <text x="563" y="111" text-anchor="middle" font-weight="700" fill="#7c4e12">pat[id[s][p]] 四向合成表</text>
      <text x="563" y="128" text-anchor="middle" font-size="11" fill="#7c4e12">11⁴ = 14,641 项 · 预存棋形+策略投影</text>
    </g>'''
    return f'<svg viewBox="0 0 700 152" class="diagram" role="img" aria-label="9格窗口与两级查表结构">{"".join(boxes)}{flow}</svg>'


def load_v3_metrics():
    p = ROOT / 'training/runs/forge-v2/v3_final/metrics.json'
    return json.loads(p.read_text()) if p.exists() else {}


def build():
    lines = CPP_PATH.read_text().splitlines()
    m = load_v3_metrics()
    n_samples = m.get('total_samples', 78125)
    vmse = m.get('value', {}).get('mse', 0.1132)
    b_top8 = m.get('policy', {}).get('black', {}).get('top8', 0.858)
    w_top8 = m.get('policy', {}).get('white', {}).get('top8', 0.851)
    size_kb = CPP_PATH.stat().st_size / 1024.0

    html = f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Forge v3 算法与逐行源码详解</title>
<style>
:root {{
  --bg:#f7f5ef; --card:#ffffff; --ink:#1d2b25; --muted:#566960;
  --accent:#1e5c4a; --accent-soft:#e9f4ee; --amber:#b97a29; --amber-soft:#fdf5e8;
  --border:#dde5df; --code-bg:#18221e; --code-fg:#e6efe9;
}}
* {{ box-sizing:border-box; }}
body {{
  margin:0; background:var(--bg); color:var(--ink);
  font:15.5px/1.72 "PingFang SC","Hiragino Sans GB","Microsoft YaHei",system-ui,sans-serif;
}}
.layout {{ max-width:1180px; margin:0 auto; display:grid; grid-template-columns:220px minmax(0,1fr); gap:28px; padding:28px 20px 64px; }}
aside {{ position:sticky; top:20px; align-self:start; background:var(--card); border:1px solid var(--border); border-radius:14px; padding:16px 14px; }}
aside h4 {{ margin:0 0 10px; font-size:13px; letter-spacing:.08em; color:var(--muted); text-transform:uppercase; }}
aside a {{ display:block; padding:6px 10px; margin:2px 0; border-radius:8px; color:var(--ink); text-decoration:none; font-size:13.5px; }}
aside a:hover {{ background:var(--accent-soft); color:var(--accent); }}
aside .sep {{ border-top:1px solid var(--border); margin:10px 0; }}
main {{ min-width:0; }}
.hero {{
  background:linear-gradient(135deg,#194c3d 0%,#266c57 100%); color:#fff;
  border-radius:18px; padding:28px 30px; margin-bottom:24px;
}}
.hero .kicker {{ font-size:12px; letter-spacing:.12em; opacity:.85; text-transform:uppercase; }}
.hero h1 {{ margin:8px 0 10px; font-size:28px; line-height:1.25; }}
.hero p {{ margin:0; opacity:.92; max-width:740px; }}
.kpis {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px; margin-top:20px; }}
.kpi {{ background:rgba(255,255,255,.12); border:1px solid rgba(255,255,255,.18); border-radius:12px; padding:12px 14px; }}
.kpi span {{ display:block; font-size:12px; opacity:.82; }}
.kpi b {{ font-size:20px; letter-spacing:-.01em; }}
section.card {{
  background:var(--card); border:1px solid var(--border); border-radius:16px;
  padding:24px 26px; margin-bottom:22px;
}}
section.card h2 {{ margin:0 0 8px; font-size:21px; color:#153d31; display:flex; align-items:center; gap:10px; }}
.tag {{ font-size:12px; background:var(--accent-soft); color:var(--accent); padding:2px 9px; border-radius:999px; font-weight:600; }}
.tag.amber {{ background:var(--amber-soft); color:#8d5915; }}
h3 {{ margin:18px 0 8px; font-size:16.5px; color:#1e4a3d; }}
p {{ margin:8px 0; }}
ul,ol {{ margin:8px 0; padding-left:22px; }}
li {{ margin:4px 0; }}
.callout {{ background:var(--accent-soft); border-left:4px solid var(--accent); border-radius:8px; padding:12px 15px; margin:14px 0; font-size:14.5px; }}
.callout.warn {{ background:var(--amber-soft); border-left-color:var(--amber); }}
.diagram {{ width:100%; height:auto; display:block; margin:14px 0; background:#fbfaf6; border:1px solid var(--border); border-radius:12px; padding:8px; }}
.code-box {{ margin:14px 0; border-radius:12px; overflow:hidden; border:1px solid #2a3933; background:var(--code-bg); }}
.code-head {{ display:flex; justify-content:space-between; padding:8px 14px; background:#22302b; color:#b8cfc4; font-size:12.5px; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; }}
.code-box pre {{ margin:0; padding:12px 14px; overflow-x:auto; color:var(--code-fg); font:12.5px/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; }}
.code-box .ln {{ display:inline-block; width:34px; color:#6d857b; user-select:none; margin-right:8px; text-align:right; }}
.tw {{ overflow-x:auto; margin:12px 0; }}
table {{ width:100%; border-collapse:collapse; font-size:13.8px; }}
th,td {{ padding:8px 10px; border-bottom:1px solid var(--border); text-align:left; }}
th {{ background:#f2f6f3; color:#1a4135; font-weight:600; }}
tr.hl {{ background:#eef7f2; font-weight:600; }}
.grid2 {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px; margin:12px 0; }}
.mini {{ background:#faf9f5; border:1px solid var(--border); border-radius:10px; padding:12px 14px; font-size:14px; }}
.mini h4 {{ margin:0 0 6px; color:#1a4739; font-size:14.5px; }}
code {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:0.9em; background:#edf3ef; padding:1px 5px; border-radius:4px; color:#184a3b; }}
.code-box code {{ background:none; padding:0; color:inherit; }}
@media(max-width:900px) {{
  .layout {{ grid-template-columns:1fr; }}
  aside {{ position:static; }}
  .kpis,.grid2 {{ grid-template-columns:repeat(2,minmax(0,1fr)); }}
}}
</style>
</head>
<body>
<div class="layout">
  <aside>
    <h4>目录导航</h4>
    <a href="#overview">0. 总体架构与预算</a>
    <a href="#pattern">1. 增量棋形与两级查表</a>
    <a href="#value">2. 116 维价值网络</a>
    <a href="#policy">3. 44+8 策略残差网</a>
    <a href="#vct">4. 即时战术与 VCT 算杀</a>
    <a href="#pvs">5. PVS、2-way TT 与时钟</a>
    <a href="#training">6. 训练演进与消融实证</a>
    <div class="sep"></div>
    <h4>相关文档</h4>
    <a href="../submission/forgeV3.cpp">submission/forgeV3.cpp ↗</a>
    <a href="五子棋版本详解.html">全版本对照与棋谱回放 ↗</a>
  </aside>

  <main>
    <header class="hero" id="overview">
      <div class="kicker">12×12 FREESTYLE GOMOKU ENGINE · C++17 SINGLE-FILE SUBMISSION</div>
      <h1>Forge v3 算法与逐行源码详解</h1>
      <p>独立单文件 <code>submission/forgeV3.cpp</code>（{size_kb:.1f} KB，无外部文件、无万能头、<code>-Wall -Wextra</code> 零警告）。融合了<strong>增量 9 格棋形编码</strong>、<strong>116 维空间/象限/急所双头价值网络</strong>、<strong>44+8 预计算策略残差网</strong>、<strong>AND/OR 连续威胁 VCT</strong> 以及<strong>2-way 深度优先置换表 PVS</strong>。</p>
      <div class="kpis">
        <div class="kpi"><span>战术题正确率</span><b>98 / 98 (100%)</b></div>
        <div class="kpi"><span>三强平衡开局循环赛</span><b>双杀夺冠 (54.2%)</b></div>
        <div class="kpi"><span>课程协议 vs 原版</span><b>1 胜 1 和 0 负</b></div>
        <div class="kpi"><span>单文件体积 / 样本</span><b>{size_kb:.1f} KB · {n_samples:,}</b></div>
      </div>
    </header>

    <section class="card">
      <h2>0. 总体架构与单步决策流水线 <span class="tag">L560–L653</span></h2>
      <p>收到课程协议的 <code>TURN</code> 指令后，<code>solve()</code> 先按 81 秒整局预算计算本手时间上限（1–1,450 ms），随后交由 <code>choose(s, ms)</code> 按五级漏斗决策：</p>
      {svg_pipeline()}
      <div class="callout"><b>为什么 v3 彻底移除了原版中的短时 PUCT？</b> 消融实验表明，在 40 ms 限时下原版 PUCT 占用 12% 预算却不与 PVS 共享置换表；将其移除并把 VCT 收紧为 10% / 5% / 10%，将约 75% 时间交还给主力 PVS 后，固定权重不变即可把平衡开局对原版得分率从 47.9% 拉升至 <b>63.5%</b>，代码还精简了近百行。</div>
    </section>

    <section class="card" id="pattern">
      <h2>1. 增量棋形编码与两级查表 <span class="tag">L73–L192</span></h2>
      <p>搜索速度的根基在于<strong>落子不扫全盘</strong>。Forge v3 把棋形识别拆成“方向窗口 → 16-bit 码 → 单向 11 档 → 四向 11 进制合成表”两级 O(1) 查表：</p>
      {svg_window_lut()}
      <div class="grid2">
        <div class="mini">
          <h4>静态预计算 <code>init()</code></h4>
          <p>遍历全部 65,536 种 16-bit 方向码填入 <code>lut[s][code]</code>；再枚举 $11^4=14,641$ 种四方向组合存入 <code>pat[k]</code>，提前算好 <code>tier</code>（战术等级 0..6）、<code>grp</code>（价值组 0..13）、<code>near</code>（四向是否有子）以及策略网络前 36 维的线性分与 8 维残差投影。</p>
        </div>
        <div class="mini">
          <h4>增量落子 <code>change(p, s)</code></h4>
          <p>每次落子或回溯只需更新 <code>hkey</code>（Zobrist 哈希）、<code>stones</code>，并沿着预建的邻接表 <code>aff[p]</code>（最多 32 个空点）异或修改 2 bit 方向码并增量更新 <code>id[1][q]</code> 与 <code>id[2][q]</code>。配合 RAII 结构 <code>Play</code>，作用域结束自动撤销。</p>
        </div>
      </div>
      {code_block(lines, 165, 192, '增量状态更新 change() 与 RAII 自动回溯 Play')}
    </section>

    <section class="card" id="value">
      <h2>2. 116 维空间/急所双头价值网络 <span class="tag">L194–L273</span></h2>
      <p>原版 Forge 只有 30 维全盘棋形计数，既看不出棋子在天元还是边角，也看不出“一子双用”的攻防重叠点。Forge v3 将叶节点特征升级为 <b>116 维</b>，并保持 100% D4 旋转/镜像对称不变：</p>
      {svg_board_rings()}
      <div class="tw">
        <table>
          <thead><tr><th>维度区间</th><th>维数</th><th>特征内容</th><th>设计动机</th></tr></thead>
          <tbody>
            <tr><td><code>0..38</code> / <code>39..77</code></td><td>39 + 39</td><td>己方 / 敌方 13 种棋形在 3 个空间圈层的计数</td><td>区分天元核心活二与边角废活二</td></tr>
            <tr><td><code>78..93</code></td><td>16</td><td>攻防重叠矩阵 <code>4×4</code>（按棋形粗档交叉）</td><td>精准捕捉攻守兼备的“一子双用”点</td></tr>
            <tr><td><code>94..99</code></td><td>6</td><td>己方 / 敌方在 3 个圈层的已落子数</td><td>感知中腹阵地与先手厚势</td></tr>
            <tr><td><code>100..107</code></td><td>8</td><td>中心度加权、威胁中心度加权、盘面进度、行棋方、活跃点比</td><td>提供全局局势阶段与中心控制力</td></tr>
            <tr><td><code>108..111</code></td><td>4</td><td>己/敌四象限活跃点 <code>max</code> 与 <code>max−min</code></td><td>识别局部火力集中（以多打少）</td></tr>
            <tr><td><code>112..115</code></td><td>4</td><td>己方最强点、敌方最强点、攻防叠加急所 Max-Pooling、强威胁差</td><td>弥补全局求和忽略局部急所的盲区</td></tr>
          </tbody>
        </table>
      </div>
      <p>工程优化方面：前 100 维离散计数通过预计算表 <code>lg[]</code> 做 <code>log1p</code> 压缩（运行期零 <code>logf</code> 调用），同时用 <code>nz[]</code> 记录非零桶索引，矩阵乘法只遍历非零项；网络结构选用经过速度-精度消融验证的甜点容量 <b><code>116 → 32 → 16 → 2</code></b>（最后一层按行棋方分黑白双输出头，经 <code>tanhf</code> 映射至 $[-1,1]$）。</p>
      {code_block(lines, 194, 273, '叶节点稀疏特征提取与双头价值前向推理 evaluate()')}
    </section>

    <section class="card" id="policy">
      <h2>3. 44+8 预计算策略残差网络 <span class="tag">L275–L318</span></h2>
      <p>策略网络 <code>policy(s, p)</code> 负责在每个搜索节点对所有候选空点打分排序。输入共 44 维（己方 18 维棋形 + 敌方 18 维棋形 + 8 维位置与攻防交互特征），输出为“线性直连 + 8 维 ReLU 残差”：</p>
      <ul>
        <li><b>离线折算提速</b>：前 36 维单方特征的线性得分和 8 维隐层投影全部在 <code>init()</code> 中预计算进 <code>pat[k].pr</code> 与 <code>pat[k].proj</code>，运行期直接 O(1) 查表相加。</li>
        <li><b>零分支快速路径</b>：全盘约 85% 的空点不同时具备双方棋形，仅当 <code>a.grp && b.grp</code> 成立时才进入 6 项攻防交互特征分支，数学上 100% 等价且大幅降低分支预测失败。</li>
        <li><b>教师命中率</b>：在 7.8 万纯强教师数据集上，黑棋 Top-8 命中率 <b>{b_top8:.1%}</b>，白棋 Top-8 命中率 <b>{w_top8:.1%}</b>（验证集价值 MSE <b>{vmse:.4f}</b>）。</li>
      </ul>
      {code_block(lines, 275, 318, '预计算投影 + 零分支攻防交互的策略打分 policy()')}
    </section>

    <section class="card" id="vct">
      <h2>4. 即时战术与 AND/OR 连续威胁算杀 <span class="tag amber">L320–L461</span></h2>
      <p>神经网络估值擅长判断中盘大势，但五子棋的胜负常常系于连续 7–15 手的强制杀棋。Forge v3 用三个紧密配合的组件保障战术 0 漏算（98 道战术题 98/98 满分）：</p>
      <ul>
        <li><b><code>Danger</code>（L320–L342）</b>：一次扫盘识别直接成五（<code>tier==6</code>）、对手冲四必挡数量（<code>blks</code>）以及一步双杀点（<code>tier==5</code>）。</li>
        <li><b><code>defenses()</code>（L344–L363）</b>：对手单冲四时强制唯一应手；对手出现双赢点威胁时，精确构造合法防守集合——双杀枢纽 + 落子后所有成五端点 + 己方所有反冲四先手点。</li>
        <li><b><code>vct(s, dep)</code>（L410–L461）</b>：带 <code>proofs[1&lt;&lt;18]</code> 证明置换表的 AND/OR 搜索。攻方（OR 节点）按 <code>policy</code> 排序取前 12 个威胁点，只需任选一手成立；守方（AND 节点）遍历全部合法防点，必须所有应对皆被续杀才算证明成功。</li>
      </ul>
      {code_block(lines, 410, 461, '带证明置换表的 AND/OR 连续威胁算杀 vct()')}
    </section>

    <section class="card" id="pvs">
      <h2>5. 迭代加深 PVS、2-way 置换表与时间管理 <span class="tag">L463–L653</span></h2>
      <p>约 75% 的思考时间集中在 <code>pvs()</code> 迭代加深主搜索中，围绕“更高有效深度 + 更准排序”做了五项无损优化：</p>
      <ol>
        <li><b>2-way 置换表（<code>cache[1&lt;&lt;19][2]</code>）</b>：0 号槽采用深度优先策略（仅新深度 ≥ 旧深度或同 key 时覆盖），保护宝贵的高层精确结果；1 号槽总是替换存最近访问局面，总内存不变而命中率显著提升。</li>
        <li><b>死格过滤（<code>near</code> 标记）</b>：在非根、非强制节点（<code>ply &amp;&amp; !forced</code>），直接跳过四方向 4 格内连一颗棋子都没有的纯死格，大幅减少着法生成与 <code>partial_sort</code> 开销。</li>
        <li><b>分层排序与动态限宽</b>：按“TT 最佳着法（+30）+ <code>policy</code> + 历史启发 <code>hist</code> + 根节点 <code>bonus</code>”排序；根节点取前 24，高深节点取 14，低深节点取 10，强制应手不限宽。</li>
        <li><b>零窗口探测、LMR 与强制延伸</b>：非首着先用零窗口 <code>[-alpha-1, -alpha]</code> 探测；排位靠后且无威胁的安静着法减深 1–2 层（LMR）；单冲四必挡不扣减搜索深度，防止地平线效应。</li>
        <li><b>整局时钟 <code>solve()</code></b>：总预算 81,000 ms，按剩余手数 <code>(M-stones+1)/2</code> 动态分配单步上限（1–1,450 ms），超时立即中止并保留上一层完整迭代的 <code>ans</code>。</li>
      </ol>
      {code_block(lines, 463, 550, '2-way 深度优先置换表与主变搜索 pvs()')}
      {code_block(lines, 560, 653, '五级决策总控 choose() 与整局时间管理 solve()')}
    </section>

    <section class="card" id="training">
      <h2>6. 训练演进与消融实证</h2>
      <p>所有新版本均在与训练集严格隔离的同一套 96 盘测试集（24 普通 + 24 平衡，各换色 48 盘，40 ms 限时，Rapfi 6 万节点）及完整 81 秒课程协议下同台实测：</p>
      <div class="tw">
        <table>
          <thead><tr><th>版本</th><th>核心变化</th><th>对原版 96 盘</th><th>对原版平衡</th><th>对 Rapfi 96 盘</th><th>对 Rapfi 平衡</th><th>课程 vs 原版</th></tr></thead>
          <tbody>
            <tr><td>原版 Forge</td><td>30→32→16→1 + 原搜索（含 PUCT）</td><td>—</td><td>—</td><td>30.2%</td><td>16.7%</td><td>—</td></tr>
            <tr><td>Policy 8 (上轮 RL)</td><td>原架构 + 4,480 盘 MC 自弈</td><td>53.6%</td><td>53.1%</td><td>31.8%</td><td>19.8%</td><td>0 / 0 / 2</td></tr>
            <tr><td>v2 · r1_fast</td><td>108 维特征 + 5 万纯教师（零减速）</td><td>50.5%</td><td>47.9%</td><td>35.4%</td><td>26.0%</td><td>—</td></tr>
            <tr><td>s_budget</td><td>r1_fast + 2-way TT + 去 PUCT + VCT 10/5/10</td><td><b>59.4%</b></td><td><b>63.5%</b></td><td>35.4%</td><td>27.1%</td><td>0 / 2 / 0</td></tr>
            <tr><td>v3_32</td><td>116 维特征 + 7.4 万纯 24k 样本 + s_budget</td><td>54.2%</td><td>56.2%</td><td><b>36.5%</b></td><td><b>28.1%</b></td><td>0 / 0 / 2</td></tr>
            <tr class="hl"><td>v3_final（推荐提交）</td><td>116 维 + 7.8 万纯 30k DAgger + 零损提速</td><td>51.6%</td><td>54.2%（白 8/9/7）</td><td>34.9%</td><td>25.0%</td><td><b>1 / 1 / 0（执白胜）</b></td></tr>
          </tbody>
        </table>
      </div>
      <div class="callout warn"><b>关键实验教训</b>：1）<b>速度-精度甜点</b>：<code>64→32</code> 与 <code>48→24</code> 虽然离线 MSE 更低，但 40 ms 下掉层导致实战变弱，<code>32→16→2</code> 是最佳平衡点；2）<b>纯强教师 vs 终局噪声</b>：在 DAgger 样本中混入 12% 终局胜负会拉高 MSE，改为 100% 纯 24k–30k 节点 Rapfi 标注后棋力显著跃升；3）<b>五子棋慎用有损剪枝</b>：RFP/Futility 虽增加 +1 层深度，却因漏掉安静防点使平衡组对 Rapfi 从 27.1% 跌至 19.8%，因此最终版严格保持无损搜索。</div>
    </section>
  </main>
</div>
</body>
</html>
'''
    OUT_HTML.write_text(html)
    print(f'Wrote {OUT_HTML.name} ({len(html)} bytes)')


if __name__ == '__main__':
    build()
