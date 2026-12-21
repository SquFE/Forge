// Appended to an isolated training build of the standalone engine.
extern "C" void setup(float *dst) {
    static_assert(sizeof(Model)==1617*sizeof(float));
    memcpy(dst,&model,sizeof(Model));
    init();
}
extern "C" void resetGame(){startGame();}
extern "C" void put(int p,int s){toggle(p,s);}
extern "C" int step(int s,int zero,float *x,float *a,float *mask,float *pi,float *value) {
    us=s;
    Danger d(s);
    if(d.win>=0) return d.win;
    if(d.blocks) return d.block;
    if(d.fork>=0) return d.fork;

    inputs(s,x);
    rejected.reset();
    fill_n(rootBonus,M,0.f);
    memset(historyScore,0,sizeof historyScore);
    if(zero){
        for(int p=0;p<M;++p) {
            mask[p]=board[p]?-1e6f:0.f;
            for(int r=0;r<2;++r) copy_n(at(r?3-s:s,p).feature,F,a+r*F);
            auto z=joint(s,p);
            copy_n(z.begin(),4,a+2*F);
            a+=2*F+4;
        }
        tree.clear();tree.reserve(161);tree.emplace_back();
        for(int i=0;i<160 && !tree[0].status;++i) simulate(0,s,0);
        int proof=-1;
        for(auto &e:tree[0].edges) if(e.child>=0){
            auto &c=tree[e.child];
            if(c.status<0) proof=e.move;
            if(c.status!=1) pi[e.move]=float(c.visits);
            rootBonus[e.move]=1.3f*log1pf(c.visits)-2*c.q();
        }
        if(proof>=0){fill_n(pi,M,0.f);pi[proof]=1;}
    }
    until(Clock::now()+chrono::milliseconds(12));
    int best=-1;
    for(int depth=1;depth<=3;++depth){
        int q=-1;
        int v=pvs(s,depth,0,-WIN,WIN,q);
        if(stopped) break;
        best=q;
        *value=clamp(v/4000.f,-1.f,1.f);
        if(abs(v)>WIN-512) break;
    }
    if(best<0) return choose(s,5); // No target for an interrupted root.
    return best;
}
