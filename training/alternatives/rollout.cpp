// Flat Monte Carlo with UCB1 allocation and tactical stochastic playouts.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <random>
#include <vector>
using namespace std;
namespace {
constexpr int N=12,M=N*N;
using Board=array<int,M>;
constexpr int dirs[4][2]={{0,1},{1,0},{1,1},{1,-1}};
bool inside(int x,int y){return x>=0 && y>=0 && x<N && y<N;}
int attack(const Board& b,int p,int s){
    int total=0;
    for(auto &d:dirs){
        int length=1,ends=0;
        for(int sign:{-1,1}){
            int x=p/N+sign*d[0],y=p%N+sign*d[1];
            while(inside(x,y) && b[x*N+y]==s){++length;x+=sign*d[0];y+=sign*d[1];}
            ends+=inside(x,y) && !b[x*N+y];
        }
        if(length>=5) return 1000000;
        const int weight[]={0,1,8,75,650};
        total+=weight[length]*ends*ends;
    }
    return total;
}
struct Move{int p,score;};
vector<Move> options(const Board &b,int s,int count){
    vector<Move> list;
    int block=-1;
    for(int p=0;p<M;p++) if(!b[p]){
        int a=attack(b,p,s),d=attack(b,p,3-s);
        if(a==1000000) return {{p,1000000}};
        if(d==1000000) block=p;
        list.push_back({p,5*a+4*d});
    }
    if(block>=0) return {{block,0}};
    int n=min<int>(count,list.size());
    partial_sort(list.begin(),list.begin()+n,list.end(),[](Move a,Move b){
        return a.score==b.score?a.p<b.p:a.score>b.score;
    });
    list.resize(n);return list;
}
}
extern "C" int rollout_move(const char *cells,int s){
    Board b{};uint32_t seed=2166136261u;
    for(int p=0;p<M;p++){b[p]=cells[p]-'0';seed=(seed^b[p])*16777619u;}
    mt19937 rng(seed);
    auto arms=options(b,s,12);
    if(arms.size()<2) return arms.empty()?-1:arms[0].p;
    vector<int> visits(arms.size());vector<double> sum(arms.size());
    for(int sim=0;sim<120;sim++){
        int i=sim;
        if(sim>=int(arms.size())){
            double best=-1e9;
            for(int j=0;j<int(arms.size());j++){
                double u=sum[j]/visits[j]+sqrt(1.4*log(sim+1)/visits[j]);
                if(u>best){i=j;best=u;}
            }
        }
        Board walk=b;walk[arms[i].p]=s;
        double result=0;
        for(int depth=0;depth<24;depth++){
            int side=depth%2?s:3-s;
            auto list=options(walk,side,3);
            if(list.empty()) break;
            if(list[0].score==1000000){result=side==s?1:-1;break;}
            int j=(list.size()>1 && rng()%100<22)?rng()%list.size():0;
            walk[list[j].p]=side;
        }
        visits[i]++;sum[i]+=result;
    }
    int j=max_element(visits.begin(),visits.end())-visits.begin();
    return arms[j].p;
}
