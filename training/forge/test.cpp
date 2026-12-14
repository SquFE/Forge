// Compile as a standalone test. No training artifacts required.
#define main engineMain
#include "../../submission/forge.cpp"
#undef main
#include <cassert>
#include <random>
#include <string>
#include <iostream>

bool five(int p,int s) {
    const int dr[]={1,0,1,1},dc[]={0,1,1,-1};
    for(int d=0;d<4;++d) {
        int n=1;
        for(int sign:{-1,1}) {
            for(int i=1;i<=4;++i) {
                int r=p/12+i*sign*dr[d],c=p%12+i*sign*dc[d];
                if(r<0 || r>=12 || c<0 || c>=12 || board[12*r+c]!=s) break;
                ++n;
            }
        }
        if(n>=5) return true;
    }
    return false;
}

Cells wins(int s) {
    Cells result;
    for(int p=0;p<M;++p) if(!board[p] && five(p,s)) result.set(p);
    return result;
}

void verify() {
    for(int s:{1,2}) {
        Cells w=wins(s);
        for(int p=0;p<M;++p) if(!board[p]) {
            assert(w[p]==(at(s,p).tier==6));
            if(w.any()) continue;
            int t=at(s,p).tier;
            Play move(p,s);
            size_t n=wins(s).count();
            assert((t==5)==(n>=2));
            assert((t==2 || t==4)==(n==1));
        }
    }
}

void regression() {
    mt19937 rng(1412);
    for(int g=0;g<80;++g) {
        startGame();
        for(int i=0;i<95;++i) {
            int p=rng()%M;
            if(board[p]) continue;
            int s=countStones%2+1;
            if(five(p,s)) break;
            toggle(p,s);
            if(i%12==0) verify();
        }
        int before[3][M];
        memcpy(before,id,sizeof id);
        auto h=hashKey;
        int s=1+countStones%2;
        int q=choose(s,2);
        assert(q>=0 && q<M && !board[q]);
        assert(h==hashKey && !memcmp(before,id,sizeof id));
    }
    startGame();
    assert(bookMove()==52);
    toggle(52,1);
    assert(choose(2,1)==53);
    startGame();
    toggle(91,1);
    assert(choose(2,1)==90);
    startGame();
    toggle(52,1); toggle(91,2);
    assert(choose(1,1)==40);
    // On two intersecting live twos, the center creates two open threes.
    clearBoard();
    for(int p:{63,64,41,53}) toggle(p,1);
    until(Clock::now()+chrono::seconds(1));
    assert(vct(1,5)==65);
    // A defender already threatening five invalidates that quiet attack.
    for(int p:{0,1,2,3}) toggle(p,2);
    assert(vct(1,5)<0);
    assert(choose(1,1)==4);
    clearBoard();
    for(int p:{0,1,2,4,5}) toggle(p,2);
    assert(choose(2,2)==3); // overline
    startGame();
    toggle(39,1);toggle(41,2);toggle(76,1);toggle(103,2);
    until(Clock::now()-chrono::seconds(1));
    assert(vct(1,17)<0 && stopped);
    auto h=hashKey;
    choose(1,80);
    assert(hashKey==h);
    verify();
    puts("OK");
}

int main(int argc,char **) {
    init();
    if(argc==1) {regression(); return 0;}
    string cells;
    int s;
    while(cin>>s>>cells) {
        assert(cells.size()==M);
        clearBoard();
        for(int p=0;p<M;++p) if(cells[p]!='0') toggle(p,cells[p]-'0');
        int q=choose(s,40);
        assert(q>=0 && q<M && !board[q]);
        cout<<q<<'\n';
    }
}
