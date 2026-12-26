# Forge 续训与白棋专项

沿用[前三轮](README.md)的模型、棋规和训练预算。每轮使用 160 个追加四手的开局，按整盘分为 144 盘训练和 16 盘验证。各路相同轮次共用开局。新开局按保色对称去重，另留普通、平衡各 24 个，平衡组由 Rapfi 用 24,000 节点筛选。训练共 4,480 盘，原版提交文件未替换。

- Policy 从第 3 轮到第 8 轮，以折扣终局胜负回归价值网，线性落子策略固定。与旧提交 policyRound8 区分。
- Value 从第 3 轮到第 12 轮，目标为 0.99 倍的归一化搜索值。第 12 轮未通过验证改进条件，保留第 11 轮。
- Zero 从第 3 轮到第 8 轮。冻结原线性策略，分色增加 40 → 8 → 1 的 ReLU 残差网络，按 PUCT 访问分布最小化交叉熵。价值网使用前三轮的混合目标，教师未返回有效评分时回退到搜索值。
- Value + White 从 Value 第 3 轮分支，到第 12 轮。执黑使用原版，执白使用独立价值网，只学习白走局面的搜索值。自弈切换根执色时隔离置换表。

普通、平衡各开局交换执色。候选与原版每手 40 ms，Rapfi 目标 6 万节点。额外复测 Value 3 和原版。课程组使用原始程序，Rapfi 目标 150 万节点，按盘面计分，原版执白一盘的 Rapfi 单手峰值 2,001.81 ms。第六手组固定白方，三种落点分别对原版和 3 万、12 万、60 万节点 Rapfi。限时搜索受机器负载影响。

## 复核

在项目根目录加载虚拟环境，使用默认 FORGE_RUN。audit.py 检查开局、逐盘落子、训练标签、导出模型与末轮验证误差、对局配对和用时。训练日志出现过 NumPy 浮点警告，额外用导出的 C++ 实测验证集预测。

```sh
source .venv/bin/activate
python training/forge/rl/audit.py
python scripts/version_guide.py
python scripts/version_report.py
```

独立复跑时在新工作副本中保留 forge-rl 基线和本地 Rapfi，使用空的 forge-next 输出目录。已有轮次及完整比赛文件会跳过。准备开局只需执行一次。

```sh
python training/forge/rl/advance.py prepare
for mode in policy value zero white
do
    python training/forge/rl/advance.py "$mode"
done
python training/forge/rl/contest.py ordinary,balanced,line,course 6 value white zero policy forge
python training/forge/rl/contest.py ordinary,balanced 2 v3
```
