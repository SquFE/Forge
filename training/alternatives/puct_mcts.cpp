// PUCT Neural MCTS + MCTS-Solver engine for 12x12 Gomoku.
#include "../candidate_engine.cpp"

namespace {
enum Status : uint8_t { UNKNOWN = 0, PROVEN_WIN = 1, PROVEN_LOSS = 2 };

struct Edge {
    int move;
    float prior;
    int child;
};

struct Node {
    int visits = 0;
    float value_sum = 0.0f;
    Status status = UNKNOWN;
    int side = 0;
    bool expanded = false;
    vector<Edge> edges;
};

void expand_node(vector<Node> &pool, int idx, int depth) {
    int s = pool[idx].side;
    auto opp_win = threats(3 - s, false).win;
    if (opp_win.count() == 1) {
        pool[idx].edges.push_back({first_point(opp_win), 1.0f, -1});
        pool[idx].expanded = true;
        return;
    }

    Rank rank[3][M]{};
    for (const Line &a : lines) {
        for (int col = 1; col <= 2; col++) {
            const Shape &v = shape(a, col);
            for (int i = 0; i < a.n; i++) {
                Rank &r = rank[col][a.p[i]];
                r.score += windowScore[v.power[i]];
                r.wins += v.reply[i];
                if (!v.reply[i] && ((v.three >> i) & 1)) r.threes++;
            }
        }
    }

    struct Cand {
        int move;
        float raw;
        bool def_hint;
    };
    bitset<M> opp_four;
    if (depth == 0) opp_four = threats(3 - s, true).four;

    vector<Cand> all;
    all.reserve(M);
    for (int p = 0; p < M; p++) {
        if (board[p]) continue;
        int ta = rank[s][p].tier(), tb = rank[3 - s][p].tier();
        int sa = rank[s][p].score, sb = rank[3 - s][p].score;
        int x = p / N, y = p % N;
        int center_bonus = 22 - abs(2 * x - 11) - abs(2 * y - 11);
        float raw = 2.6f * max(ta, tb) + 0.7f * ta + 0.6f * tb +
                    0.55f * log1pf((float)(sa + sb)) + 0.04f * center_bonus;
        bool hint = (depth == 0) && (rank[3 - s][p].wins > 0 || rank[3 - s][p].threes > 0 || opp_four[p]);
        all.push_back({p, raw, hint});
    }
    if (all.empty()) {
        pool[idx].expanded = true;
        return;
    }

    sort(all.begin(), all.end(), [](const Cand &a, const Cand &b) {
        return a.raw == b.raw ? a.move < b.move : a.raw > b.raw;
    });

    int width = (depth == 0) ? 24 : (depth <= 2 ? 14 : 10);
    int keep = min<int>(width, all.size());
    vector<Cand> chosen(all.begin(), all.begin() + keep);

    if (depth == 0 && opp_four.any()) {
        for (size_t i = keep; i < all.size() && chosen.size() < 36; i++) {
            if (all[i].def_hint) chosen.push_back(all[i]);
        }
    }

    float max_raw = chosen[0].raw;
    for (const auto &c : chosen) max_raw = max(max_raw, c.raw);
    float sum_exp = 0.0f;
    vector<float> probs(chosen.size());
    for (size_t i = 0; i < chosen.size(); i++) {
        probs[i] = expf((chosen[i].raw - max_raw) / 2.2f);
        sum_exp += probs[i];
    }
    pool[idx].edges.reserve(chosen.size());
    for (size_t i = 0; i < chosen.size(); i++) {
        pool[idx].edges.push_back({chosen[i].move, probs[i] / sum_exp, -1});
    }
    pool[idx].expanded = true;
}
}  // namespace

