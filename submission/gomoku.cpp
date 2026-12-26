#include <algorithm>
#include <array>
#include <chrono>
#include <cstdlib>
#include <cstdint>
#include <iostream>
#include <limits>
#include <sstream>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

using namespace std;

class chessplay {
    static constexpr int N = 12;
    static constexpr int EMPTY = 0;
    static constexpr int BLACK = 1;
    static constexpr int WHITE = 2;
    static constexpr int INF = 1000000000;
    static constexpr int WIN = 100000000;
    using Clock = chrono::steady_clock;
    using Board = array<array<int, N>, N>;
    struct TTEntry {
        int depth;
        int value;
        int bestX;
        int bestY;
    };

    Board board{};
    int me = BLACK;
    int enemy = WHITE;
    int moveCount = 0;
    Clock::time_point deadline{};
    bool timedOut = false;
    unordered_map<uint64_t, TTEntry> transposition;
    vector<pair<int, int>> moveHistory;
    int history[3][N][N]{};
    const int directions[4][2] = {{1, 0}, {0, 1}, {1, 1}, {1, -1}};

    bool inside(int x, int y) const {
        return x >= 0 && x < N && y >= 0 && y < N;
    }

    bool timeUp() {
        if (Clock::now() >= deadline) {
            timedOut = true;
            return true;
        }
        return false;
    }

    int countLine(int x, int y, int dx, int dy, int color) const {
        int total = 1;
        for (int sign : {-1, 1}) {
            int nx = x + sign * dx, ny = y + sign * dy;
            while (inside(nx, ny) && board[nx][ny] == color) {
                ++total;
                nx += sign * dx;
                ny += sign * dy;
            }
        }
        return total;
    }

    bool winAt(int x, int y, int color) const {
        if (!inside(x, y) || board[x][y] != color) return false;
        for (const auto &d : directions)
            if (countLine(x, y, d[0], d[1], color) >= 5) return true;
        return false;
    }

    bool legalMove(int x, int y, int color) const {
        (void)color;
        return inside(x, y) && board[x][y] == EMPTY;
    }

    int patternValue(int length, int ends) const {
        if (length >= 5) return 100000000;
        if (length == 4) return ends == 2 ? 5000000 : (ends == 1 ? 500000 : 0);
        if (length == 3) return ends == 2 ? 100000 : (ends == 1 ? 10000 : 0);
        if (length == 2) return ends == 2 ? 2000 : (ends == 1 ? 200 : 0);
        return length == 1 && ends == 2 ? 20 : 0;
    }

    int openEnds(int x, int y, int dx, int dy, int color) const {
        int result = 0;
        for (int sign : {-1, 1}) {
            int nx = x + sign * dx, ny = y + sign * dy;
            while (inside(nx, ny) && board[nx][ny] == color) {
                nx += sign * dx;
                ny += sign * dy;
            }
            if (inside(nx, ny) && board[nx][ny] == EMPTY) ++result;
        }
        return result;
    }

    int pointScore(int x, int y, int color) const {
        int score = 0;
        for (const auto &d : directions) {
            int length = countLine(x, y, d[0], d[1], color);
            score += patternValue(length, openEnds(x, y, d[0], d[1], color));
        }
        return score;
    }

    int forkBonus(int x, int y, int color) const {
        int openThrees = 0;
        int openFours = 0;
        for (const auto &d : directions) {
            int length = countLine(x, y, d[0], d[1], color);
            int ends = openEnds(x, y, d[0], d[1], color);
            if (length == 4 && ends > 0) ++openFours;
            if (length == 3 && ends == 2) ++openThrees;
        }
        int bonus = openFours * 6000000;
        if (openThrees >= 2) bonus += 4000000;
        return bonus + openThrees * 50000;
    }

    int threatCount(int color) {
        int total = 0;
        auto moves = candidates();
        for (auto [x, y] : moves) {
            if (board[x][y] != EMPTY) continue;
            board[x][y] = color;
            int score = pointScore(x, y, color) + forkBonus(x, y, color);
            if (winAt(x, y, color)) total += 3;
            else if (score >= 500000) total += 2;
            else if (score >= 100000) ++total;
            board[x][y] = EMPTY;
            if (total >= 3) return total;
        }
        return total;
    }

    int localScore(int color) const {
        int total = 0;
        for (int x = 0; x < N; ++x) {
            for (int y = 0; y < N; ++y) {
                if (board[x][y] != color) continue;
                for (const auto &d : directions) {
                    int px = x - d[0], py = y - d[1];
                    if (inside(px, py) && board[px][py] == color) continue;
                    int len = 1;
                    int nx = x + d[0], ny = y + d[1];
                    while (inside(nx, ny) && board[nx][ny] == color) {
                        ++len;
                        nx += d[0];
                        ny += d[1];
                    }
                    int ends = 0;
                    if (inside(px, py) && board[px][py] == EMPTY) ++ends;
                    if (inside(nx, ny) && board[nx][ny] == EMPTY) ++ends;
                    total += patternValue(len, ends);
                }
            }
        }
        return total;
    }

