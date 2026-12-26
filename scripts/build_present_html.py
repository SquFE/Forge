"""Generate ForgeV3讲解演示.html: a clean, 16:9-friendly recording companion covering
(1) iteration & problem-solving history, (2) Forge v3 core design & efficiency highlights,
and (3) interactive jump-to-source code walkthrough for submission/forgeV3.cpp.
"""
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CPP_PATH = ROOT / 'submission/forgeV3.cpp'
OUT_HTML = ROOT / 'docs' / 'ForgeV3讲解演示.html'


def code_lines(lines, ranges):
    out = []
    for idx, (s, e) in enumerate(ranges):
        if idx > 0:
            out.append('<span class="ln">...</span><span class="dim">// ......</span>')
        for ln in range(s, e + 1):
            t = lines[ln - 1].replace('\t', '    ')
            out.append(f'<span class="ln">{ln:>3}</span>{escape(t)}')
    return '\n'.join(out)


def build():
    lines = CPP_PATH.read_text().splitlines()

    code_tabs = [
        ('m1', '① 增量棋形与两级查表', 'L73–L184 · classify / init / change / Play',
         '每个空点 4 方向 9 格窗口压成 16-bit 查 lut(65536)，再按 11 进制合成查 pat(14641)；落子 change() 只异或更新受影响的最多 32 个邻点，RAII 结构 Play 自动回溯。',
         code_lines(lines, [(115, 131), (165, 184)])),
        ('m2', '② 116 维稀疏价值网', 'L194–L273 · evaluate()',
         '116 维特征 = 三圈层棋形(78) + 攻防重叠矩阵(16) + 三圈已落子(6) + 中心/进度(8) + 四象限集中度(4) + 急所 Max-Pooling(4)。用 nz[] 只遍历非零桶、lg[] 查表算 log1p，经 116→32→16→2 分黑白双头输出。',
         code_lines(lines, [(194, 212), (225, 250), (259, 273)])),
        ('m3', '③ 44+8 预计算策略网', 'L275–L318 · policy()',
         '44 维线性直连 + 8 维 ReLU 残差。前 36 维单方特征在 init() 预先折算进 pat[k].pr 与 pat[k].proj，运行期 O(1) 查表；仅当 a.grp && b.grp（攻防重叠，约占 15% 空点）才算后 6 项交互分支。',
         code_lines(lines, [(275, 318)])),
        ('m4', '④ 即时战术与 VCT 算杀', 'L320–L461 · Danger / defenses / vct()',
         'Danger 一次扫盘识别成五/必挡/双杀；defenses() 面对双杀只保留枢纽、成五端点与反冲四；vct() 是带 proofs 证明表的 AND/OR 搜索：攻方任选一手(OR)，守方必须所有应手皆败(AND)。',
         code_lines(lines, [(410, 421), (432, 460)])),
        ('m5', '⑤ 2-way TT、PVS 与时钟', 'L463–L653 · pvs / choose / solve',
         'cache[1<<19][2] 槽 0 深度优先、槽 1 总是替换；非强制节点用 near 跳过纯死格；choose() 按 10%进攻VCT + 5%探测 + 10%筛查 + 75%主力PVS 分配预算；solve() 按 81s 整局安全预算动态控时。',
         code_lines(lines, [(463, 487), (500, 513), (584, 601), (624, 653)])),
    ]

    tab_btns = ''.join(
        f'<button class="ctab{" on" if i == 0 else ""}" data-id="{cid}">{title}</button>'
        for i, (cid, title, _, _, _) in enumerate(code_tabs)
    )
    tab_panels = ''.join(
        f'''<div class="cpanel{" on" if i == 0 else ""}" id="{cid}">
          <div class="cmeta"><strong>{loc}</strong><span>{note}</span></div>
          <pre><code>{code}</code></pre>
        </div>'''
        for i, (cid, _, loc, note, code) in enumerate(code_tabs)
    )

    html = f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Forge v3 项目讲解演示</title>