extern "C" int puct_move(const char *cells, int side) {
    position(cells);
    auto own_win = threats(side, false).win;
    if (own_win.any()) return first_point(own_win);
    auto opp_win = threats(3 - side, false).win;
    if (opp_win.any()) return first_point(opp_win);

    auto start = Clock::now();
    deadline = start + chrono::milliseconds(100);
    stopped = false;

    auto direct = vcf(side, 7);
    if (direct.second && !stopped) return direct.first;
    if (stopped) {
        auto cands = candidates(side);
        return cands.empty() ? -1 : cands[0];
    }

    vector<Node> pool;
    pool.reserve(20000);
    pool.push_back(Node{});
    pool[0].side = side;
    expand_node(pool, 0, 0);
    if (pool[0].edges.empty()) return -1;
    if (pool[0].edges.size() == 1) return pool[0].edges[0].move;

    pool[0].visits = 1;
    pool[0].value_sum = value(side, learned[side - 1]);

    constexpr int MAX_SIMS = 1400;
    for (int sim = 0; sim < MAX_SIMS; sim++) {
        if (Clock::now() >= deadline || pool[0].status != UNKNOWN) break;

        int cur = 0;
        int depth = 0;
        vector<pair<int, int>> path;
        vector<pair<int, int>> played;
        float leaf_val = 0.0f;
        bool aborted = false;

        while (true) {
            if (pool[cur].status != UNKNOWN) {
                leaf_val = (pool[cur].status == PROVEN_WIN) ? 1.0f : -1.0f;
                break;
            }
            int s = pool[cur].side;
            if (!pool[cur].expanded) {
                auto own_w = threats(s, false).win;
                if (own_w.any()) {
                    pool[cur].status = PROVEN_WIN;
                    leaf_val = 1.0f;
                    break;
                }
                auto opp_w = threats(3 - s, false).win;
                if (opp_w.count() > 1) {
                    pool[cur].status = PROVEN_LOSS;
                    leaf_val = -1.0f;
                    break;
                }
                if (opp_w.none()) {
                    auto v_res = vcf(s, 5);
                    if (stopped) {
                        aborted = true;
                        break;
                    }
                    if (v_res.second) {
                        pool[cur].status = PROVEN_WIN;
                        leaf_val = 1.0f;
                        break;
                    }
                }
                if (stones[1] + stones[2] == M) {
                    leaf_val = 0.0f;
                    break;
                }
                expand_node(pool, cur, depth);
                leaf_val = value(s, learned[side - 1]);
                break;
            }

            const auto &edges = pool[cur].edges;
            if (edges.empty()) {
                leaf_val = 0.0f;
                break;
            }
            float parent_q = pool[cur].visits > 0 ? pool[cur].value_sum / pool[cur].visits : 0.0f;
            float fpu = (cur == 0) ? -0.1f : (parent_q - 0.25f);
            float sqrt_n = sqrtf((float)max(1, pool[cur].visits));

            int best_e = -1;
            float best_uct = -1e9f;
            bool proven_win = false;

            for (int i = 0; i < (int)edges.size(); i++) {
                int cid = edges[i].child;
                if (cid >= 0) {
                    if (pool[cid].status == PROVEN_LOSS) {
                        pool[cur].status = PROVEN_WIN;
                        leaf_val = 1.0f;
                        proven_win = true;
                        break;
                    }
                    if (pool[cid].status == PROVEN_WIN) continue;
                }
                int cv = (cid >= 0) ? pool[cid].visits : 0;
                float q = (cid >= 0 && cv > 0) ? (-pool[cid].value_sum / cv) : fpu;
                float uct = q + 1.6f * edges[i].prior * sqrt_n / (1.0f + cv);
                if (uct > best_uct) {
                    best_uct = uct;
                    best_e = i;
                }
            }

            if (proven_win) break;
            if (best_e < 0) {
                pool[cur].status = PROVEN_LOSS;
                leaf_val = -1.0f;
                break;
            }

            int mv = edges[best_e].move;
            change(mv, s, 1);
            played.push_back({mv, s});
            path.push_back({cur, best_e});

            if (pool[cur].edges[best_e].child < 0) {
                int cid = (int)pool.size();
                pool.push_back(Node{});
                pool[cid].side = 3 - s;
                pool[cur].edges[best_e].child = cid;
            }
            cur = pool[cur].edges[best_e].child;
            depth++;
        }

        for (int i = (int)played.size() - 1; i >= 0; i--) {
            change(played[i].first, played[i].second, -1);
        }
        if (aborted) break;

        pool[cur].visits++;
        pool[cur].value_sum += leaf_val;

        for (int i = (int)path.size() - 1; i >= 0; i--) {
            leaf_val = -leaf_val;
            int pnode = path[i].first;
            bool any_loss = false;
            bool all_win = pool[pnode].expanded && !pool[pnode].edges.empty();
            for (const auto &e : pool[pnode].edges) {
                if (e.child < 0) {
                    all_win = false;
                } else {
                    if (pool[e.child].status == PROVEN_LOSS) {
                        any_loss = true;
                        break;
                    }
                    if (pool[e.child].status != PROVEN_WIN) all_win = false;
                }
            }
            if (any_loss) {
                pool[pnode].status = PROVEN_WIN;
                leaf_val = 1.0f;
            } else if (all_win) {
                pool[pnode].status = PROVEN_LOSS;
                leaf_val = -1.0f;
            }
            pool[pnode].visits++;
            pool[pnode].value_sum += leaf_val;
        }
    }

    int best_move = pool[0].edges[0].move;
    int best_visits = -1;
    float best_q = -1e9f;
    bool has_non_losing = false;

    for (const auto &e : pool[0].edges) {
        if (e.child >= 0 && pool[e.child].status == PROVEN_LOSS) return e.move;
        if (e.child < 0 || pool[e.child].status != PROVEN_WIN) has_non_losing = true;
    }

    for (const auto &e : pool[0].edges) {
        int cid = e.child;
        if (has_non_losing && cid >= 0 && pool[cid].status == PROVEN_WIN) continue;
        int cv = (cid >= 0) ? pool[cid].visits : 0;
        float q = (cid >= 0 && cv > 0) ? (-pool[cid].value_sum / cv) : -1e8f;
        if (cv > best_visits || (cv == best_visits && q > best_q)) {
            best_visits = cv;
            best_q = q;
            best_move = e.move;
        }
    }
    return best_move;
}
