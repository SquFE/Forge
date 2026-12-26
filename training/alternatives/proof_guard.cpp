// Root tactical extension for the trained 6 x 10 player.
#include "../candidate_engine.cpp"

namespace {
struct Proof {int point=-1, length=0;};

// Omitted attacking moves only hide proofs. A quiet attack must survive every reply.
Proof attack(int side,int depth,int quiet){
    if(stopped || Clock::now()>=deadline){stopped=true;return {};}
    auto direct=vcf(side,depth);
    if(direct.second) return {direct.first,direct.second};
    if(stopped || depth<5 || !quiet) return {};
    auto danger=threats(3-side,false).win;
    if(danger.count()>1) return {};
    auto moves=danger.any()?vector<int>{first_point(danger)}:candidates(side);
    for(int p:moves){
        change(p,side,1);
        auto threat=threats(side,false).win;
        int length=0;
        if(threat.count()==1){
            int q=first_point(threat);
            change(q,3-side,1);
            length=attack(side,depth-2,quiet).length;
            change(q,3-side,-1);
        }else if(threat.none() && !threats(3-side,false).win.any()){
            auto pass=vcf(side,min(depth-2,5));
            if(pass.second){
                int worst=0;
                // Try the most obvious refutation first.
                for(int k=-1;k<M;k++){
                    int q=k<0?pass.first:k;
                    if(board[q] || (k>=0 && q==pass.first)) continue;
                    change(q,3-side,1);
                    int n=attack(side,depth-2,quiet-1).length;
                    change(q,3-side,-1);
                    if(!n){worst=0;break;}
                    worst=max(worst,n);
                }
                length=worst;
            }
        }
        change(p,side,-1);
        if(stopped) return {};
        if(length) return {p,length+2};
    }
    return {};
}
}
extern "C" int guard_move(int side){
    int completed=0;
    int best=choose(side,0,6,10,1,&completed);
    if(threats(side,false).win.any() || threats(3-side,false).win.any()) return best;
    auto start=Clock::now();
    deadline=start+chrono::milliseconds(min(180LL,max(1LL,85000-used[side])));
    stopped=false;trial_width=16;
    Proof own=attack(side,9,2);
    if(own.length) best=own.point;
    else if(!stopped){
        auto refuted=[&](int p){
            change(p,side,1);
            int length=attack(3-side,9,2).length;
            change(p,side,-1);
            return length;
        };
        if(refuted(best)){
            trial_width=M;
            auto all=candidates(side);
            trial_width=16;
            for(int q:all){
                if(q==best) continue;
                int loss=refuted(q);
                if(stopped) break;
                if(!loss){best=q;break;}
            }
        }
    }
    used[side]+=chrono::duration_cast<chrono::milliseconds>(Clock::now()-start).count()+1;
    return best;
}
