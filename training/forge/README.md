# Forge 12×12 五子棋训练和实测

推荐提交 [forge.cpp](../../submission/forge.cpp)。单文件 81,650 字节，C++17，无需运行时文件。源码 SHA-256 为 `6e2b1cbd68a053833589609ecab342dfbe0ae14fd1b180e50077ea092c669349`。本机使用 Apple Silicon 和 Clang，未上传 OJ。课程要求保留并提交 AI 聊天记录，使用开源项目还需提供相关说明与报告。

## 固定课程开局

使用未修改的程序，以 START、PLACE、TURN、END 协议从中央四子开局，双方交换执色，独立运行两轮。见[首轮](../../matches/forge/course.jsonl)和[复测](../../matches/forge/recheck.jsonl)。下表均按 Forge 视角统计，三项依次是胜、和、负。重复开局只能检验稳定性。

| 对手 | 黑 | 白 |
|---|---:|---:|
| pnsVct | 2 / 0 / 0 | 2 / 0 / 0 |
| policyRound8 | 2 / 0 / 0 | 2 / 0 / 0 |
| Rapfi 经典模型，每手目标 150 万节点 | 2 / 0 / 0 | 0 / 0 / 2 |

12 盘里 Forge 最慢 START 470.44 ms，最慢 TURN 1,275.08 ms，单局己方响应累计最高 12.47 s。程序规划 81 s 总搜索时间，每手上限 1,450 ms。单次本地进程抽测峰值常驻约 24 MiB。成绩和用时不能外推到 OJ 硬件和其他选手。

此前 59 条 OJ 败谱中，31 条是白棋应对黑 52 时走 91。新版白回 53，对称的黑 91 则回 90。若己方执黑遇到 52、91 则续 40。坐标均按 12 × 行 + 列编码。对最强档 Rapfi 执白两次都在 27 手落败，前十手都是 `52 53 88 99 63 41 76 64 89 50`。第六手 41 由开局表选择，离线分析中另两种走法 64、76 也曾被对手报杀，尚未找到可靠保和线。

## 换色对照

[普通组](../../matches/forge/paired.jsonl)含课程开局和 24 个额外开局。额外开局在中央 6×6 追加四手，排除训练、验证和开局表中相同首四手及保色对称。引擎每手上限 40 ms，Rapfi 每手目标 6 万节点。[旧 PNS 对照](../../matches/forge/pns-rapfi.jsonl)使用相同条件。

| 对局 | 左侧执黑 | 左侧执白 | 左侧总计 |
|---|---:|---:|---:|
| Forge 对 pnsVct | 25 / 0 / 0 | 7 / 2 / 16 | 32 / 2 / 16 |
| Forge 对 policyRound8 | 25 / 0 / 0 | 14 / 0 / 11 | 39 / 0 / 11 |
| Forge 对旧 PUCT | 25 / 0 / 0 | 16 / 0 / 9 | 41 / 0 / 9 |
| Forge 对 Rapfi | 21 / 1 / 3 | 0 / 0 / 25 | 21 / 1 / 28 |
| pnsVct 对 Rapfi | 16 / 0 / 9 | 0 / 0 / 25 | 16 / 0 / 34 |

[平衡组](../../matches/forge/balanced.jsonl)由 Rapfi 先以 2.4 万节点筛选绝对估分不超过 90 的 24 个额外开局。每手上限 100 ms，Rapfi 目标 10 万节点。Forge 对 pnsVct 合计 44 胜 3 和 1 负，其中白棋 21 胜 2 和 1 负。Forge 对 Rapfi 合计 5 胜 6 和 37 负，其中白棋 1 胜 1 和 22 负。[旧 PNS 对 Rapfi](../../matches/forge/pns-balanced.jsonl) 48 负。Rapfi 也是训练教师和筛选方，这两套对照都不能用来估算通用 Elo。节点预算与时间预算不同，时限搜索会随负载变化。

## 搜索和训练

