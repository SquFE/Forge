// Experimental search profiles share the complete submission search and evaluator.
#define main submission_main
#define CANDIDATE_EXPERIMENT
#include "../submission/policyRound8.cpp"
#undef main
#include <fstream>

int trial_rule=0;
int trial_width=8;
static int root_stones=0;
static Net learned[2];
static long long used[3];

static array<int,3> reply_pressure(int side)
{
    // Count next-move forks and forcing points for the opponent after our move.
    Rank next[M]{};
    for(const Line &line:lines){
        const Shape &v=shape(line,side);
        for(int i=0;i<line.n;i++){
            Rank &r=next[line.p[i]];
            r.wins+=v.reply[i];
            r.threes+=(!v.reply[i] && ((v.three>>i)&1));
        }
    }
    array<int,3> risk{};
    for(int p=0;p<M;p++) if(!board[p]){
        const Rank &r=next[p];
        if(r.wins>=2) risk[0]++;
        if((r.wins && r.threes) || r.threes>=2) risk[1]++;
        if(r.wins) risk[2]++;
    }
    return risk;
}

vector<int> trial_candidates(int side,const Rank (&rank)[3][M])
{
    vector<int> moves;
    array<int,5> key[M];
    for(int p=0;p<M;p++) if(!board[p]){
        int a=rank[side][p].tier(), b=rank[3-side][p].tier();
        bool defensive=trial_rule==1;
        key[p]={max(a,b),defensive?b:a,defensive?a:b,
                rank[side][p].score+rank[3-side][p].score,-p};
        moves.push_back(p);
    }
    int width=min<int>(trial_width,moves.size());
    auto ordering=[&](int a,int b){return key[a]>key[b];};
    if(trial_rule==3 && stones[1]+stones[2]==root_stones){
        array<int,5> safety[M];
        for(int p:moves){
            change(p,side,1);
            auto risk=reply_pressure(3-side);
            int length=vcf(3-side,5).second;
            // A forcing four gives us the initiative unless the opponent has a winning reply.
            bool forcing=threats(side,false).win.any();
            safety[p]={length?-1:0,length,forcing?0:-risk[0],forcing?0:-risk[1],forcing?0:-risk[2]};
            change(p,side,-1);
        }
        partial_sort(moves.begin(),moves.begin()+width,moves.end(),[&](int a,int b){
            return safety[a]==safety[b]?ordering(a,b):safety[a]>safety[b];
        });
    }else if(trial_rule>=2){
        int reserved=max(1,width/3);
        auto defense=[&](int p){return make_pair(rank[3-side][p].tier(),rank[3-side][p].score);};
        partial_sort(moves.begin(),moves.begin()+reserved,moves.end(),[&](int a,int b){
            return defense(a)==defense(b)?ordering(a,b):defense(a)>defense(b);
        });
        partial_sort(moves.begin()+reserved,moves.begin()+width,moves.end(),ordering);
        sort(moves.begin(),moves.begin()+width,ordering);
    }else partial_sort(moves.begin(),moves.begin()+width,moves.end(),ordering);
    moves.resize(width);
    return moves;
}

extern "C" {
void setup(){init();}
int weights(const char *path){
    ifstream in(path,ios::binary);
    return bool(in.read(reinterpret_cast<char*>(learned),sizeof(learned)));
}
void position(const char *cells){
    for(int p=0;p<M;p++) if(board[p]) change(p,board[p],-1);
    for(int p=0;p<M;p++) if(cells[p]!='0') change(p,cells[p]-'0',1);
    used[1]=used[2]=0;
}
void inputs(int side,float *out){features(side,out);}
int place(int p,int side){
    if(p<0 || p>=M || board[p]) return -1;
    change(p,side,1);
    for(auto [id,index]:belong[p]){
        int m=lines[id].mask[side];
        if(m&(m>>1)&(m>>2)&(m>>3)&(m>>4)) return side;
    }
    return 0;
}
int shortlist(int side,int rule,int width,int *out){
    trial_rule=rule;trial_width=width;root_stones=stones[1]+stones[2];
    deadline=Clock::time_point::max();stopped=false;
    auto list=candidates(side);
    copy(list.begin(),list.end(),out);
    return list.size();
}
int choose(int side,int rule,int depth,int width,int trained,int *completed){
    trial_rule=rule;trial_width=width;root_stones=stones[1]+stones[2];
    auto start=Clock::now();
    int left=(M-root_stones+1)/2;
    deadline=start+chrono::milliseconds(clamp((85000-used[side])/max(1,left),1LL,1750LL));
    stopped=false;*completed=0;
    int move=first_point(threats(side,false).win);
    if(move<0) move=first_point(threats(3-side,false).win);
    if(move<0) move=candidates(side)[0];
    for(int d=2;d<=depth;d+=2){
        int best=-1;
        dfs(side,d,0,-INF,INF,best,trained?learned[side-1]:net[side-1]);
        if(stopped) break;
        if(best>=0) move=best;
        *completed=d;
    }
    used[side]+=chrono::duration_cast<chrono::milliseconds>(Clock::now()-start).count()+1;
    return move;
}
}