    int windowScore(int color) const {
        int total = 0;
        for (int x = 0; x < N; ++x) for (int y = 0; y < N; ++y) {
            for (const auto &d : directions) {
                int ex = x + 4 * d[0], ey = y + 4 * d[1];
                if (!inside(ex, ey)) continue;
                int own = 0, other = 0;
                for (int k = 0; k < 5; ++k) {
                    int value = board[x + k * d[0]][y + k * d[1]];
                    if (value == color) ++own;
                    else if (value != EMPTY) ++other;
                }
                if (other != 0) continue;
                if (own == 5) total += WIN;
                else if (own == 4) total += 2500000;
                else if (own == 3) total += 60000;
                else if (own == 2) total += 1200;
            }
        }
        return total;
    }

    int evaluate() {
        int mine = localScore(me) + windowScore(me);
        int theirs = localScore(enemy) + windowScore(enemy);
        int myThreats = threatCount(me);
        int enemyThreats = threatCount(enemy);
        if (theirs >= WIN / 2) return -WIN / 2;
        if (mine >= WIN / 2) return WIN / 2;
        if (enemyThreats >= 3) return -WIN / 3;
        int center = 0;
        for (int x = 0; x < N; ++x) for (int y = 0; y < N; ++y) {
            if (board[x][y] == me) center += 12 - abs(x - 5) - abs(y - 5);
            else if (board[x][y] == enemy) center -= 12 - abs(x - 5) - abs(y - 5);
        }
        return mine - theirs + center + myThreats * 180000 - enemyThreats * 260000;
    }

    bool hasNeighbor(int x, int y, int radius = 2) const {
        for (int dx = -radius; dx <= radius; ++dx)
            for (int dy = -radius; dy <= radius; ++dy)
                if ((dx || dy) && inside(x + dx, y + dy) && board[x + dx][y + dy] != EMPTY)
                    return true;
        return false;
    }

    bool initialPosition() const {
        for (int x = 0; x < N; ++x) for (int y = 0; y < N; ++y) {
            int expected = EMPTY;
            if (x == 5 && y == 5) expected = WHITE;
            if (x == 5 && y == 6) expected = BLACK;
            if (x == 6 && y == 5) expected = BLACK;
            if (x == 6 && y == 6) expected = WHITE;
            if (board[x][y] != expected) return false;
        }
        return true;
    }

    uint64_t boardHash(int side) const {
        uint64_t hash = 1469598103934665603ULL;
        for (int x = 0; x < N; ++x) {
            for (int y = 0; y < N; ++y) {
                hash ^= static_cast<uint64_t>(board[x][y] + 3 * (x * N + y + 1));
                hash *= 1099511628211ULL;
            }
        }
        hash ^= static_cast<uint64_t>(side * 0x9e3779b9U);
        return hash;
    }

    int movePriority(int x, int y) {
        board[x][y] = me;
        int attack = pointScore(x, y, me) + forkBonus(x, y, me);
        board[x][y] = enemy;
        int defense = pointScore(x, y, enemy) + forkBonus(x, y, enemy);
        board[x][y] = EMPTY;
        int center = 30 - 2 * (abs(x - 5) + abs(y - 5));
        int book = 0;
        const pair<int, int> bookLines[][4] = {
            {{4, 5}, {4, 6}, {3, 5}, {3, 6}},
            {{5, 4}, {6, 4}, {5, 3}, {6, 3}},
            {{4, 4}, {4, 7}, {3, 4}, {3, 7}},
            {{7, 7}, {7, 4}, {8, 7}, {8, 4}},
            {{4, 7}, {7, 4}, {3, 8}, {8, 3}},
            {{6, 7}, {7, 6}, {6, 8}, {7, 8}}
        };
        int step = static_cast<int>(moveHistory.size()) - 4;
        if (step >= 0 && step < 4) {
            for (const auto &line : bookLines) {
                bool prefixMatches = true;
                for (int i = 0; i < step; ++i)
                    if (moveHistory[4 + i] != line[i]) prefixMatches = false;
                if (prefixMatches && line[step].first == x && line[step].second == y)
                    book = 2400;
            }
        }
        return max(attack * 2, defense * 4) + center + book + history[me][x][y] / 8;
    }

