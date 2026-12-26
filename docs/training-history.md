# 12×12 五子棋项目

## 训练入口与权重

| 用途 | 入口 | 产物 |
|---|---|---|
| 基线监督训练及白棋教师微调 | `training/train.py`、`training/train_white.py` | `training/runs/baseline-*/` |
| 双方自弈的策略迭代、价值迭代 | `training/rl.py policy`、`training/rl.py value` | `training/runs/rl-policy/`、`training/runs/rl-value/`，各有 8 个历史 checkpoint |
| 白棋保和专项策略迭代 | `training/rl_white.py` | `training/runs/rl-white-defense/` |
| 协议选手与 OJ 源码 | `training/play.py`、`submission/baselineV3.cpp` | 历史比赛与对抗统计见 `matches/` |

两个 RL 入口共用 `training/rl_common.py` 中的 C++ 引擎构建、权重加载、开局去重与批量对局。每个历史 checkpoint 的 `black.npz` 和 `white.npz` 位于原轮次目录。

## 白棋保和专项

从价值迭代第 4 轮白网出发，只更新白网。黑方轮换策略迭代第 8 轮、V3 和价值迭代第 4 轮的冻结黑网。训练使用完整对局的终局回报，白胜 +0.25、和棋 0、白负 −1，折扣为 1。黑方行棋节点使用相反符号。每轮用 48 盘验证局面选 epoch，再按独立的固定 120 盘对局选白棋败局最少的训练轮次，同败局数时优先胜局多者。最后用另 192 个开局配对比较初始白网和候选白网。

```sh
python training/rl_white.py --out training/runs/white-new-run
python training/play.py --rl-checkpoint training/runs/rl-white-defense/selected
```

新实验指定新的输出目录。各轮保存白方权重和训练、验证棋谱。`selected/` 配有冻结的策略第 8 轮黑网，可直接启动协议选手。`metrics.json` 记录胜和负，`test.jsonl` 的胜方列依次对应初始白网、入选轮次和末轮，具体轮次见指标中的 `test_columns`。使用 `--resume-from 原实验目录 --rounds 目标总轮数 --out 新目录` 可沿用已保存权重和开局序列续训。

## Python 基线

V4 使用 `python training/play.py --version baselineV4` 启动。黑白共用从随机初始化训练的 30→32→16→1 价值网络。双方 hint 从四手预置开局继续自弈到终局，预置落子不产生样本。实际行棋前局面的标签为行棋方终局胜负乘以 `0.99 ** (剩余手数 - 1)`。搜索阶段仍可使用 VCF。以下命令从项目根目录运行，自弈输出目录须为新目录。

```sh
node teacher/build.mjs
node scripts/selfplay.mjs data/hint-mc-v4 64 20261201 matches/baselineV2-depth4-width8-hard-100-unique.jsonl matches/v2-depth4-hard-100-unique.jsonl
python scripts/prepare.py data/hint-mc-v4
python training/train.py --hint-mc --data data/hint-mc-v4 --out training/runs/baseline-v4
MATCH_WHITE_TEST=1 MATCH_VERSION=baselineV4 node scripts/match.mjs python matches/replay-v4-white.jsonl hard
```

`python training/play.py --version baselineV3` 在执白时使用针对 hard 监督微调的权重，执黑时使用 V2 权重。主搜 4 层、宽度 8。白方网络在搜索的双方节点上都按当前行棋方视角估值。

V3 白棋依次用 hard 和 hint 两轮监督学习。样本来自已有的两批百局硬档棋谱，每三手抽取一个局面，让教师重搜并给各候选子局面标分。标签采用教师的有界搜索分，子局面换边取负。保留五手内 VCF 的折扣标签。两轮共用验证开局，用验证误差选择轮次。第二轮以第一轮的 white.npz 为起点，输出 white-hint.npz。复现命令从项目根目录运行：

```sh
node teacher/build.mjs
node scripts/white-labels.mjs training/runs/baseline-v3/hard-labels.jsonl.gz matches/baselineV2-depth4-width8-hard-100-unique.jsonl matches/v2-depth4-hard-100-unique.jsonl
python training/train_white.py
LABEL_TIER=hint node scripts/white-labels.mjs training/runs/baseline-v3/hint-labels.jsonl.gz matches/baselineV2-depth4-width8-hard-100-unique.jsonl matches/v2-depth4-hard-100-unique.jsonl
python training/train_white.py --teacher hint
MATCH_WHITE_TEST=1 MATCH_VERSION=baselineV3 node scripts/match.mjs python matches/replay-v3-white.jsonl hard
```

