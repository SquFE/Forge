#define main forge_main
#include "../../../submission/forge.cpp"
#undef main

static int ringOf[M], quadOf[M];
static inline int bucketOf(int g) {
    if (g <= 0) return 0;
    if (g <= 4) return 1;
    if (g <= 9) return 2;
    if (g == 10) return 3;
    return 4;
}

extern "C" void setup() {
    init();
    for (int p = 0; p < M; ++p) {
        int r = p / N, c = p % N;
        int d = max(abs(2 * r - 11), abs(2 * c - 11));
        ringOf[p] = d <= 3 ? 0 : d <= 7 ? 1 : 2;
        quadOf[p] = ((r >= 6) << 1) | (c >= 6);
    }
}

extern "C" uint64_t position(const unsigned char *moves, int n) {
    clearBoard();
    for (int i = 0; i < n; ++i) toggle(moves[i], 1 + i % 2);
    return hashKey;
}

static void inputs_v3(int s, float *x) {
    fill(x, x + 116, 0.f);
    int op = 3 - s;
    int active = 0;
    int qMy[4] = {}, qOp[4] = {};
    int mxMy = 0, mxOp = 0, mxBoth = 0, tMy = 0, tOp = 0;
    for (int p = 0; p < M; ++p) {
        int rg = ringOf[p];
        if (board[p]) {
            if (board[p] == s) ++x[94 + rg];
            else ++x[97 + rg];
            continue;
        }
        const auto &a = at(s, p);
        const auto &b = at(op, p);
        int ga = a.group, gb = b.group;
        if (!(ga | gb)) continue;
        ++active;
        float cw = center[p] / 22.f;
        int qd = quadOf[p];
        if (ga) {
            ++x[(ga - 1) * 3 + rg];
            x[100] += cw;
            ++qMy[qd];
            if (ga > mxMy) mxMy = ga;
            if (a.tier) { x[102] += cw; ++tMy; }
        }
        if (gb) {
            ++x[39 + (gb - 1) * 3 + rg];
            x[101] += cw;
            ++qOp[qd];
            if (gb > mxOp) mxOp = gb;
            if (b.tier) { x[103] += cw; ++tOp; }
        }
        if (ga && gb) {
            ++x[78 + (bucketOf(ga) - 1) * 4 + (bucketOf(gb) - 1)];
            if (ga + gb > mxBoth) mxBoth = ga + gb;
        }
    }
    x[100] /= 16.f;
    x[101] /= 16.f;
    x[102] /= 4.f;
    x[103] /= 4.f;
    float fill_ratio = countStones / 144.f;
    x[104] = fill_ratio;
    x[105] = fill_ratio * fill_ratio;
    x[106] = s == 1 ? 1.f : 0.f;
    x[107] = active / 144.f;

    int qMyMax = max({qMy[0], qMy[1], qMy[2], qMy[3]});
    int qMyMin = min({qMy[0], qMy[1], qMy[2], qMy[3]});
    int qOpMax = max({qOp[0], qOp[1], qOp[2], qOp[3]});
    int qOpMin = min({qOp[0], qOp[1], qOp[2], qOp[3]});
    x[108] = qMyMax / 16.f;
    x[109] = (qMyMax - qMyMin) / 16.f;
    x[110] = qOpMax / 16.f;
    x[111] = (qOpMax - qOpMin) / 16.f;
    x[112] = mxMy / 13.f;
    x[113] = mxOp / 13.f;
    x[114] = mxBoth / 26.f;
    x[115] = (tMy - tOp) / 8.f;
}

extern "C" int extract_v3(float *x, float *moves, float *mask) {
    int s = 1 + countStones % 2;
    for (int p = 0; p < M; ++p)
        if (!board[p] && (at(s, p).tier >= 5 || at(3 - s, p).tier == 6)) return 0;
    inputs_v3(s, x);
    for (int p = 0; p < M; ++p) {
        mask[p] = board[p] ? -1e6f : 0.f;
        const auto &a = at(s, p);
        const auto &b = at(3 - s, p);
        for (int j = 0; j < F; ++j) moves[j] = float(a.feature[j]);
        for (int j = 0; j < F; ++j) moves[F + j] = float(b.feature[j]);
        float cw = center[p] / 22.f;
        moves[36] = cw;
        moves[37] = cw * cw;
        moves[38] = float(a.group && b.group);
        moves[39] = float(a.tier && b.group);
        moves[40] = float(b.tier && a.group);
        moves[41] = float(a.tier && b.tier);
        moves[42] = float(a.tier >= 2 && b.tier >= 1);
        moves[43] = float(b.tier >= 2 && a.tier >= 1);
        moves += 44;
    }
    return 1;
}