<style>
:root {{
  --bg:#f6f4ee; --card:#ffffff; --ink:#1b2923; --muted:#566860;
  --g:#1e5c4a; --g-soft:#e8f3ed; --amber:#b87826; --amber-soft:#fdf5e7;
  --red:#a64438; --border:#dce4de;
}}
* {{ box-sizing:border-box; }}
body {{
  margin:0; background:var(--bg); color:var(--ink);
  font:15.5px/1.68 "PingFang SC","Hiragino Sans GB","Microsoft YaHei",system-ui,sans-serif;
}}
.topbar {{
  position:sticky; top:0; z-index:20;
  background:rgba(24,74,59,.96); backdrop-filter:blur(8px); color:#fff;
  padding:10px 24px; display:flex; align-items:center; justify-content:space-between; gap:16px;
}}
.topbar .brand {{ font-weight:700; font-size:15.5px; letter-spacing:.02em; }}
.topbar nav {{ display:flex; gap:10px; flex-wrap:wrap; }}
.topbar nav a {{
  color:#d9f0e5; text-decoration:none; font-size:13.5px; padding:4px 10px; border-radius:999px;
}}
.topbar nav a:hover, .topbar nav a.cta {{ background:rgba(255,255,255,.16); color:#fff; }}
.topbar nav a.cta {{ font-weight:700; border:1px solid rgba(255,255,255,.35); }}

.wrap {{ max-width:1160px; margin:0 auto; padding:22px 22px 60px; }}
section.stage {{
  background:var(--card); border:1px solid var(--border); border-radius:16px;
  padding:22px 26px; margin-bottom:20px; scroll-margin-top:64px;
}}
.st-head {{ display:flex; justify-content:space-between; align-items:baseline; gap:12px; margin-bottom:14px; border-bottom:1px solid #ebf0ec; padding-bottom:10px; }}
.st-head h2 {{ margin:0; font-size:21px; color:#153f32; }}
.st-head .time {{ font-size:13px; font-weight:700; color:var(--g); background:var(--g-soft); padding:3px 11px; border-radius:999px; }}

/* Stage 1: Evolution Timeline */
.evo {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px; margin:12px 0 18px; }}
.evo-step {{
  background:#faf9f5; border:1px solid var(--border); border-radius:12px; padding:14px 15px; position:relative;
}}
.evo-step.best {{ background:#edf7f2; border-color:var(--g); box-shadow:0 2px 10px rgba(30,92,74,.08); }}
.evo-step .ver {{ font-size:12px; font-weight:700; color:var(--g); letter-spacing:.04em; }}
.evo-step h3 {{ margin:4px 0 6px; font-size:15.5px; }}
.evo-step p {{ margin:0; font-size:13.5px; color:var(--muted); }}
.evo-step .metric {{ margin-top:8px; padding-top:8px; border-top:1px dashed #d6e0d9; font-size:13px; font-weight:600; color:#194b3c; }}

.pits {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; }}
.pit {{ background:var(--amber-soft); border-left:4px solid var(--amber); border-radius:10px; padding:12px 14px; }}
.pit h4 {{ margin:0 0 5px; font-size:14.5px; color:#74480e; }}
.pit p {{ margin:0; font-size:13.5px; color:#5a3d14; }}
.pit b {{ color:#154a3a; }}

/* Score bar comparison */
.bars {{ margin-top:16px; display:grid; gap:8px; }}
.brow {{ display:grid; grid-template-columns:210px 1fr 120px; align-items:center; gap:12px; font-size:13.8px; }}
.btrack {{ height:18px; background:#edf1ee; border-radius:999px; overflow:hidden; }}
.bfill {{ height:100%; border-radius:999px; background:linear-gradient(90deg,#2a7861,#1e5c4a); }}
.bfill.old {{ background:#9eb0a7; }}

/* Stage 2: Funnel & Efficiency */
.funnel {{ display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:10px; margin:12px 0 16px; }}
.fstep {{
  border:1px solid var(--border); border-radius:12px; padding:12px 12px; text-align:center; background:#fafaf7;
}}
.fstep.hi {{ background:var(--g); color:#fff; border-color:var(--g); }}
.fstep .num {{ font-size:11.5px; font-weight:700; opacity:.8; }}
.fstep h4 {{ margin:4px 0; font-size:14.5px; }}
.fstep p {{ margin:0; font-size:12.5px; opacity:.88; }}

.eff {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px; }}
.ecard {{ background:#f3f8f5; border:1px solid #d2e4da; border-radius:12px; padding:12px 14px; }}
.ecard span {{ font-size:12px; color:var(--muted); display:block; }}
.ecard b {{ font-size:17px; color:#154638; display:block; margin:2px 0 4px; }}
.ecard p {{ margin:0; font-size:13px; color:#3d534a; }}

/* Stage 3: Source Code Switcher */
.ctabs {{ display:flex; gap:8px; flex-wrap:wrap; margin-bottom:12px; }}
.ctab {{
  border:1px solid var(--border); background:#f5f7f5; color:var(--ink);
  padding:7px 13px; border-radius:9px; font:600 13.5px/1.2 inherit; cursor:pointer;
}}
.ctab.on {{ background:var(--g); color:#fff; border-color:var(--g); }}
.cpanel {{ display:none; }}
.cpanel.on {{ display:block; }}
.cmeta {{
  display:flex; flex-direction:column; gap:4px; background:#edf5f0;
  border-left:4px solid var(--g); border-radius:8px; padding:10px 14px; margin-bottom:10px; font-size:13.8px;
}}
.cmeta strong {{ color:#154437; font-family:ui-monospace,Menlo,monospace; font-size:13px; }}
.cpanel pre {{
  margin:0; background:#17211d; color:#e6efe9; border-radius:12px; padding:14px 16px;
  overflow-x:auto; font:13px/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
}}
.ln {{ display:inline-block; width:34px; color:#6d857b; margin-right:10px; text-align:right; user-select:none; }}
.dim {{ color:#6d857b; }}

.jump-bar {{
  display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;
  margin-top:14px; padding-top:12px; border-top:1px solid var(--border); font-size:13.5px; color:var(--muted);
}}
.jump-bar a {{ color:var(--g); font-weight:600; text-decoration:none; margin-left:12px; }}

@media(max-width:900px) {{
  .evo,.pits,.funnel,.eff {{ grid-template-columns:1fr 1fr; }}
  .brow {{ grid-template-columns:140px 1fr 90px; }}
}}
@media(max-width:600px) {{
  .evo,.pits,.funnel,.eff {{ grid-template-columns:1fr; }}
}}
</style>
</head>
<body>

<div class="topbar">
  <div class="brand">Forge v3 · 12×12 五子棋项目讲解演示</div>
  <nav>
    <a href="#s1">1. 迭代与踩坑复盘</a>
    <a href="#s2">2. Forge v3 思路与效率</a>
    <a href="#s3" class="cta">3. 跳转到源代码精讲 ↓</a>
    <a href="../submission/forgeV3.cpp">原源码 ↗</a>
    <a href="五子棋版本详解.html">全版本数据 ↗</a>
  </nav>
</div>

<div class="wrap">
  <!-- STAGE 1 -->
  <section class="stage" id="s1">
    <div class="st-head">
      <h2>一、迭代优化过程：遇到的问题与解决方法</h2>
      <span class="time">讲解 0:00 – 1:15</span>
    </div>

    <div class="evo">
      <div class="evo-step">
        <div class="ver">STAGE 1 · 基线与 OJ #3</div>
        <h3>浅搜 4×8 + 30 维 MLP</h3>
        <p>监督训练 V1–V3 后做自弈强化学习（策略迭代第 8 轮），提交 OJ #3。</p>
        <div class="metric">痛点：59 局 OJ 败谱中 51 局执白，中位数 27 手被组合杀，漏防点未进候选。</div>
      </div>
      <div class="evo-step">
        <div class="ver">STAGE 2 · Forge v1</div>
        <h3>9 格查表 + VCT + 线性策略</h3>
        <p>重构为 C++17 增量棋形引擎，加入 AND/OR 算杀 VCT、PUCT 与 1,301 局面开局表。</p>
        <div class="metric">突破：98/98 战术题全对；但 30 维计数看不到空间位置，续训 4,480 盘触顶。</div>
      </div>
      <div class="evo-step">
        <div class="ver">STAGE 3 · Forge v2 &amp; 搜索消融</div>
        <h3>空间/攻防特征 + 去 PUCT</h3>
        <p>升级空间圈层+攻防重叠特征与活跃点残差策略；消融发现 40 ms 下短时 PUCT 拖后腿。</p>
        <div class="metric">突破：改 2-way TT 并把 75% 预算还给 PVS，平衡组对原版暴涨至 63.5%。</div>
      </div>
      <div class="evo-step best">
        <div class="ver">STAGE 4 · Forge v3（最终版）</div>
        <h3>116 维急所 + 7.8 万纯教师</h3>
        <p>新增四象限集中度与急所 Max-Pooling，剔除终局噪声改用纯 24k–30k 节点 DAgger 精馏 + 零损提速。</p>
        <div class="metric">战绩：三强循环赛双杀夺冠（54.2%）；课程协议首次执白击败原版 Forge。</div>
      </div>
    </div>

    <div class="pits">
      <div class="pit">
        <h4>踩坑 1：网络越大反而下得越弱？</h4>
        <p>第一版 v2 用 <code>64→32</code> 大网络并在 <code>change()</code> 里增量维护特征，结果拖慢了 VCT、40 ms 下搜索掉 2 层，实战反而输给原版。<b>解决：</b>保持 <code>change()</code> 零额外开销，改用叶节点稀疏 <code>32→16→2</code>，搜索深度追平原版，平衡组对 Rapfi 直接从 16.7% 飙升到 26%–28.1%。</p>
      </div>
      <div class="pit">
        <h4>踩坑 2：有损剪枝与短时 PUCT 的取舍</h4>
        <p>消融实测：RFP/Futility 虽让深度 +1 层，但五子棋漏掉一步安静防点即满盘皆输，平衡组对 Rapfi 从 27.1% 跌到 19.8%；短时 PUCT 不共享 TT 浪费 12% 时间。<b>解决：</b>移除 PUCT 与有损剪枝，专注无损 2-way 深度优先 TT + 死格过滤。</p>
      </div>
      <div class="pit">
        <h4>踩坑 3：自弈终局噪声导致估值漂移</h4>
        <p>DAgger 中混入 12% 终局胜负（±1）拉高了验证集 MSE（0.104 → 0.118）。<b>解决：</b>用 8 核 24k–30k 节点纯 Rapfi 重新标注全部实战分布（7.8 万纯强教师样本），兼顾实战覆盖与低方差。</p>
      </div>
    </div>

    <div class="bars">
      <div class="brow"><span>原版 Forge · 平衡对 Rapfi</span><div class="btrack"><div class="bfill old" style="width:33.4%"></div></div><strong>16.7% (6/4/38)</strong></div>
      <div class="brow"><span>上轮最强 RL (Policy 8)</span><div class="btrack"><div class="bfill old" style="width:39.6%"></div></div><strong>19.8% (7/5/36)</strong></div>
      <div class="brow"><span>Forge v3 · 终极版（推荐）</span><div class="btrack"><div class="bfill" style="width:50.0%"></div></div><strong>25.0% · 课程执白胜</strong></div>
      <div class="brow"><span>Forge v3 · 32宽版（峰值）</span><div class="btrack"><div class="bfill" style="width:56.2%"></div></div><strong>28.1% (9/9/30)</strong></div>
    </div>
  </section>

  <!-- STAGE 2 -->
  <section class="stage" id="s2">
    <div class="st-head">
      <h2>二、Forge v3 核心思路与运行效率亮点</h2>
      <span class="time">讲解 1:15 – 1:45</span>
    </div>

    <div class="funnel">
      <div class="fstep"><div class="num">STEP 1</div><h4>即时战术</h4><p>Danger 扫盘<br>成五 / 必挡 / 双杀</p></div>
      <div class="fstep"><div class="num">STEP 2</div><h4>开局表</h4><p>前 10 手二分查找<br>1,301 离线深算局面</p></div>
      <div class="fstep"><div class="num">STEP 3 · 10%</div><h4>进攻 VCT</h4><p>AND/OR 连续威胁<br>深度 5→17 主动抢杀</p></div>
      <div class="fstep"><div class="num">STEP 4 · 5%+10%</div><h4>防守筛查</h4><p>探测对手杀棋<br>拉黑必败候选 (ban)</p></div>
      <div class="fstep hi"><div class="num">STEP 5 · ~75%</div><h4>主力 PVS</h4><p>2-way 深度优先 TT<br>死格过滤 + LMR</p></div>
    </div>

    <div class="eff">
      <div class="ecard"><span>算法效率 · 棋形识别</span><b>O(1) 两级查表</b><p>16-bit 窗口查 <code>lut[65536]</code>，四向 11 进制查 <code>pat[14641]</code>，落子仅改 ≤32 邻点。</p></div>
      <div class="ecard"><span>运行时间 · 神经推理</span><b>稀疏前向 + 预投影</b><p>策略前 36 维离线折入 <code>pat</code> 表；价值网仅乘 ~20 个非零桶，零 <code>logf</code> 调用。</p></div>
      <div class="ecard"><span>搜索空间 · 无损加速</span><b>2-way TT + 死格过滤</b><p>双槽保护高层结果；非强制节点跳过四向无子死格，候选数减半且零误剪。</p></div>
      <div class="ecard"><span>体积与内存</span><b>111 KB · ~24 MiB</b><p>纯 C++17 单文件零外部依赖，81 秒安全时钟动态分配单手 1–1,450 ms。</p></div>
    </div>
  </section>

  <!-- STAGE 3 -->
  <section class="stage" id="s3">
    <div class="st-head">
      <h2>三、源代码逐模块精讲（可点击切换，或切至 VS Code 对应行号）</h2>
      <span class="time">讲解 1:45 – 5:00</span>
    </div>

    <div class="ctabs">{tab_btns}</div>
    {tab_panels}

    <div class="jump-bar">
      <span>VS Code 快捷跳行序列（Ctrl+G）：<code>17 → 73 → 165 → 194 → 275 → 320 → 410 → 463 → 560 → 644</code></span>
      <span>
        <a href="../submission/forgeV3.cpp">打开提交源码 ↗</a>
        <a href="../submission/forgeV3_commented.cpp">打开带注释版 ↗</a>
        <a href="ForgeV3详解.html">完整图解版 ↗</a>
      </span>
    </div>
  </section>
</div>

<script>
document.querySelectorAll('.ctab').forEach(btn => {{
  btn.onclick = () => {{
    document.querySelectorAll('.ctab').forEach(b => b.classList.remove('on'));
    document.querySelectorAll('.cpanel').forEach(p => p.classList.remove('on'));
    btn.classList.add('on');
    document.getElementById(btn.dataset.id).classList.add('on');
  }};
}});
</script>
</body>
</html>
'''
    OUT_HTML.write_text(html)
    print(f'Wrote {OUT_HTML.name} ({len(html)} bytes)')


if __name__ == '__main__':
    build()