    vector<pair<int, int>> candidates() {
        vector<pair<int, int>> result;
        bool any = false;
        for (int x = 0; x < N; ++x) for (int y = 0; y < N; ++y)
            if (board[x][y] != EMPTY) any = true;
        if (!any) return {{5, 5}};
        for (int x = 0; x < N; ++x) for (int y = 0; y < N; ++y)
            if (board[x][y] == EMPTY && hasNeighbor(x, y)) result.push_back({x, y});
        if (result.empty()) {
            for (int x = 0; x < N; ++x) for (int y = 0; y < N; ++y)
                if (board[x][y] == EMPTY) result.push_back({x, y});
        }
        sort(result.begin(), result.end(), [&](const auto &a, const auto &b) {
            return movePriority(a.first, a.second) > movePriority(b.first, b.second);
        });
        if (result.size() > 30) {
            vector<pair<int, int>> important(result.begin(), result.begin() + 30);
            for (size_t i = 30; i < result.size() && important.size() < 38; ++i) {
                int x = result[i].first, y = result[i].second;
                board[x][y] = me;
                int attack = pointScore(x, y, me);
                board[x][y] = enemy;
                int defense = pointScore(x, y, enemy);
                board[x][y] = EMPTY;
                if (attack >= 100000 || defense >= 100000)
                    important.push_back({x, y});
            }
            result.swap(important);
        }
        return result;
    }

    vector<pair<int, int>> forcingMoves(int color) {
        vector<pair<int, int>> result;
        auto moves = candidates();
        for (auto [x, y] : moves) {
            board[x][y] = color;
            int score = pointScore(x, y, color) + forkBonus(x, y, color);
            bool forcing = winAt(x, y, color) || score >= 100000;
            board[x][y] = EMPTY;
            if (forcing) result.push_back({x, y});
        }
        if (result.size() > 10) result.resize(10);
        return result;
    }

    vector<pair<int, int>> winningMoves(int color) {
        vector<pair<int, int>> result;
        auto moves = candidates();
        for (auto [x, y] : moves) {
            if (!legalMove(x, y, color)) continue;
            board[x][y] = color;
            bool win = winAt(x, y, color);
            board[x][y] = EMPTY;
            if (win) result.push_back({x, y});
        }
        return result;
    }

    int threatSearch(int side, int depth) {
        if (timeUp()) return 0;
        auto moves = forcingMoves(side);
        if (moves.empty()) return evaluate();
        int best = side == me ? -INF : INF;
        for (auto [x, y] : moves) {
            board[x][y] = side;
            ++moveCount;
            int value;
            if (winAt(x, y, side)) {
                value = side == me ? WIN / 2 + depth : -WIN / 2 - depth;
            } else if (depth > 0) {
                value = threatSearch(side == me ? enemy : me, depth - 1);
            } else {
                value = evaluate();
            }
            --moveCount;
            board[x][y] = EMPTY;
            if (timedOut) return 0;
            if (side == me) best = max(best, value);
            else best = min(best, value);
        }
        return best;
    }

    int alphaBeta(int depth, int alpha, int beta, int side, int lastX = -1, int lastY = -1, int lastColor = EMPTY) {
        if (timeUp()) return 0;
        if (lastX >= 0 && winAt(lastX, lastY, lastColor))
            return lastColor == me ? WIN + depth : -WIN - depth;
        if (moveCount >= N * N) return evaluate();
        if (depth == 0) return threatSearch(side, 4);
        uint64_t key = boardHash(side);
        auto old = transposition.find(key);
        if (old != transposition.end() && old->second.depth >= depth) return old->second.value;
        auto moves = candidates();
        if (moves.empty()) return 0;
        if (old != transposition.end()) {
            auto preferred = find(moves.begin(), moves.end(), make_pair(old->second.bestX, old->second.bestY));
            if (preferred != moves.end()) rotate(moves.begin(), preferred, preferred + 1);
        }
        int best = side == me ? -INF : INF;
        pair<int, int> bestMove = moves.front();
        bool cutOff = false;
        bool first = true;
        for (auto [x, y] : moves) {
            board[x][y] = side;
            ++moveCount;
            int nextSide = side == me ? enemy : me;
            int value;
            if (first) {
                value = alphaBeta(depth - 1, alpha, beta, nextSide, x, y, side);
            } else if (side == me) {
                value = alphaBeta(depth - 1, alpha, alpha + 1, nextSide, x, y, side);
                if (value > alpha && value < beta)
                    value = alphaBeta(depth - 1, alpha, beta, nextSide, x, y, side);
            } else {
                value = alphaBeta(depth - 1, beta - 1, beta, nextSide, x, y, side);
                if (value > alpha && value < beta)
                    value = alphaBeta(depth - 1, alpha, beta, nextSide, x, y, side);
            }
            --moveCount;
            board[x][y] = EMPTY;
            if (timedOut) return 0;
            first = false;
            if (side == me) {
                if (value > best) bestMove = {x, y};
                best = max(best, value);
                alpha = max(alpha, best);
            } else {
                if (value < best) bestMove = {x, y};
                best = min(best, value);
                beta = min(beta, best);
            }
            if (beta <= alpha) {
                history[side][x][y] = min(1000000, history[side][x][y] + depth * depth * 8);
                cutOff = true;
                break;
            }
        }
        if (!cutOff) {
            if (transposition.size() > 250000) transposition.clear();
            transposition[key] = {depth, best, bestMove.first, bestMove.second};
        }
        return best;
    }

