# Forge

Forge 是一个 12×12 自由规则五子棋 AI，采用课程指定的中央四子开局。当前主版本是 Forge v3。它用增量棋形识别处理即时战术，以 VCT 搜索连续威胁，并用策略网络和价值网络辅助 PVS 搜索。

Forge 在英语里有「锻造」的意思。引擎从基础搜索起步，经过自弈训练、换色对局和败谱复盘，再把有效的改进做进下一版。这个名字概括了项目一路打磨棋力的过程，也沿用了源码里的 Forge 系列命名。

## 快速开始

从仓库根目录执行。Forge v3 是内嵌权重的单文件实现，运行只需 C++17 编译器。

```sh
c++ -O2 -std=c++17 submission/forgeV3.cpp -o /tmp/forge
printf 'START 1\nTURN\nEND 0\n' | /tmp/forge
```

程序先输出 `OK`，再输出从 0 开始计数的落子行列。协议用 `START 1` 执黑，`START 2` 执白，`PLACE 行 列` 接收对手落子，`TURN` 请求引擎落子，`END 0` 结束进程。

## 仓库导航

| 路径 | 内容 |
| --- | --- |
| [submission/](submission/) | 独立提交版源码，包括 [Forge v3](submission/forgeV3.cpp) 和[带注释版](submission/forgeV3_commented.cpp) |
| [training/](training/) | 搜索实验、训练代码、模型和检查点 |
| [data/](data/) | 数据集及来源记录 |
| [matches/](matches/) | 对局棋谱、换色评测和 OJ [败谱回放](matches/败谱回放.html) |
| [scripts/](scripts/) | 数据准备、自弈、对局和报告生成脚本 |
| [teacher/](teacher/) | 固定版本的第三方陪练及其[许可证](teacher/upstream/LICENSE) |
| [docs/](docs/) | 技术讲解、版本对照、视频讲稿与课程材料 |

## 技术文档与复现

- [Forge v3 源码详解](docs/ForgeV3详解.html)和[全版本对照与棋谱回放](docs/五子棋版本详解.html)可在本地浏览器打开。
- [Forge 初版训练和实测](training/forge/README.md)记录陪练配置、评测条件和训练命令。
- [历史训练与复现](docs/training-history.md)保留 Python 基线、分执色训练、自弈数据及 Kaggle 工作流。