当前基线的 Git 标签为 `baselineV2`。选手和对弈脚本默认主搜 4 层，候选宽度 8。运行 `python training/play.py` 即可启动。战术强制应手仍可超过主搜深度。

以下命令从项目根目录复现三组对 hard 的比赛，需要可执行的 Node 24 和已安装 NumPy 的 Python。结果文件名须尚未存在。

```sh
node teacher/build.mjs
mkdir -p matches
for depth in 2 4 6; do
  MATCH_DEPTH="$depth" MATCH_WIDTH=16 MATCH_TIMING=1 node scripts/match.mjs python "matches/replay-depth$depth.jsonl" hard
done
```

每组 25 个相同种子，各执黑白一次。计时模式为本轮创建临时缓存，重复局面复用同一版本首次搜索的落点和计算耗时。棋谱中的 `turnMs` 按己方手次记录，不包含进程启动、通信或裁判开销。比赛始终下至终局，不按用时判负。

训练与对弈需要 Python 3.10+、NumPy。已有环境可直接运行下面的命令；首次建立独立环境可用 `python3.11 -m venv .venv-baseline`，激活后运行 `python -m pip install numpy`。

```sh
python training/train.py --data data/pilot-v1 --out training/runs/baseline-v1
python training/test_baseline.py
python training/play.py
```

对弈程序从标准输入读取课程协议。可输入 `START 1`、`TURN`、`END 0`（各占一行）试走。主搜索使用限宽 Alpha-Beta，叶子遇到必须挡五的局面会继续算。已证杀按手数计分。Python 版本供本地实验，尚未实现 OJ 的整局时钟。

第一版采用 30 个行棋方视角的棋形及位置特征和 32、16 宽的隐藏层。Python 根据五格窗口和实际成活四的延伸点识别棋形，同一条线上的四不会把其子集重复记成三。特征与上游教师同维，具体计数及权重独立。模型用 Adam 拟合折扣终局值；当前方有五手内 VCF 证明时使用证明手数生成目标。标签文件保留原结果、VCF 首着（0 起始行优先）、证明手数和训练目标。无证明时两个 VCF 字段为 null。训练和验证分别生成，按验证 MSE 选轮次。

`training/runs/baseline-v1/` 下有训练好的 `value.npz`、指标和逐局面标签。Kaggle 可将 `exports/python-baseline-v1.zip` 解压到工作目录，从解压根目录执行上述命令；也可以将解压目录作为只读 Dataset，训练时指定 `--out /kaggle/working/baseline-v1`。

本地维护代码与数据，Kaggle 用于后续价值函数训练。第一批数据的版本是 `pilot-v1`。

| 路径 | 用途 |
| --- | --- |
| `teacher/upstream/` | 固定版本的第三方陪练、叶子模型及原始 LICENSE。 |
| `teacher/build.mjs` | 用 Node 自带的 TypeScript 转换器构建可在命令行调用的 12×12 引擎。产物在 `teacher/build/`。 |
| `scripts/selfplay.mjs` | 从课程规定的中央四子开局起步，按种子生成完整自弈棋谱。 |
| `scripts/prepare.py` | 独立按自由规则回放，校验落子及终局，生成按整局拆分的训练样本。 |
| `data/pilot-v1/` | 原始棋谱、来源参数、训练集、验证集与统计。 |
| `training/` | Kaggle 数据读取入口，后续在此开发价值函数。 |
| `submission/` | 预留给自主实现的 C++17 搜索、推理及权重导出后的单文件。 |
| `exports/pilot-v1.zip` | 可直接上传 Kaggle 的数据包，含读取示例、参数和原始棋谱。 |

## 复现与扩充

在本目录运行。已用 Node 24.22.3 和 Python 3.9.6 验证，生成与校验只用标准库。首次创建 Python 环境可用 `python3 -m venv .venv`。

```sh
node teacher/build.mjs
node scripts/selfplay.mjs data/pilot-replay 128 20261128
.venv/bin/python scripts/prepare.py data/pilot-replay
```

同一批次使用相同版本、参数、种子。扩充时换一个输出目录和不重叠的种子区间，如 `node scripts/selfplay.mjs data/pilot-v2 256 20262000`。多批合训时应合并原始棋谱，统一去重并重新切分。

## 陪练与标签

