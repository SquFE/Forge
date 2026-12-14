#define main forge_main
#include "../../submission/forge.cpp"
#undef main

extern "C" void setup(){init();}
extern "C" uint64_t position(const unsigned char *moves,int n) {
    clearBoard();
    for(int i=0;i<n;++i) toggle(moves[i],1+i%2);
    return hashKey;
}
extern "C" int extract(float *x, float *moves, float *mask) {
    int s=1+countStones%2;
    for(int p=0;p<M;++p)
        if(!board[p] && (at(s,p).tier>=5 || at(3-s,p).tier==6)) return 0;
    inputs(s,x);
    for(int p=0;p<M;++p) {
        mask[p]=board[p]?-1e6f:0.f;
        for(int r=0;r<2;++r)
            copy_n(at(r?3-s:s,p).feature,F,moves+r*F);
        auto z=joint(s,p);
        copy_n(z.begin(),4,moves+2*F);
        moves+=2*F+4;
    }
    return 1;
}
extern "C" float prediction(float *scores) {
    int s=1+countStones%2;
    for(int p=0;p<M;++p) scores[p]=board[p]?-1e6f:policy(s,p);
    return evaluate(s);
}
