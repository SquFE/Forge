"""Generate updated ForgeV3视频讲稿.pdf aligned with ForgeV3讲解演示.html and the 4-point course video rubric."""
from html import escape
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CPP_PATH = ROOT / 'submission/forgeV3.cpp'
OUT_PDF = ROOT / 'docs' / 'ForgeV3视频讲稿.pdf'
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'


def snippet(lines, ranges, title):
    out = []
    for idx, (s, e) in enumerate(ranges):
        if idx > 0:
            out.append('<span class="ln">...</span><span class="dim">// ...</span>')
        for ln in range(s, e + 1):
            txt = lines[ln - 1].replace('\t', '  ')
            out.append(f'<span class="ln">{ln:>3}</span>{escape(txt)}')
    return f'<div class="code"><div class="chead">{escape(title)}</div><pre>' + '\n'.join(out) + '</pre></div>'


def build_pdf():
    lines = CPP_PATH.read_text().splitlines()

    html = f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>Forge v3 5分钟项目讲解视频讲稿</title>
<style>
@page {{ size: A4; margin: 11mm 13mm 11mm 13mm; }}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; color: #1b2a24; background: #fff;
  font: 10pt/1.60 "PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
}}
.header {{
  background: linear-gradient(135deg,#184a3b,#266b56); color: #fff;
  padding: 12px 18px; border-radius: 10px; margin-bottom: 10px;
}}
.header .sub {{ font-size: 8pt; letter-spacing: .09em; opacity: .85; text-transform: uppercase; }}
.header h1 {{ margin: 3px 0 4px; font-size: 16pt; line-height: 1.22; }}
.header p {{ margin: 0; font-size: 9pt; opacity: .92; }}

.timeline {{
  width: 100%; border-collapse: collapse; font-size: 8.6pt; margin-bottom: 10px;
}}
.timeline th, .timeline td {{ border: 1px solid #d6e1da; padding: 4px 7px; text-align: left; }}
.timeline th {{ background: #edf5f0; color: #164437; font-weight: 700; }}
.timeline td.tm {{ font-weight: 700; color: #1e5c4a; white-space: nowrap; }}

.sec {{
  border: 1px solid #d9e3dd; border-radius: 9px; padding: 10px 13px;
  margin-bottom: 9px; break-inside: avoid;
}}
.sec-head {{
  display: flex; justify-content: space-between; align-items: center;
  border-bottom: 1px solid #e5ede8; padding-bottom: 4px; margin-bottom: 6px;
}}
.sec-head h2 {{ margin: 0; font-size: 11.4pt; color: #143f32; }}
.badge {{
  font-size: 8.2pt; font-weight: 700; color: #fff; background: #1e5c4a;
  padding: 2px 8px; border-radius: 999px;
}}
.badge.amber {{ background: #b87826; }}
.cue {{
  background: #fdf6e9; border-left: 3.5px solid #c2802c; border-radius: 5px;
  padding: 4px 9px; margin-bottom: 6px; font-size: 8.7pt; color: #6e4612;
}}
.cue b {{ color: #543308; }}
.script p {{ margin: 4px 0; text-align: justify; }}
.script strong {{ color: #14493a; }}
.script code {{
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 8.8pt;
  background: #edf4f0; padding: 0 3px; border-radius: 3px; color: #17493a;
}}
.code {{
  margin-top: 6px; border-radius: 6px; overflow: hidden;
  border: 1px solid #2b3b34; background: #18221e; color: #e6efe9;
}}
.chead {{
  background: #23322c; color: #b7cfc3; padding: 3px 9px;
  font: 7.7pt/1.35 ui-monospace, SFMono-Regular, Menlo, monospace;
}}
.code pre {{
  margin: 0; padding: 6px 9px;
  font: 7.2pt/1.33 ui-monospace, SFMono-Regular, Menlo, monospace;
  white-space: pre-wrap; word-break: break-all;
}}
.ln {{ display: inline-block; width: 24px; color: #718a7f; margin-right: 6px; text-align: right; }}
.dim {{ color: #718a7f; }}

.tips {{
  background: #f3f8f5; border: 1px solid #cfe0d6; border-radius: 9px;
  padding: 9px 13px; font-size: 8.9pt; break-inside: avoid;
}}
.tips h3 {{ margin: 0 0 4px; font-size: 10.4pt; color: #164437; }}
.tips ul {{ margin: 3px 0; padding-left: 17px; }}
.tips li {{ margin: 2.5px 0; }}
</style>
</head>
<body>

<div class="header">
  <div class="sub">5-MINUTE CODE WALKTHROUGH · ALIGNED WITH COURSE RUBRIC · ~1,180 字</div>
  <h1>Forge v3 项目讲解视频讲稿（演示页概览 → 源代码精讲）</h1>
  <p>配套画面：前半段用 <b>ForgeV3讲解演示.html</b>，后半段切 <b>submission/forgeV3.cpp</b>（不讲规则背景，直切迭代、效率与代码）</p>
</div>

<table class="timeline">
  <thead><tr><th>时间轴</th><th>讲解阶段</th><th>画面位置</th><th>对应课程评分要点</th></tr></thead>
  <tbody>
    <tr><td class="tm">0:00 – 1:15</td><td>迭代过程、踩坑与胜率归因</td><td><code>ForgeV3讲解演示.html</code> #s1</td><td>开发问题、解决方法、迭代优化与败谱归因</td></tr>
    <tr><td class="tm">1:15 – 1:45</td><td>Forge v3 思路与效率总览</td><td><code>ForgeV3讲解演示.html</code> #s2</td><td>五级决策漏斗 + 运行时间/内存/效率亮点</td></tr>
    <tr><td class="tm">1:45 – 2:35</td><td>源码 ① 增量棋形与两级查表</td><td><code>forgeV3.cpp</code> L73–L184</td><td>O(1) 两级查表、≤32 邻点增量更新、RAII 回溯</td></tr>
    <tr><td class="tm">2:35 – 3:30</td><td>源码 ② 价值网与策略残差网</td><td><code>forgeV3.cpp</code> L194–L318</td><td>116 维稀疏前向、离线预投影与零分支快路径</td></tr>
    <tr><td class="tm">3:30 – 4:10</td><td>源码 ③ 即时战术与 VCT 算杀</td><td><code>forgeV3.cpp</code> L320–L461</td><td>解决 OJ 执白组合杀：AND/OR 算杀与防守剪枝</td></tr>
    <tr><td class="tm">4:10 – 5:00</td><td>源码 ④ PVS、2-way TT、时钟与总结</td><td><code>forgeV3.cpp</code> L463–L653</td><td>无损搜索、死格过滤、81s 动态时钟与实测结论</td></tr>
  </tbody>
</table>

<section class="sec">
  <div class="sec-head"><h2>一、迭代优化过程、踩坑复盘与胜率分析</h2><span class="badge amber">0:00 – 1:15 · 约 280 字</span></div>
  <div class="cue"><b>【录屏动作】</b> 打开浏览器全屏显示 <code>ForgeV3讲解演示.html</code> 第一屏（四阶段时间轴 + 三张踩坑卡片 + 柱状图），边指边讲，<strong>不讲五子棋规则背景</strong>。</div>
  <div class="script">
    <p>老师好，下面我直接结合我的迭代过程和源代码，讲解我设计的五子棋引擎 <strong>Forge v3</strong>。</p>
    <p>先看迭代演进和我在开发过程中遇到的三个核心问题。最早的 <strong>OJ #3 提交</strong>是 4 层宽 8 的浅搜加 30 维价值网，本地评测不错，但上 OJ 后收集到的 59 局败谱里，有 <strong>51 局是执白落败</strong>，中位数只下了 27 手——复盘代码后发现根本原因是<strong>浅搜加窄候选截掉了安静防点</strong>，早中盘直接被对手组合杀。</p>
    <p>于是第二阶段我重构了 <strong>Forge v1</strong>，换成了 9 格窗口增量查表、VCT 算杀、40 维线性策略和开局表，98 道战术题做到了全对；但随后跑了 4,480 盘自弈续训，棋力很快触顶。定位原因后发现是<strong>30 维全盘计数看不出空间位置和攻防重叠</strong>。</p>
    <p>第三阶段升级到 <strong>Forge v2 和 v3</strong> 时，我又踩了三个很关键的坑，也做了对应消融：第一，最初把价值网扩成 <code>64→32</code> 并在落子时维护特征，结果拖慢了 VCT、40 ms 下搜索掉了整整 2 层，实战反而变弱；改成叶节点稀疏 <code>32→16→2</code> 后深度追平，平衡开局对 6 万节点 Rapfi 直接从 16.7% 涨到 26% 以上。第二，消融实验发现短时 PUCT 占了 12% 预算却不共享置换表，而 RFP/Futility 有损剪枝容易漏掉安静防点；果断移除 PUCT 和有损剪枝、把 75% 预算还给主力 PVS 后，平衡组对原版暴涨到 63.5%。第三，去掉 DAgger 里的 12% 终局噪声，改用 7.8 万纯高节点强教师样本精馏，最终得到了 <strong>Forge v3</strong>。</p>
  </div>
</section>

<section class="sec">
  <div class="sec-head"><h2>二、Forge v3 整体思路与运行效率亮点</h2><span class="badge amber">1:15 – 1:45 · 约 125 字</span></div>
  <div class="cue"><b>【录屏动作】</b> 向下滚到 <code>ForgeV3讲解演示.html</code> 第二屏（五级漏斗图 + 四张效率卡片），讲完直接切到 <b>VS Code</b> 打开 <code>submission/forgeV3.cpp</code>（或点击页面“跳转到源代码精讲”）。</div>
  <div class="script">
    <p>在看具体代码前，先用一张图概括 <strong>Forge v3</strong> 下一手棋的五级漏斗：先查即时战术（成五、必挡、双杀）；再查 1,301 局面的开局表；接着用 10% 时间尝试主动进攻 VCT，再用 5% 加 10% 探测对手杀棋并拉黑必败候选；最后把剩下的 <strong>75% 预算全部交给主力 PVS 搜索</strong>。</p>
    <p>整个提交版是 <strong>111 KB 单文件</strong>、运行时常驻内存约 24 MiB，效率核心靠四点：两级 O(1) 棋形查表、策略离线预投影、价值网稀疏前向、以及 2-way 置换表加死格过滤。下面我直接切到源代码逐模块讲解。</p>
  </div>
</section>

<section class="sec">
  <div class="sec-head"><h2>三、源码精讲 ①：增量棋形编码与两级 O(1) 查表</h2><span class="badge">1:45 – 2:35 · 约 205 字</span></div>
  <div class="cue"><b>【录屏动作】</b> 切到 <code>submission/forgeV3.cpp</code>，跳到 <b>L73</b>（<code>classify</code>）→ <b>L115–L131</b>（<code>init</code>）→ <b>L165–L184</b>（<code>change</code> 与 <code>Play</code>）。</div>
  <div class="script">
    <p>首先看决定搜索速度上限的棋形模块。如果每次落子都扫全盘找活三冲四，速度根本扛不住。看 <code>classify()</code>：每个空点在四个方向上左右各看 4 格，8 个邻居各占 2 bit（空、黑、白、边界），正好是一个 16-bit 整数。启动时 <code>init()</code> 把全部 65,536 种单向状态一次性算好存进 <code>lut</code> 查表，分成 0 到 10 共 11 个档位。</p>
    <p>接着，把四个方向的档位按 11 进制合并成编号 <code>id[s][p]</code>，一共 11⁴ = 14,641 种组合，全部预存进 <code>pat</code> 表里——不仅提前算好双活三、四三、死格标记 <code>near</code>，还顺便把策略网络前 36 维的权重投影提前算好了。</p>
    <p>落子时看 <code>change()</code>：利用异或，落子和撤销是同一个函数，每次只顺着邻接表 <code>aff[p]</code> 更新受影响的最多 32 个空点和 Zobrist 哈希 <code>hkey</code>，再套一层 RAII 结构体 <code>Play</code> 自动回溯，既快又零回溯 bug。</p>
  </div>
  {snippet(lines, [(115, 131), (165, 184)], 'L115–L131（11进制棋形表与策略预投影）& L165–L184（增量 change 与 RAII Play）')}
</section>

<section class="sec">
  <div class="sec-head"><h2>四、源码精讲 ②：116 维稀疏价值网与 44+8 预计算策略网</h2><span class="badge">2:35 – 3:30 · 约 225 字</span></div>
  <div class="cue"><b>【录屏动作】</b> 跳到 <b>L194–L273</b>（<code>evaluate</code>），重点指 <code>nz[]</code> 非零桶、<code>lg[]</code> 查表和 <code>tail[16]</code>；再滚到 <b>L275–L318</b>（<code>policy</code>）指 <code>a.grp &amp;&amp; b.grp</code>。</div>
  <div class="script">
    <p>搜到叶节点后由 <code>evaluate()</code> 打分。为了弥补原版 30 维特征看不出空间位置和攻防重叠的短板，v3 构造了 <strong>116 维对称不变特征</strong>：前 78 维按内核、中腹、外圈三个空间圈层分别统计双方棋形；中间 16 维是 4×4 攻防重叠矩阵，专门识别“一子双用”点；后面 <code>tail[16]</code> 加入了三圈已落子、四象限火力集中度，以及全盘最强攻防急所的 Max-Pooling。</p>
    <p>效率优化在这里非常关键：离散计数用 <code>lg[]</code> 查表做 <code>log1p</code> 压缩（避免慢速 <code>logf</code>），并用 <code>nz[]</code> 只遍历非零桶（平均仅 20 项），再过 <code>116→32→16→2</code> 分黑白双头输出，分别校准先手黑和后手白。</p>
    <p>再看排序函数 <code>policy()</code>：44 维线性加 8 维 ReLU 残差。前 36 维直接 O(1) 查 <code>pat</code> 表里的 <code>pr</code> 和 <code>proj</code>；而且棋盘约 85% 的空点不同时满足 <code>a.grp &amp;&amp; b.grp</code>，直接跳过后面 6 个交互分支，几乎不增加排序开销。</p>
  </div>
  {snippet(lines, [(232, 250), (275, 290)], 'L232–L250（nz[] 稀疏前向与高阶特征）& L275–L290（预计算策略与攻防快路径）')}
</section>

<section class="sec">
  <div class="sec-head"><h2>五、源码精讲 ③：即时战术与 VCT 连续威胁算杀</h2><span class="badge">3:30 – 4:10 · 约 165 字</span></div>
  <div class="cue"><b>【录屏动作】</b> 跳到 <b>L320–L363</b>（<code>Danger</code> / <code>defenses</code>）→ <b>L410–L461</b>（<code>vct</code>），指 <code>proofs</code> 证明表与攻守两层循环。</div>
  <div class="script">
    <p>为了彻底解决之前 OJ 执白被早中盘组合杀的问题，这里实现了即时战术和 VCT 算杀。</p>
    <p><code>Danger</code> 扫一遍空点即可判定成五、必挡和一步双杀；<code>defenses()</code> 在对手出现双杀威胁时，精准保留双杀枢纽、成五端点和己方所有反冲四先手点，把防守分支瞬间压小。</p>
    <p><code>vct()</code> 是带证明置换表 <code>proofs</code> 的 AND/OR 搜索：攻方只挑有威胁的点按 <code>policy</code> 取前 12 个（OR 节点，任选一手成立即可）；落子后枚举守方全部合法防点（AND 节点），必须证明<strong>守方每一种应手下攻方都能继续算杀</strong>才算成功，同时复用于防守排查。</p>
  </div>
  {snippet(lines, [(410, 421), (432, 457)], 'L410–L421 & L432–L457（proofs 证明表复用与 AND/OR 连续威胁算杀）')}
</section>

<section class="sec">
  <div class="sec-head"><h2>六、源码精讲 ④：2-way TT、PVS 主搜索、时钟与总结</h2><span class="badge">4:10 – 5:00 · 约 210 字</span></div>
  <div class="cue"><b>【录屏动作】</b> 跳到 <b>L463–L550</b>（<code>pvs</code>）指 2-way <code>cache</code> 与 <code>near</code> 死格过滤 → <b>L584–L653</b>（<code>choose</code> 与 <code>solve</code>）指预算比例与 81s 动态时钟。</div>
  <div class="script">
    <p>最后看主搜索 <code>pvs()</code> 和总控 <code>choose()</code>。<code>pvs()</code> 里做了四项无损提速：第一，把置换表改成 <strong>2-way 桶</strong> <code>cache[1&lt;&lt;19][2]</code>，0 号槽深度优先保护高层结果，1 号槽总是替换存最新局面；第二，非强制内部节点用 <code>near</code> 标记直接跳过四方向 4 格内无子的纯死格，候选用“TT 提示 + <code>policy</code> + 历史启发 <code>hist</code>”排序并动态限宽；第三，非首着先用零窗口探测，靠后的安静着法做 LMR 减深，发现好棋再全窗口重搜；第四，单冲四必挡不扣深度，防止地平线效应。</p>
    <p>外层 <code>choose()</code> 把 10% 时间给进攻 VCT、5% 探测对手威胁、10% 筛查拉黑必败点，剩下 75% 全部交给迭代加深 PVS；<code>solve()</code> 按 81 秒整局安全预算除以剩余手数动态分配单手 1–1,450 ms，超时保留上一层完整结果。</p>
    <p>实测下来，Forge v3 在 98 道战术题上 <strong>98/98 全对</strong>，96 盘独立换色测试对 6 万节点 Rapfi 最高达到 <strong>36.5%</strong>（平衡开局 28.1%，比原版提升 11.4 个百分点），在完整 81 秒课程协议下也首次实现执白击败初版 Forge。以上就是我的全部讲解，谢谢老师！</p>
  </div>
  {snippet(lines, [(463, 479), (500, 513), (624, 632), (644, 653)], 'L463–L479（2-way TT）& L500–L513（死格过滤）& L624–L653（迭代加深与 81s 时钟）')}
</section>

<div class="tips">
  <h3>录屏检查清单（对照老师 4 条要求）</h3>
  <ul>
    <li><b>不讲规则、不用 PPT</b>：全程只用 <code>ForgeV3讲解演示.html</code>（1分45秒）+ <code>submission/forgeV3.cpp</code>（3分15秒），干净专业。</li>
    <li><b>VS Code 快捷跳行</b>：提前打开 <code>submission/forgeV3.cpp</code>，用 <code>Ctrl+G</code> 依次跳 <code>73 → 115 → 165 → 194 → 275 → 320 → 410 → 463 → 584 → 644</code>。</li>
    <li><b>时间把控</b>：全稿约 1,210 字，正常语速（230–245 字/分钟）加切屏停顿正好 <b>5 分 00 秒</b>；若略快，可在 <code>change()</code> 和 <code>evaluate()</code> 处稍慢一拍指给老师看具体变量。</li>
  </ul>
</div>

</body>
</html>
'''

    with tempfile.TemporaryDirectory() as tmp:
        tmp_html = Path(tmp) / 'script.html'
        tmp_html.write_text(html)
        subprocess.run([
            CHROME,
            '--headless=new',
            '--disable-gpu',
            '--no-sandbox',
            '--no-pdf-header-footer',
            f'--print-to-pdf={OUT_PDF}',
            tmp_html.as_uri(),
        ], check=True)
    print(f'Wrote {OUT_PDF.name} ({OUT_PDF.stat().st_size} bytes)')


if __name__ == '__main__':
    build_pdf()