- 每个空点的四个方向各有一个九格窗口。落子和撤销仅更新受影响的最多 32 个窗口。棋形表识别五、双赢点、冲四、活三与交叉威胁。
- VCT 用攻方任选一手、守方所有有效应对都要成立的递归判断。面对双赢点威胁，守方保留枢纽、成五端点及所有反冲四。攻方限宽，搜索失败或超时只表示尚无证明。防守复核直接从落子后的对方回合开始。
- PUCT 采用分色先验、未访问点估值、均值和极小极大值混合回传。限宽候选全败时扩展剩余应手。主搜索用访问结果排序，再用迭代加深 PVS、置换表、强制应手延伸和后手减深决定落子。超时保留最后完整层。
- [训练数据](labels.jsonl.gz)来自旧策略棋谱重新标注及 480 个新开局的 Rapfi 自弈。按开局分组，共 3,196 组训练、356 组验证。过滤无估分、直接胜及必须挡五等局面后，保留 28,897 个样本。独立拟合黑白两套 40 维落子打分。白棋训练 12,062 个、验证 1,422 个，第 21 轮入选，首选命中率 40.51%，前八命中率 87.76%。这些是教师着法命中率。另有共享 30→32→16→1 价值网络，验证 MSE 0.12272。见[指标](metrics.json)。
- 训练时本机 NumPy 的矩阵乘法发出过浮点警告。已检验权重有限，并用 einsum 复算验证集。另以 C++ 内嵌权重复算全部 3,018 个验证局面，分色交叉熵与价值 MSE 均在 1e-5 容差内。
- [开局表](book.json)由独立外部进程分析，单次目标 90 万节点。对称扩增后保留 1,301 个棋盘，最多使用到第十手。若已有成五或必须挡五，优先处理即时战术。

## 消融与选择

[平衡开局 40 ms 消融](../../matches/forge/ablation.jsonl)中，完整版本对关闭 PUCT 是 14 胜 21 和 13 负，对关闭 VCT 是 12 胜 21 和 15 负。样本不支持两个模块分别带来稳定胜率提升。与旧版对比的收益包含新训练、开局表、棋形表和整个搜索系统的变化。

另测了[缩短算杀预算并共享证明的补丁](short-budget.patch)，结果保存在[实验目录](../../matches/forge/short-budget/)。对 Rapfi 普通组 19 胜 2 和 29 负，平衡组 5 胜 10 和 33 负。该变体平衡组更多和棋，但普通组退步，课程开局执白也负于 pnsVct，故未纳入推荐文件。

## 外部项目与复现

[Rapfi 源码](https://github.com/dhbloo/rapfi/tree/1387d11312190ec66665d361ff07a7c70221b78a)按 GPLv3 发布。本地克隆到 `.local/rapfi`，通过 Piskvork 协议作为独立对手、训练教师及开局分析工具。使用[官方权重库](https://github.com/dhbloo/rapfi-networks/tree/7eeb19b55219a48138756293f92211a1539bab4d)中的 CC0 经典模型 model260809。默认 mix9svq 在本机 12×12 提示无兼容权重。配置为自由规则、单线程、坐标不翻转。提交文件不包含 Rapfi 源码、二进制或原模型文件，内嵌的是本项目训练出的参数和分析所得着法。AI 参与了引擎设计、实现、训练和验证。本文可作工具使用说明，聊天记录需另附。

从仓库根目录执行。只编译提交版无需 Python 或 Rapfi。

```sh
c++ -O2 -std=c++17 submission/forge.cpp -o /tmp/forge
printf 'START 2\nPLACE 4 4\nTURN\nEND 0\n' | /tmp/forge
source .venv/bin/activate
python training/forge/check_model.py
python training/forge/verify.py
```

验证脚本校验随机棋盘、长连、撤销、超时及 98 道战术题，并独立回放 900 盘记录，包含旧版对照和未入选变体。题目从原工作区 training/runs/alternatives/positions.json 抽取，保留 48 道进攻、48 道防守及 2 道 OJ 题。可使用 `-fsanitize=address,undefined` 编译 training/forge/test.cpp 另测。

重建陪练和生成新棋谱需要 CMake、Ninja、Python 及 NumPy。输出文件须为新路径。仅进行 Rapfi 对局可以直接使用下列命令。

```sh
sh training/forge/build_rapfi.sh
python training/forge/arena.py .local/paired-new.jsonl --vs rapfi
python training/forge/arena.py .local/bal-new.jsonl --vs rapfi --openings training/forge/balanced.json --ms 100 --nodes 100000
python training/forge/course.py .local/full-new.jsonl --vs rapfi
```

原工作区另有未跟踪的 pnsVct.cpp、旧 PUCT 实验及其权重，旧版对比依赖这些本地文件。保留原状，未并入此次提交。该工作区可用 `--vs rapfi pns policy puct` 运行普通组，或使用 `--vs no_puct no_vct --openings training/forge/balanced.json` 运行消融。

以下命令会重新生成对应的训练文件或替换提交版的参数段。复用随附的标注与开局数据时只需最后两条。训练和重新标注均可能因环境、搜索限时和随机数实现而有差异。

```sh
python training/forge/collect.py
python training/forge/book.py
python training/forge/fit.py
python training/forge/check_model.py
```