老师来自 [DaFeiYuGomo 固定版本](https://github.com/dayanzaiHappy/DaFeiYuGomo/tree/c83382c9a395540c24a3b09fce301ba853d50cd0)。在构建副本内调整棋盘宽度、有效直线数、中心位置与位置分；校验 144 格、54 条有效直线、320 个五格窗口。叶子网输入是棋形特征，使用上游已校验哈希的 leaf-v1 权重。根节点采用引擎内置排序，关闭 15×15 ONNX 策略先验。复用内容与许可证保存在 teacher 下。

本批次为上述引擎的 12×12 自弈数据。KataGomo 可作为后续独立来源，本批没有导入其原始训练集。双方使用 easy 档（主搜索深度 2，含战术搜索），前八手增加多样性，具体参数见 source.json。棋力尚未针对课程排行榜标定。样本的 z 来自该盘实际胜负，代表这对陪练的对局结果。

`games.jsonl` 每行一盘；初始盘见 source.json，第一手黑走。`moves` 以零起始的 `12 * 行 + 列` 编码，`winner` 为 0 和、1 黑、2 白。`train.jsonl.gz` 与 `valid.jsonl.gz` 每行是落子前局面：

| 字段 | 编码 |
| --- | --- |
| game_id, ply | 棋局编号、本局自初始局面起已落的手数 |
| board | 144 字符，逐行排列；0 空、1 黑、2 白 |
| side, move | 当前行棋方与本手实际落点 |
| z | 当前行棋方最终胜 +1、和 0、负 −1 |

完整重复棋谱只保留一盘。固定随机种子 42 按整局划分约 85%/15%；验证时去掉与训练集棋盘及行棋方完全相同的局面。数据未经旋转或镜像增强。相似局面仍然可能存在。和棋通常有更多手，逐行采样会放大长局的影响。

## Kaggle 使用

上传 exports/pilot-v1.zip 作为 Dataset 并挂载到 Notebook。解压后的目录中有 train.jsonl.gz、valid.jsonl.gz 和 read_positions.py。以下在仅挂载本批数据时可直接使用：

```python
from pathlib import Path
import sys
batch = next(Path("/kaggle/input").rglob("train.jsonl.gz")).parent
sys.path.insert(0, str(batch))
from read_positions import positions
board, side, z = next(positions(batch, "train"))
```

board 是分行的 12×12 整数列表，side 使用绝对颜色。将棋盘转为“己方/对方”输入时保留 z 的符号。训练后的权重另行导出至 C++，再用相同局面检查 Python 与 C++ 的前向结果。

## 双方自弈训练

在项目根目录用带 NumPy 的 Python 3.10+ 运行。训练脚本会调用本机 C++17 编译器构建临时自弈程序，默认主搜 4 层、宽 8。两种方法从 V3 黑白权重开始，每轮冻结生成棋谱的网络，采集新局面，再分别微调两套权重。

```sh
python training/rl.py policy
python training/rl.py value
```

`policy` 回归实际终局结果。距终局还有 k 手时，当前行棋方的胜负标签乘以 γ 的 k−1 次方。`value` 分别用每套冻结权重为同一根局面计算折扣 minimax 标签，叶子估值乘以 γ 的搜索手数次方，VCF 证杀按距离计分。两种训练共用提交版的走法生成、搜索和叶子特征，按完整深度选着。每个网络都会在搜索中评估黑走和白走的局面，因此两套网络都用双方局面训练。

默认每轮 128 盘训练、16 盘验证，开局在中央 6×6 范围随机追加四手。训练、验证和对抗开局按盘隔离，并去除保持初始黑白布局的对称重复。每轮另用固定的 50 个留出开局与冻结 V3 交换执色，共 100 局。每轮的黑白权重、棋谱、对抗成绩、用时与优化步数保存在 `training/runs/rl-policy/` 或 `training/runs/rl-value/`。重复执行会从已完成轮次继续。增大同一实验的 `--rounds` 可续训，更换局数、学习率或种子时使用新的 `--out`。

```sh
python training/rl.py policy --rounds 5 --games 512 --out training/runs/rl-policy-512
python training/rl.py value  --rounds 5 --games 512 --out training/runs/rl-value-512
```

例如，使用第三轮价值迭代的权重启动协议选手，可执行 `python training/play.py --rl-checkpoint training/runs/rl-value/round-003`，程序会根据 START 的执色加载对应权重。

### OJ 败谱回放

用浏览器打开 [败谱回放](../matches/败谱回放.html)，选择提交版本和对局，用左右方向键逐手回放。页面上的 V3 对应 OJ 第 3 次提交，V1、V2 都是编译错误。以后每次采集或更新 `matches/oj-submission-编号/` 下的 `index.json` 和 `losses.jsonl` 后，在仓库根目录运行 `python3 scripts/build_replays.py` 即可刷新同一份离线 HTML。
