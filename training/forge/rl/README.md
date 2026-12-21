# Forge 四路自弈实验

从同一份 [Forge](../../../submission/forge.cpp) 出发，各跑 3 轮，每轮 144 盘训练、16 盘验证，合计 1,920 盘。按开局去除保色对称重复。每轮用更新前的模型生成数据，从原权重微调，按验证误差选择是否接受更新。原提交文件保持不变。

| 路线 | 更新方式 | 普通组对 Forge | 平衡组对 Forge | 其中平衡组执白 |
|---|---|---|---|---|
| [Policy](../../runs/forge-rl/policy/player.cpp) | 旧式近似策略迭代，仅更新价值网，胜负按每手 0.99 折扣 | 40 / 8 / 48 | 14 / 6 / 28 | 7 / 3 / 14 |
| [Value](../../runs/forge-rl/value/player.cpp) | 用冻结价值网的 PVS 根分数除以 4000，截到 ±1，乘 0.99 回归 | 46 / 8 / 42 | 24 / 12 / 12 | 8 / 7 / 9 |
| [Zero](../../runs/forge-rl/zero/player.cpp) | 分色线性策略拟合搜索访问分布，价值网拟合混合目标 | 43 / 4 / 49 | 13 / 18 / 17 | 5 / 9 / 10 |
| [White](../../runs/forge-rl/white/player.cpp) | 冻结黑方和策略，只用白走局面折扣终局值微调独立价值网 | 45 / 7 / 44 | 15 / 14 / 19 | 6 / 8 / 10 |

每格依次为胜、和、负。普通组取 48 个新开局，预算 20 ms。平衡组另取 24 个开局，先让 Rapfi 用 24,000 节点筛选绝对估分不超过 90 的局面，预算 40 ms。两组均换色，每盘独立启动，短时限制在搜索内部，记录的首手时间含启动开销。原版和候选还分别在普通组前 24 个开局、全部平衡开局对阵 Rapfi 经典版，目标每手 3 万、6 万节点。两组的难度、预算均不同。

| 版本 | 普通组对 Rapfi | 平衡组对 Rapfi |
|---|---|---|
| Forge | 19 / 1 / 28 | 7 / 4 / 37 |
| Policy | 18 / 1 / 29 | 5 / 4 / 39 |
| Value | 18 / 1 / 29 | 6 / 7 / 35 |
| Zero | 17 / 4 / 27 | 4 / 8 / 36 |
| White | 19 / 0 / 29 | 7 / 4 / 37 |

Value 对原版的得分率分别为 52.1% 和 62.5%。对 Rapfi 两组结果接近原版。课程原始协议下每路与 Forge 各换色一次，8 盘均为黑胜。建议继续验证 Value，尚无稳定提升课程白棋表现的证据。

## 实现与限制

- 训练从中央追加四子开始，用 1 到 3 层 PVS，每手主搜索预算 12 ms，强制应手延伸。跳过常规开局表和独立 VCT 阶段。直接胜、必挡、即时双赢点及没有完整搜索层的局面不生成标签，后者用 5 ms 完整引擎保底。比赛恢复完整搜索和同一份开局表。训练没有改变表内着法。
- Zero 每个非强制局面最多 160 次 PUCT 模拟，去掉已证败着法，若有证胜则独热，否则按访问数归一化，无可用访问则回退到 PVS 选点。开局前段部分按分布采样，其余由 PVS 选择。价值标签用 50% 终局值、30% 搜索值、20% Rapfi 评分（3,000 节点，缺失时用搜索值）。这一路仍使用教师和 PVS。
- White 在执白时对搜索中的双方节点使用专属网络，执黑沿用 Forge。自弈按根执色隔离置换表，修复前的 White 训练及比赛未纳入统计。White 第二轮和 Zero 第三轮保留前轮价值网。不同路线标签和自弈局面各异，不能横比 MSE。
- 本机 NumPy 矩阵乘法出现浮点警告。每轮检查参数有限及归一化前后的验证误差。check.py 用导出 C++ 重算末轮验证误差与 Zero 策略交叉熵，核验各轮标签、对局终局、开局隔离和配对数。限时搜索会随机器负载变化。

## 复现

在仓库根目录使用项目虚拟环境。检查现有结果执行 `.venv/bin/python training/forge/rl/check.py`。新实验按下列顺序运行，需先按[教师构建说明](../README.md)准备本地 Rapfi。训练沿用已完成的轮次，比赛输出要求新路径。

```sh
source .venv/bin/activate
export FORGE_RUN=forge-rl-repeat
python training/forge/rl/run.py
python training/forge/rl/evaluate.py
python training/forge/rl/evaluate.py --balanced
python training/forge/rl/course_test.py
python training/forge/rl/check.py
```

[训练产物](../../runs/forge-rl/)按路线、轮次保存 model.npz、metrics.json、games.jsonl。moves 含追加开局，targets 依次为落子前手数、训练目标、搜索值，Zero 另存教师值和访问分布。[对照棋谱](../../../matches/forge-rl/)中 side 为候选执色，winner 为绝对胜方，1 黑、2 白、0 和。