    pair<int, int> chooseMove() {
        auto moves = candidates();
        if (moves.empty()) return {0, 0};
        for (auto [x, y] : moves) {
            board[x][y] = me;
            bool win = winAt(x, y, me);
            board[x][y] = EMPTY;
            if (win) return {x, y};
        }
        auto enemyWins = winningMoves(enemy);
        if (!enemyWins.empty()) {
            pair<int, int> bestDefense = enemyWins.front();
            int bestDefenseScore = -INF;
            for (auto [x, y] : enemyWins) {
                if (!legalMove(x, y, me)) continue;
                board[x][y] = me;
                int score = pointScore(x, y, me) + forkBonus(x, y, me);
                board[x][y] = EMPTY;
                if (score > bestDefenseScore) {
                    bestDefenseScore = score;
                    bestDefense = {x, y};
                }
            }
            return bestDefense;
        }
        if ((moveCount == 4 && me == BLACK && initialPosition()) ||
            (moveCount == 5 && me == WHITE)) {
            const pair<int, int> opening[] = {
                {4, 5}, {5, 4}, {6, 7}, {7, 6},
                {4, 6}, {6, 4}, {5, 7}, {7, 5}
            };
            pair<int, int> bookMove = {-1, -1};
            int bookScore = -INF;
            for (auto move : opening) {
                if (board[move.first][move.second] == EMPTY) {
                    int score = movePriority(move.first, move.second);
                    if (score > bookScore) {
                        bookScore = score;
                        bookMove = move;
                    }
                }
            }
            if (bookMove.first >= 0) return bookMove;
        }
        pair<int, int> best = moves.front();
        int bestValue = -INF;
        transposition.clear();
        transposition.reserve(100000);
        deadline = Clock::now() + chrono::milliseconds(1650);
        timedOut = false;
        for (int depth = 1; depth <= 6 && !timedOut; ++depth) {
            int currentBest = -INF;
            pair<int, int> currentMove = best;
            for (auto [x, y] : moves) {
                if (timeUp()) break;
                board[x][y] = me;
                ++moveCount;
                int value;
                if (winAt(x, y, me)) value = WIN + depth;
                else value = alphaBeta(depth - 1, -INF, INF, enemy, x, y, me);
                --moveCount;
                board[x][y] = EMPTY;
                if (timedOut) break;
                if (value > currentBest) {
                    currentBest = value;
                    currentMove = {x, y};
                }
            }
            if (!timedOut) {
                best = currentMove;
                bestValue = currentBest;
            }
        }
        (void)bestValue;
        return best;
    }

public:
    chessplay() { reset(); }

    void reset() {
        for (auto &row : board) row.fill(EMPTY);
        for (auto &color : history)
            for (auto &row : color)
                for (int &value : row) value = 0;
        board[5][5] = WHITE;
        board[5][6] = BLACK;
        board[6][5] = BLACK;
        board[6][6] = WHITE;
        moveCount = 4;
        moveHistory = {{5, 5}, {5, 6}, {6, 5}, {6, 6}};
    }

    void setColor(int field) {
        me = field == 2 ? WHITE : BLACK;
        enemy = me == BLACK ? WHITE : BLACK;
    }

    void place(int x, int y) {
        if (inside(x, y) && board[x][y] == EMPTY) {
            board[x][y] = enemy;
            ++moveCount;
            moveHistory.push_back({x, y});
        }
    }

    pair<int, int> turn() {
        auto move = chooseMove();
        if (inside(move.first, move.second) && board[move.first][move.second] == EMPTY) {
            board[move.first][move.second] = me;
            ++moveCount;
            moveHistory.push_back(move);
        }
        return move;
    }
};

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    chessplay ai;
    string line;
    while (getline(cin, line)) {
        istringstream input(line);
        string command;
        input >> command;
        if (command == "START") {
            int field = 1;
            input >> field;
            ai.reset();
            ai.setColor(field);
            cout << "OK\n" << flush;
        } else if (command == "PLACE") {
            int x, y;
            if (input >> x >> y) ai.place(x, y);
        } else if (command == "TURN") {
            auto [x, y] = ai.turn();
            cout << x << ' ' << y << '\n' << flush;
        } else if (command == "END") {
            break;
        }
    }
    return 0;
}


