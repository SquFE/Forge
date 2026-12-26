# chessplay Forge v3 适配说明

当前 `gomoku.cpp` 是 12×12 自由规则版本，保留了本地协议 `START / PLACE / TURN / END` 和中央四子固定开局。

## 借鉴并整合的模块

- 九格窗口的增量棋形编码。落子和撤销只更新受影响的窗口。
- 棋形查表，识别成五、双赢点、冲四、活三和交叉威胁。
- VCT 强制威胁证明搜索。防守侧需要枚举有效应手。
- 迭代加深的 PVS 搜索、置换表、历史启发、候选排序、强制应手延伸和后手减深。
- Zobrist 哈希和证明缓存。
- 内嵌策略与价值评估参数。
- `book[1301]` 开局库，覆盖对称扩增的常见 12×12 开局定式，最多使用到前十手。

## 来源和边界

核心实现和训练参数来自用户指定的仓库
<https://github.com/SquFE/Forge> 中的 `submission/forgeV3.cpp`。本地版本只增加了文件头说明，并以 `chessplay` 的构建产物命名。没有声称这些训练参数或算法是原创实现。

开局库是自由规则 12×12 固定中央四子的配置。若接入不同平台规则，尤其是交换规则、禁手规则或不同初始局面，需要重新生成开局库和规则判断。

## 构建

```powershell
clang++ -D_ALLOW_COMPILER_AND_STL_VERSION_MISMATCH -std=c++17 -O2 -Wall -Wextra gomoku.cpp -o gomoku12.exe
```
