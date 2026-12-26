// Bidirectional Proof-Number VCT Solver + Zobrist TT Iterative PVS (Killer/History/LMR).
#include "../candidate_engine.cpp"

namespace {
constexpr int INF_PN = 10000000;
constexpr int TT_SIZE = 1 << 18;
constexpr int MAX_PLY = 32;

uint64_t zob[M][3];
bool zob_ready = false;
uint64_t cur_hash = 0;

inline uint64_t splitmix64(uint64_t &x) {
    uint64_t z = (x += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}

void init_zobrist() {
    if (zob_ready) return;
    uint64_t seed = 20261205ULL;
    for (int p = 0; p < M; p++) {
        zob[p][0] = 0;
        zob[p][1] = splitmix64(seed);
        zob[p][2] = splitmix64(seed);
    }
    zob_ready = true;
}

inline void make_move(int p, int s) {
    cur_hash ^= zob[p][s];
    change(p, s, 1);
}

inline void unmake_move(int p, int s) {
    change(p, s, -1);
    cur_hash ^= zob[p][s];
}

inline int add_cap(int a, int b) {
    long long s = (long long)a + b;
    return s >= INF_PN ? INF_PN : (int)s;
}

inline bool aligned4(int a, int b) {
    int x1 = a / N, y1 = a % N, x2 = b / N, y2 = b % N;
    int dx = x2 - x1, dy = y2 - y1;
    if (max(abs(dx), abs(dy)) > 4) return false;
    return dx == 0 || dy == 0 || abs(dx) == abs(dy);
}

void compute_rank(Rank (&rank)[3][M]) {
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
}

pii vcf_witness(int s, int dep, bitset<M> &witness) {
    Threat own = threats(s, true);
    if (own.win.any()) {
        int p = first_point(own.win);
        witness.set(p);
        return {p, 1};
    }
    if (dep < 3 || own.four.none()) return {-1, 0};
    auto danger = threats(3 - s, false).win;
    if (danger.count() > 1) return {-1, 0};
    if (danger.any()) own.four &= danger;

    pii best = {-1, 0};
    bitset<M> best_wit;
    for (int p = 0; p < M; p++) {
        if (!own.four[p]) continue;
        if (Clock::now() >= deadline) {
            stopped = true;
            break;
        }
        change(p, s, 1);
        auto win = threats(s, false).win;
        int len = 0;
        bitset<M> sub_wit;
        if (win.count() > 1) {
            len = 3;
            sub_wit |= win;
        } else if (win.any() && dep >= 5) {
            int q = first_point(win);
            change(q, 3 - s, 1);
            int next = vcf_witness(s, dep - 2, sub_wit).se;
            change(q, 3 - s, -1);
            if (next) {
                len = next + 2;
                sub_wit.set(q);
            }
        }
        change(p, s, -1);
        if (stopped) break;
        if (len) {
            sub_wit.set(p);
            if (len == 3) {
                witness |= sub_wit;
                return {p, len};
            }
            if (!best.se || len < best.se) {
                best = {p, len};
                best_wit = sub_wit;
            }
        }
    }
    if (best.se) witness |= best_wit;
    return best;
}

struct PnsNode {
    int parent = -1;
    int first_child = -1;
    int num_children = 0;
    int move = -1;
    int quiet_left = 0;
    int depth = 0;
    bool is_or = true;
    bool expanded = false;
    int pn = 1;
    int dn = 1;
    bitset<M> leaf_wit;
};

void expand_pns(vector<PnsNode> &nodes, int idx, int att, int max_depth) {
    int def = 3 - att;
    bool is_or = nodes[idx].is_or;
    int depth = nodes[idx].depth;
    int qleft = nodes[idx].quiet_left;

    vector<pair<int, int>> children;

    if (is_or) {
        auto own = threats(att, true);
        if (own.win.any()) {
            nodes[idx].pn = 0;
            nodes[idx].dn = INF_PN;
            nodes[idx].leaf_wit = own.win;
            nodes[idx].expanded = true;
            return;
        }
        auto danger = threats(def, false).win;
        if (danger.count() > 1) {
            nodes[idx].pn = INF_PN;
            nodes[idx].dn = 0;
            nodes[idx].expanded = true;
            return;
        }
        if (depth >= max_depth) {
            bitset<M> wit;
            auto res = vcf_witness(att, 5, wit);
            if (stopped) return;
            if (res.se) {
                nodes[idx].pn = 0;
                nodes[idx].dn = INF_PN;
                nodes[idx].leaf_wit = wit;
            } else {
                nodes[idx].pn = INF_PN;
                nodes[idx].dn = 0;
            }
            nodes[idx].expanded = true;
            return;
        }

        Rank rank[3][M]{};
        compute_rank(rank);

        if (danger.any()) {
            int b = first_point(danger);
            if (own.four[b]) {
                change(b, att, 1);
                bool instant = threats(att, false).win.count() >= 2;
                change(b, att, -1);
                if (instant) {
                    int fc = (int)nodes.size();
                    nodes[idx].first_child = fc;
                    nodes[idx].num_children = 1;
                    nodes[idx].expanded = true;
                    nodes[idx].pn = 0;
                    nodes[idx].dn = INF_PN;
                    PnsNode ch;
                    ch.parent = idx;
                    ch.move = b;
                    ch.quiet_left = qleft;
                    ch.depth = depth + 1;
                    ch.is_or = false;
                    ch.pn = 0;
                    ch.dn = INF_PN;
                    nodes.push_back(ch);
                    return;
                }
                children.push_back({b, qleft});
            } else if (qleft > 0) {
                change(b, att, 1);
                auto res = vcf(att, 5);
                change(b, att, -1);
                if (stopped) return;
                if (res.se) children.push_back({b, qleft - 1});
            }
        } else {
            vector<int> fours;
            for (int p = 0; p < M; p++) {
                if (!board[p] && own.four[p]) fours.push_back(p);
            }
            sort(fours.begin(), fours.end(), [&](int a, int b) {
                int sa = rank[att][a].score + rank[def][a].score;
                int sb = rank[att][b].score + rank[def][b].score;
                return sa == sb ? a < b : sa > sb;
            });
            for (int p : fours) {
                change(p, att, 1);
                bool instant = threats(att, false).win.count() >= 2;
                change(p, att, -1);
                if (instant) {
                    int fc = (int)nodes.size();
                    nodes[idx].first_child = fc;
                    nodes[idx].num_children = 1;
                    nodes[idx].expanded = true;
                    nodes[idx].pn = 0;
                    nodes[idx].dn = INF_PN;
                    PnsNode ch;
                    ch.parent = idx;
                    ch.move = p;
                    ch.quiet_left = qleft;
                    ch.depth = depth + 1;
                    ch.is_or = false;
                    ch.pn = 0;
                    ch.dn = INF_PN;
                    nodes.push_back(ch);
                    return;
                }
                children.push_back({p, qleft});
            }

            if (qleft > 0) {
                vector<int> quiet_cands;
                for (int p = 0; p < M; p++) {
                    if (!board[p] && !own.four[p]) quiet_cands.push_back(p);
                }
                int keep = min<int>(14, quiet_cands.size());
                auto qkey = [&](int p) {
                    return array<int, 4>{rank[att][p].threes > 0 ? 1 : 0, rank[att][p].tier(),
                                         rank[att][p].score + rank[def][p].score, -p};
                };
                partial_sort(quiet_cands.begin(), quiet_cands.begin() + keep, quiet_cands.end(),
                             [&](int a, int b) { return qkey(a) > qkey(b); });
                quiet_cands.resize(keep);

                for (int p : quiet_cands) {
                    change(p, att, 1);
                    auto res = vcf(att, 5);
                    change(p, att, -1);
                    if (stopped) return;
                    if (res.se) children.push_back({p, qleft - 1});
                }
            }
        }

        if (children.empty()) {
            nodes[idx].pn = INF_PN;
            nodes[idx].dn = 0;
            nodes[idx].expanded = true;
            return;
        }
    } else {
        auto att_win = threats(att, false).win;
        if (att_win.count() >= 2) {
            nodes[idx].pn = 0;
            nodes[idx].dn = INF_PN;
            nodes[idx].leaf_wit = att_win;
            nodes[idx].expanded = true;
            return;
        }
        if (att_win.count() == 1) {
            children.push_back({first_point(att_win), qleft});
        } else {
            bitset<M> wit;
            auto res = vcf_witness(att, 5, wit);
            if (stopped) return;
            if (!res.se) {
                nodes[idx].pn = INF_PN;
                nodes[idx].dn = 0;
                nodes[idx].expanded = true;
                return;
            }
            auto def_four = threats(def, true).four;
            Rank rank[3][M]{};
            compute_rank(rank);

            vector<int> defs;
            for (int q = 0; q < M; q++) {
                if (board[q]) continue;
                bool rel = wit[q] || def_four[q];
                if (!rel && res.se >= 5 && rank[def][q].score >= 25) {
                    for (int w = 0; w < M; w++) {
                        if (wit[w] && aligned4(q, w)) {
                            rel = true;
                            break;
                        }
                    }
                }
                if (rel) defs.push_back(q);
            }
            if (defs.empty()) {
                nodes[idx].pn = 0;
                nodes[idx].dn = INF_PN;
                nodes[idx].leaf_wit = wit;
                nodes[idx].expanded = true;
                return;
            }
            auto dkey = [&](int q) {
                return array<int, 5>{wit[q] ? 1 : 0, def_four[q] ? 1 : 0, rank[def][q].tier(),
                                     rank[def][q].score + rank[att][q].score, -q};
            };
            int cap = min<int>(16, defs.size());
            partial_sort(defs.begin(), defs.begin() + cap, defs.end(),
                         [&](int a, int b) { return dkey(a) > dkey(b); });
            defs.resize(cap);
            for (int q : defs) children.push_back({q, qleft});
        }
    }

    int fc = (int)nodes.size();
    nodes[idx].first_child = fc;
    nodes[idx].num_children = (int)children.size();
    nodes[idx].expanded = true;
    int new_pn = is_or ? INF_PN : 0;
    int new_dn = is_or ? 0 : INF_PN;

    for (auto [mv, nq] : children) {
        PnsNode ch;
        ch.parent = idx;
        ch.move = mv;
        ch.quiet_left = nq;
        ch.depth = depth + 1;
        ch.is_or = !is_or;
        ch.pn = 1;
        ch.dn = 1;
        nodes.push_back(ch);
        if (is_or) {
            new_pn = min(new_pn, 1);
            new_dn = add_cap(new_dn, 1);
        } else {
            new_pn = add_cap(new_pn, 1);
            new_dn = min(new_dn, 1);
        }
    }
    nodes[idx].pn = new_pn;
    nodes[idx].dn = new_dn;
}

struct VctResult {
    bool proven = false;
    bool disproven = false;
    int move = -1;
    vector<PnsNode> tree;
};

VctResult solve_vct(int att, int max_depth, int max_quiet, int max_nodes, int budget_ms,
                    Clock::time_point hard_end) {
    int def = 3 - att;
    auto now = Clock::now();
    deadline = min(hard_end, now + chrono::milliseconds(budget_ms));
    stopped = false;

    vector<PnsNode> nodes;
    nodes.reserve(min(max_nodes + 64, 12000));
    PnsNode root;
    root.is_or = true;
    root.quiet_left = max_quiet;
    root.depth = 0;
    nodes.push_back(root);

    while (!stopped && (int)nodes.size() < max_nodes && nodes[0].pn > 0 && nodes[0].dn > 0) {
        if (Clock::now() >= deadline) {
            stopped = true;
            break;
        }
        int cur = 0;
        vector<pair<int, int>> played;
        while (nodes[cur].expanded && nodes[cur].num_children > 0) {
            int best_c = -1;
            int fc = nodes[cur].first_child, nc = nodes[cur].num_children;
            if (nodes[cur].is_or) {
                for (int i = 0; i < nc; i++) {
                    if (nodes[fc + i].pn == nodes[cur].pn) {
                        best_c = fc + i;
                        break;
                    }
                }
            } else {
                for (int i = 0; i < nc; i++) {
                    if (nodes[fc + i].dn == nodes[cur].dn) {
                        best_c = fc + i;
                        break;
                    }
                }
            }
            if (best_c < 0) break;
            int s = nodes[cur].is_or ? att : def;
            change(nodes[best_c].move, s, 1);
            played.push_back({nodes[best_c].move, s});
            cur = best_c;
        }
        expand_pns(nodes, cur, att, max_depth);
        for (int i = (int)played.size() - 1; i >= 0; i--) {
            change(played[i].first, played[i].second, -1);
        }
        if (stopped) break;

        int p = nodes[cur].parent;
        while (p >= 0) {
            int fc = nodes[p].first_child, nc = nodes[p].num_children;
            int new_pn = nodes[p].is_or ? INF_PN : 0;
            int new_dn = nodes[p].is_or ? 0 : INF_PN;
            for (int i = 0; i < nc; i++) {
                const PnsNode &ch = nodes[fc + i];
                if (nodes[p].is_or) {
                    new_pn = min(new_pn, ch.pn);
                    new_dn = add_cap(new_dn, ch.dn);
                } else {
                    new_pn = add_cap(new_pn, ch.pn);
                    new_dn = min(new_dn, ch.dn);
                }
            }
            if (new_pn == nodes[p].pn && new_dn == nodes[p].dn) break;
            nodes[p].pn = new_pn;
            nodes[p].dn = new_dn;
            p = nodes[p].parent;
        }
    }

    VctResult res;
    if (nodes[0].pn == 0) {
        res.proven = true;
        if (nodes[0].num_children > 0) {
            for (int i = 0; i < nodes[0].num_children; i++) {
                const PnsNode &ch = nodes[nodes[0].first_child + i];
                if (ch.pn == 0) {
                    res.move = ch.move;
                    break;
                }
            }
        } else if (nodes[0].leaf_wit.any()) {
            res.move = first_point(nodes[0].leaf_wit);
        }
        res.tree = std::move(nodes);
    } else if (nodes[0].dn == 0 && !stopped) {
        res.disproven = true;
    }
    return res;
}

void collect_threat_zone(const vector<PnsNode> &tree, int idx, bitset<M> &zone, bitset<M> &att_moves) {
    const PnsNode &nd = tree[idx];
    zone |= nd.leaf_wit;
    if (!nd.expanded || nd.num_children == 0) return;
    if (nd.is_or) {
        for (int i = 0; i < nd.num_children; i++) {
            int c = nd.first_child + i;
            if (tree[c].pn == 0) {
                zone.set(tree[c].move);
                att_moves.set(tree[c].move);
                collect_threat_zone(tree, c, zone, att_moves);
                break;
            }
        }
    } else {
        for (int i = 0; i < nd.num_children; i++) {
            int c = nd.first_child + i;
            zone.set(tree[c].move);
            collect_threat_zone(tree, c, zone, att_moves);
        }
    }
}

struct TTEntry {
    uint64_t key = 0;
    float score = 0.0f;
    int8_t depth = -1;
    uint8_t flag = 0;  // 0 empty, 1 exact, 2 lower, 3 upper
    int16_t best_move = -1;
};

TTEntry tt[TT_SIZE];
int killer[MAX_PLY][2];
int hist_score[3][M];

float pvs(int s, int dep, int ply, float alpha, float beta, int &best_move, int root_side,
          const vector<int> *root_override) {
    if (Clock::now() >= deadline) {
        stopped = true;
        return 0.0f;
    }
    if (stones[1] + stones[2] == M) return 0.0f;

    auto [vp, vlen] = vcf(s, 5);
    if (stopped) return 0.0f;
    if (vlen) {
        best_move = vp;
        return INF - ply - vlen;
    }

    auto danger = threats(3 - s, false).win;
    int block = first_point(danger);
    if (danger.count() > 1) {
        best_move = block;
        return -INF + ply + 2;
    }

    if (dep <= 0 && block < 0) return value(s, learned[root_side - 1]);

    uint64_t key = cur_hash ^ (s == 2 ? 0x517cc1b727220a95ULL : 0ULL);
    TTEntry &entry = tt[key & (TT_SIZE - 1)];
    int tt_move = -1;
    float orig_alpha = alpha;

    if (entry.key == key && entry.flag != 0) {
        tt_move = entry.best_move;
        if (!root_override && entry.depth >= dep) {
            float sc = entry.score;
            if (sc > 900.0f) sc -= ply;
            else if (sc < -900.0f) sc += ply;
            if (entry.flag == 1) {
                best_move = tt_move;
                return sc;
            }
            if (entry.flag == 2) alpha = max(alpha, sc);
            else if (entry.flag == 3) beta = min(beta, sc);
            if (alpha >= beta) {
                best_move = tt_move;
                return sc;
            }
        }
    }

    vector<int> moves;
    int tier_of[M]{};
    if (root_override && ply == 0) {
        moves = *root_override;
        if (tt_move >= 0) {
            auto it = find(moves.begin(), moves.end(), tt_move);
            if (it != moves.end()) iter_swap(moves.begin(), it);
        }
    } else if (block >= 0) {
        moves = {block};
    } else {
        Rank rank[3][M]{};
        compute_rank(rank);
        array<int, 7> mkey[M];
        for (int p = 0; p < M; p++) {
            if (board[p]) continue;
            int ta = rank[s][p].tier(), tb = rank[3 - s][p].tier();
            tier_of[p] = max(ta, tb);
            int is_tt = (p == tt_move) ? 1 : 0;
            int is_kill = (ply < MAX_PLY && (p == killer[ply][0] || p == killer[ply][1])) ? 1 : 0;
            mkey[p] = {is_tt, max(ta, tb), ta, tb,
                       rank[s][p].score + rank[3 - s][p].score + is_kill * 150 + min(hist_score[s][p], 500),
                       -p, 0};
            moves.push_back(p);
        }
        int width = min<int>(ply == 0 ? 14 : 12, moves.size());
        partial_sort(moves.begin(), moves.begin() + width, moves.end(),
                     [&](int a, int b) { return mkey[a] > mkey[b]; });
        moves.resize(width);
    }

    if (moves.empty()) return 0.0f;

    float best = -INF;
    int local_best = moves[0];
    int next_dep = block >= 0 ? dep : dep - 1;

    for (size_t idx = 0; idx < moves.size(); idx++) {
        int q = moves[idx];
        int child_best = -1;
        make_move(q, s);
        float sc;
        if (idx == 0) {
            sc = -pvs(3 - s, next_dep, ply + 1, -beta, -alpha, child_best, root_side, nullptr);
        } else {
            int r = (block < 0 && next_dep >= 3 && idx >= 5 && tier_of[q] < 2) ? 1 : 0;
            sc = -pvs(3 - s, next_dep - r, ply + 1, -alpha - 1e-4f, -alpha, child_best, root_side, nullptr);
            if (!stopped && sc > alpha && (r > 0 || sc < beta)) {
                sc = -pvs(3 - s, next_dep, ply + 1, -beta, -alpha, child_best, root_side, nullptr);
            }
        }
        unmake_move(q, s);
        if (stopped) return 0.0f;

        if (sc > best) {
            best = sc;
            local_best = q;
        }
        if (sc > alpha) alpha = sc;
        if (alpha >= beta) {
            if (ply < MAX_PLY && block < 0 && killer[ply][0] != q) {
                killer[ply][1] = killer[ply][0];
                killer[ply][0] = q;
            }
            hist_score[s][q] = min(hist_score[s][q] + max(1, dep) * max(1, dep), 10000);
            break;
        }
    }

    best_move = local_best;
    if (!root_override) {
        float store = best;
        if (store > 900.0f) store += ply;
        else if (store < -900.0f) store -= ply;
        entry.key = key;
        entry.score = store;
        entry.depth = (int8_t)min(dep, 127);
        entry.best_move = (int16_t)local_best;
        entry.flag = best <= orig_alpha ? 3 : (best >= beta ? 2 : 1);
    }
    return best;
}
}  // namespace

extern "C" int pns_move(const char *cells, int side) {
    init_zobrist();
    position(cells);
    cur_hash = 0;
    for (int p = 0; p < M; p++) {
        if (board[p]) cur_hash ^= zob[p][board[p]];
    }

    auto own_win = threats(side, false).win;
    if (own_win.any()) return first_point(own_win);
    auto opp_win = threats(3 - side, false).win;
    if (opp_win.any()) return first_point(opp_win);

    auto start = Clock::now();
    auto hard_end = start + chrono::milliseconds(115);

    deadline = min(hard_end, start + chrono::milliseconds(20));
    stopped = false;
    auto direct = vcf(side, 7);
    if (direct.second && !stopped) return direct.first;

    // Stage 1a: Attacker PNS-VCT
    auto own_vct = solve_vct(side, 13, 2, 10000, 28, hard_end);
    if (own_vct.proven && own_vct.move >= 0) return own_vct.move;

    // Stage 1b: Opponent PNS-VCT + Threat Zone Defense
    vector<int> surviving;
    auto opp_vct = solve_vct(3 - side, 13, 2, 10000, 30, hard_end);
    if (opp_vct.proven) {
        bitset<M> zone, att_moves;
        collect_threat_zone(opp_vct.tree, 0, zone, att_moves);
        zone |= threats(side, true).four;

        Rank rank[3][M]{};
        compute_rank(rank);
        for (int q = 0; q < M; q++) {
            if (board[q] || zone[q]) continue;
            if (rank[side][q].score < 25 && rank[3 - side][q].score < 25) continue;
            for (int m = 0; m < M; m++) {
                if (att_moves[m] && aligned4(q, m)) {
                    zone.set(q);
                    break;
                }
            }
        }

        vector<int> zone_moves, other_moves;
        for (int q = 0; q < M; q++) {
            if (board[q]) continue;
            if (zone[q]) zone_moves.push_back(q);
            else other_moves.push_back(q);
        }
        auto skey = [&](int q) {
            return array<int, 3>{rank[3 - side][q].tier() + rank[side][q].tier(),
                                 rank[3 - side][q].score + rank[side][q].score, -q};
        };
        sort(zone_moves.begin(), zone_moves.end(), [&](int a, int b) { return skey(a) > skey(b); });
        sort(other_moves.begin(), other_moves.end(), [&](int a, int b) { return skey(a) > skey(b); });

        vector<int> maybe_surviving;
        auto verify_end = min(hard_end, Clock::now() + chrono::milliseconds(48));
        auto try_list = [&](const vector<int> &cands, int limit) {
            for (int i = 0; i < (int)cands.size() && i < limit; i++) {
                if (Clock::now() >= verify_end) break;
                int q = cands[i];
                change(q, side, 1);
                auto own_w = threats(side, false).win;
                int state = 0;  // 1=disproven safe, 0=inconclusive, -1=proven losing
                if (own_w.any()) {
                    if (own_w.count() >= 2) {
                        state = 1;
                    } else {
                        int r = first_point(own_w);
                        change(r, 3 - side, 1);
                        auto ref = solve_vct(3 - side, 11, 2, 12000, 12, verify_end);
                        change(r, 3 - side, -1);
                        state = ref.proven ? -1 : (ref.disproven ? 1 : 0);
                    }
                } else {
                    auto ref = solve_vct(3 - side, 11, 2, 12000, 12, verify_end);
                    state = ref.proven ? -1 : (ref.disproven ? 1 : 0);
                }
                change(q, side, -1);
                if (state == 1) {
                    surviving.push_back(q);
                    if ((int)surviving.size() >= 8) break;
                } else if (state == 0 && (int)maybe_surviving.size() < 8) {
                    maybe_surviving.push_back(q);
                }
            }
        };
        try_list(zone_moves, 36);
        if (surviving.empty()) try_list(other_moves, 16);
        if (surviving.empty()) surviving = std::move(maybe_surviving);
        if (surviving.size() == 1) return surviving[0];
    }

    // Stage 2: Zobrist TT Iterative Deepening PVS
    memset(killer, -1, sizeof(killer));
    memset(hist_score, 0, sizeof(hist_score));
    if (Clock::now() >= hard_end) {
        if (!surviving.empty()) return surviving[0];
        auto cands = candidates(side);
        return cands.empty() ? -1 : cands[0];
    }

    deadline = hard_end;
    stopped = false;
    int best_move = !surviving.empty() ? surviving[0] : candidates(side)[0];
    const vector<int> *override_ptr = surviving.empty() ? nullptr : &surviving;

    for (int dep = 2; dep <= 10; dep += 2) {
        if (Clock::now() >= deadline) break;
        int cur_best = -1;
        pvs(side, dep, 0, -INF, INF, cur_best, side, override_ptr);
        if (stopped) break;
        if (cur_best >= 0) best_move = cur_best;
    }
    return best_move;
}
