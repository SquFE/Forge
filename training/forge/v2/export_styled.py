"""Export Forge v2 weights into standalone C++17 matching the user's personal C++ coding style profile."""
import re
import sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent


def fmt_float(v):
    s = f'{float(v):.7g}'
    if '.' not in s and 'e' not in s and 'E' not in s:
        s += '.0'
    return s + 'f'


def fmt_arr(a, indent=1):
    a = np.asarray(a)
    if a.ndim == 0:
        return fmt_float(a)
    if a.ndim == 1:
        return '\t' * indent + '{' + ','.join(fmt_float(x) for x in a) + '}'
    inner = ',\n'.join(fmt_arr(sub, indent + 1) for sub in a)
    return '\t' * indent + '{\n' + inner + '\n' + '\t' * indent + '}'


def extract_book_entries():
    src = (ROOT / 'submission/forge.cpp').read_text()
    m = re.search(r'const Opening book\[\]=\{\n(.*?)\n\};', src, re.S)
    assert m, 'book[] not found in submission/forge.cpp'
    return re.findall(r'\{(0x[0-9a-fA-F]+ULL),(\d+)\}', m.group(1))


TEMPLATE = r'''#include<algorithm>
#include<array>
#include<bitset>
#include<chrono>
#include<cmath>
#include<cstdint>
#include<cstdio>
#include<cstring>
#include<vector>
#define LL long long
using namespace std;

using Clock=chrono::steady_clock;
using Time=Clock::time_point;
using Cells=bitset<144>;

const int N=12,M=N*N,K=11*11*11*11,F=18;
const int WIN=30000,LIMIT=64,SIMS=7500;
const int dx[]={0,1,1,1},dy[]={1,0,1,-1};
const int pw[]={1,11,121,1331};
const uint64_t turnKey=0x69954ca51a47d42bULL;

struct Model
{
	float pLin[2][44],pW1[2][44][8],pB1[2][8],pW2[2][8];
	float w1[108][32],b1[32],w2[32][16],b2[16],w3[16][2],b3[2];
};
extern const Model model;

struct Opening
{
	uint64_t key;
	int move;
};
extern const Opening book[BOOK_SIZE];

struct Link
{
	int p,d,sh;
};

struct Pattern
{
	int tier,grp,act;
	float pr[2][2],proj[2][2][8];
	int f[F];
}pat[K];

int code[M][4],id[3][M],board[M],cen[M],ring[M];
int stones,me,ticks,searched,hist[3][M];
float lg[M+1],bonus[M];
uint8_t lut[3][65536];
vector <Link> aff[M];
uint64_t zob[3][M],hkey;
Time deadline;
LL spent;
bool stopped;
Cells ban;

bool inside(int x,int y)
{
	return x>=0 && x<N && y>=0 && y<N;
}

inline int bkt(int g)
{
	if(g<=0) return 0;
	if(g<=4) return 1;
	if(g<=9) return 2;
	return g==10? 3:4;
}

int classify(int c,int s)
{
	int own=16,blk=0;
	for(int j=0; j<8; j++)
	{
		int v=(c>>(2*j))&3,b=1<<(j+(j>=4));
		if(v==s) own|=b;
		else if(v) blk|=b;
	}

	int holes=0,best=0,live=0,pairs=0;
	for(int k=0; k<=4; k++)
	{
		int mask=31<<k;
		if(mask&blk) continue;
		int n=__builtin_popcount(mask&own);
		if(n==5) return 10;
		if(n==4) holes|=mask&~own;
		best=max(best,n);
	}
	if(holes) return holes&(holes-1)? 9:8;

	for(int k=0; k<=3; k++)
	{
		int mid=30<<k;
		if(((own|blk)&(33<<k)) || (blk&mid)) continue;
		int n=__builtin_popcount(mid&own);
		if(n==3) live|=mid&~own;
		if(n==2) pairs++;
	}
	if(live) return live&(live-1)? 7:6;
	if(best==3) return 5;
	if(pairs) return pairs>1? 4:3;
	return best;
}

void init()
{
	for(int k=0; k<K; k++)
	{
		Pattern &a=pat[k];
		int *x=a.f;
		for(int d=0; d<4; d++) x[k/pw[d]%11]++;
		int c3=x[6]+x[7],c2=x[3]+x[4],c4=x[8];
		x[11]=c2>=2; x[12]=x[5] && c2; x[13]=c3 && c2;
		x[14]=c3>=2; x[15]=c3 && c4; x[16]=c4>=2; x[17]=x[5]>=2;
		a.tier=x[10]? 6:(x[9] || x[16])? 5:x[15]? 4:x[14]? 3:c4? 2:c3? 1:0;
		a.grp=a.tier>=5? 13:a.tier==4? 12:a.tier==3? 11:c4? 10:
			x[13]? 9:x[7]? 8:x[6]? 7:x[17]? 6:x[12]? 5:x[5]? 4:x[11]? 3:x[4]? 2:x[3]? 1:0;
		a.act=0;
		for(int j=0; j<F; j++) a.act|=x[j];
		for(int t=0; t<2; t++)
			for(int r=0; r<2; r++)
				for(int j=0; j<F; j++)
					if(x[j])
					{
						a.pr[t][r]+=model.pLin[t][r*F+j]*x[j];
						for(int h=0; h<8; h++) a.proj[t][r][h]+=model.pW1[t][r*F+j][h]*x[j];
					}
	}

	for(int k=0; k<=M; k++) lg[k]=log1pf((float)k);
	for(int k=0; k<65536; k++)
		for(int s=1; s<=2; s++) lut[s][k]=classify(k,s);

	uint64_t seed=0x95c4a5f3870186a3ULL;
	for(int p=0; p<M; p++)
	{
		int x=p/N,y=p%N;
		cen[p]=22-abs(2*x-11)-abs(2*y-11);
		int dd=max(abs(2*x-11),abs(2*y-11));
		ring[p]=dd<=3? 0:dd<=7? 1:2;
		for(int s=1; s<=2; s++)
		{
			seed^=seed<<13; seed^=seed>>7; seed^=seed<<17;
			zob[s][p]=seed;
		}
		for(int d=0; d<4; d++)
		{
			for(int i=-4; i<=4; i++)
				if(i)
				{
					int nx=x+i*dx[d],ny=y+i*dy[d],sh=2*(i+4-(i>0));
					if(!inside(nx,ny)) code[p][d]|=3<<sh;
					else aff[nx*N+ny].push_back({p,d,sh});
				}
			for(int s=1; s<=2; s++) id[s][p]+=pw[d]*lut[s][code[p][d]];
		}
	}
}

void change(int p,int s)
{
	hkey^=zob[s][p];
	stones+=board[p]? -1:1;
	board[p]^=s;
	for(auto [q,d,sh]:aff[p])
	{
		int old=code[q][d],now=old^(s<<sh);
		code[q][d]=now;
		for(int col=1; col<=2; col++)
			id[col][q]+=pw[d]*(lut[col][now]-lut[col][old]);
	}
}

struct Play
{
	int p,s;
	Play(int p,int s):p(p),s(s){change(p,s);}
	~Play(){change(p,s);}
};

void clear_board()
{
	for(int p=0; p<M; p++)
		if(board[p]) change(p,board[p]);
}

const Pattern &at(int s,int p){return pat[id[s][p]];}

float evaluate(int s)
{
	int cnt[100]{};
	int op=3-s,act=0,cw0=0,cw1=0,tw0=0,tw1=0;
	for(int p=0; p<M; p++)
	{
		int rg=ring[p];
		if(board[p])
		{
			cnt[(board[p]==s? 94:97)+rg]++;
			continue;
		}
		const Pattern &a=at(s,p),&b=at(op,p);
		int ga=a.grp,gb=b.grp;
		if(!(ga|gb)) continue;
		act++;
		int cw=cen[p];
		if(ga)
		{
			cnt[(ga-1)*3+rg]++; cw0+=cw;
			if(a.tier) tw0+=cw;
		}
		if(gb)
		{
			cnt[39+(gb-1)*3+rg]++; cw1+=cw;
			if(b.tier) tw1+=cw;
		}
		if(ga && gb) cnt[78+(bkt(ga)-1)*4+(bkt(gb)-1)]++;
	}

	float h[32],g[16];
	copy_n(model.b1,32,h);
	for(int i=0; i<100; i++)
		if(cnt[i])
		{
			float xi=lg[cnt[i]];
			const float *row=model.w1[i];
			for(int j=0; j<32; j++) h[j]+=xi*row[j];
		}
	float fr=(float)stones/M;
	float tail[8]={
		cw0/(22.0f*16.0f),cw1/(22.0f*16.0f),tw0/(22.0f*4.0f),tw1/(22.0f*4.0f),
		fr,fr*fr,s==1? 1.0f:0.0f,(float)act/M
	};
	for(int i=0; i<8; i++)
		if(tail[i])
		{
			float xi=tail[i];
			const float *row=model.w1[100+i];
			for(int j=0; j<32; j++) h[j]+=xi*row[j];
		}

	copy_n(model.b2,16,g);
	for(int i=0; i<32; i++)
		if(h[i]>0)
		{
			float hi=h[i];
			const float *row=model.w2[i];
			for(int j=0; j<16; j++) g[j]+=hi*row[j];
		}

	int t=s-1;
	float res=model.b3[t];
	for(int j=0; j<16; j++)
		if(g[j]>0) res+=g[j]*model.w3[j][t];
	return tanhf(res);
}

inline float policy(int s,int p)
{
	const Pattern &a=at(s,p),&b=at(3-s,p);
	int t=s-1;
	float cw=cen[p]*(1.0f/22.0f),cw2=cw*cw;
	float res=a.pr[t][0]+b.pr[t][1]+cw*model.pLin[t][36]+cw2*model.pLin[t][37];
	if(!(a.act|b.act)) return res;

	int f2=(a.grp && b.grp),f3=(a.tier && b.grp),f4=(b.tier && a.grp);
	int f5=(a.tier && b.tier),f6=(a.tier>=2 && b.tier>=1),f7=(b.tier>=2 && a.tier>=1);
	if(f2) res+=model.pLin[t][38];
	if(f3) res+=model.pLin[t][39];
	if(f4) res+=model.pLin[t][40];
	if(f5) res+=model.pLin[t][41];
	if(f6) res+=model.pLin[t][42];
	if(f7) res+=model.pLin[t][43];

	float u[8];
	for(int h=0; h<8; h++)
		u[h]=model.pB1[t][h]+a.proj[t][0][h]+b.proj[t][1][h]
			+cw*model.pW1[t][36][h]+cw2*model.pW1[t][37][h];
	if(f2) for(int h=0; h<8; h++) u[h]+=model.pW1[t][38][h];
	if(f3) for(int h=0; h<8; h++) u[h]+=model.pW1[t][39][h];
	if(f4) for(int h=0; h<8; h++) u[h]+=model.pW1[t][40][h];
	if(f5) for(int h=0; h<8; h++) u[h]+=model.pW1[t][41][h];
	if(f6) for(int h=0; h<8; h++) u[h]+=model.pW1[t][42][h];
	if(f7) for(int h=0; h<8; h++) u[h]+=model.pW1[t][43][h];
	for(int h=0; h<8; h++)
		if(u[h]>0) res+=u[h]*model.pW2[t][h];
	return res;
}

struct Danger
{
	int win=-1,blk=-1,fork=-1,efork=-1,blks=0;
	explicit Danger(int s)
	{
		for(int p=0; p<M; p++)
			if(!board[p])
			{
				int a=at(s,p).tier,b=at(3-s,p).tier;
				if(a==6){win=p; return;}
				if(b==6) blk=p, blks++;
				if(a==5) fork=p;
				if(b==5) efork=p;
			}
	}
	int outcome() const
	{
		if(win>=0) return 1;
		if(blks>1) return -2;
		if(!blks && fork>=0) return 3;
		return 0;
	}
};

Cells defenses(int s,const Danger &d)
{
	Cells mask;
	if(d.blks) return mask.set(d.blk);
	if(d.efork<0) return mask.set();
	int piv=d.efork;
	mask.set(piv);
	{
		Play mv(piv,3-s);
		for(int p=0; p<M; p++)
			if(!board[p] && at(3-s,p).tier==6) mask.set(p);
	}
	for(int p=0; p<M; p++)
		if(!board[p])
		{
			int a=at(s,p).tier;
			if(a==2 || a>=4) mask.set(p);
		}
	return mask;
}

bool timeout()
{
	if((++ticks&63)==0 && Clock::now()>=deadline) stopped=true;
	return stopped;
}

void until(Time end)
{
	deadline=end; ticks=0;
	stopped=Clock::now()>=deadline;
}

struct Move
{
	float sc;
	int p;
	bool operator<(const Move &b) const
	{
		return sc==b.sc? p<b.p:sc>b.sc;
	}
};

struct List
{
	Move a[M];
	int n=0;
	void add(int p,float sc){a[n++]={sc,p};}
	void order(int width)
	{
		int sz=min(width,n);

		partial_sort(a,a+sz,a+n);

		n=sz;
	}
};

uint64_t key_for(int s){return hkey^(s==1? 0:turnKey);}

struct Proof
{
	uint64_t key;
	int16_t mv,dep;
}proofs[1<<18];

int vct(int s,int dep)
{
	if(timeout()) return -1;
	uint64_t k=key_for(s);
	Proof &e=proofs[k&((1<<18)-1)];
	if(e.key==k && e.dep>0 && (e.mv>=0? e.dep<=dep:e.dep>=dep)) return e.mv;

	Danger d(s);
	if(d.win>=0) return d.win;
	if(d.blks>1 || dep<3) return -1;
	if(!d.blks && d.fork>=0) return d.fork;
	if(dep<5) return -1;

	List atk;
	for(int p=0; p<M; p++)
		if(!board[p] && (!d.blks || p==d.blk))
		{
			int t=at(s,p).tier;
			if(t) atk.add(p,policy(s,p)+(t>=3? 5.0f:0.0f));
		}
	atk.order(12);

	for(int i=0; i<atk.n; i++)
	{
		int p=atk.a[i].p;
		Play mv(p,s);
		Danger repd(3-s);
		if(repd.outcome()<0) return p;
		if(repd.outcome()>0 || (!repd.blks && repd.efork<0)) continue;

		Cells mask=defenses(3-s,repd);
		List rep;
		for(int q=0; q<M; q++)
			if(mask[q] && !board[q]) rep.add(q,policy(3-s,q));
		rep.order(M);

		bool ok=rep.n>0;
		for(int j=0; j<rep.n; j++)
		{
			Play blk(rep.a[j].p,3-s);
			if(vct(s,dep-2)<0){ok=false; break;}
		}
		if(stopped) return -1;
		if(ok)
		{
			e={k,(int16_t)p,(int16_t)dep};
			return p;
		}
	}
	e={k,-1,(int16_t)dep};
	return -1;
}

struct Edge
{
	int mv,ch;
	float pr;
};

struct Node
{
	int vis=0,st=0;
	float sum=0,mm=0;
	bool full=false;
	vector <Edge> e;
	float q() const{return st? (float)st:0.55f*sum/max(1,vis)+0.45f*mm;}
};
vector <Node> tr;

float simulate(int i,int s,int ply)
{
	Node &cur=tr[i];
	if(!cur.vis)
	{
		Danger d(s);
		int res=d.outcome();
		if(res) cur.st=res>0? 1:-1;
		if(!res && stones<M && ply<LIMIT)
		{
			Cells mask=defenses(s,d);
			List legal;
			for(int p=0; p<M; p++)
				if(!board[p] && mask[p]) legal.add(p,policy(s,p));
			int w=ply==0? 24:ply<3? 14:9;
			cur.full=legal.n<=w;
			legal.order(w);
			cur.e.reserve(legal.n);
			float tot=0;
			for(int j=0; j<legal.n; j++)
			{
				float pr=expf(0.78f*(legal.a[j].sc-legal.a[0].sc));
				tot+=pr;
				cur.e.push_back({legal.a[j].p,-1,pr});
			}
			for(Edge &ed:cur.e) ed.pr=0.9f*ed.pr/tot+0.1f/legal.n;
		}
		cur.vis=1;
		cur.mm=cur.sum=res? (float)cur.st:stones==M? 0:evaluate(s);
		return cur.sum;
	}
	if(cur.e.empty() || cur.st) return cur.q();

	float u=1.45f*sqrtf((float)cur.vis),fpu=cur.q()-(i? 0.18f:0.05f),mx=-1e6f;
	Edge *best=nullptr;
	for(Edge &ed:cur.e)
	{
		const Node *c=ed.ch<0? nullptr:&tr[ed.ch];
		if(c && c->st==1) continue;
		float v=c? -c->q():fpu;
		float sc=v+u*ed.pr/(1+(c? c->vis:0));
		if(sc>mx) mx=sc, best=&ed;
	}
	if(!best)
	{
		if(!cur.full)
		{
			Cells mask=defenses(s,Danger(s));
			for(const Edge &ed:cur.e) mask.reset(ed.mv);
			for(int p=0; p<M; p++)
				if(mask[p] && !board[p]) cur.e.push_back({p,-1,0.001f});
			cur.full=true;
			return simulate(i,s,ply);
		}
		cur.st=-1;
		return -1;
	}
	if(best->ch<0)
	{
		best->ch=(int)tr.size();
		tr.emplace_back();
	}

	Play mv(best->mv,s);
	float v=-simulate(best->ch,3-s,ply+1);
	cur.sum+=v; cur.vis++;
	float top=-1;
	bool lost=cur.full;
	for(const Edge &ed:cur.e)
	{
		if(ed.ch<0){lost=false; continue;}
		const Node &c=tr[ed.ch];
		top=max(top,-c.q());
		if(c.st<0) cur.st=1;
		if(c.st!=1) lost=false;
	}
	if(lost) cur.st=-1;
	cur.mm=top;
	return cur.st? (float)cur.st:v;
}

int explore(int s,Time end)
{
	tr.clear(); tr.reserve(SIMS+1); tr.emplace_back();
	for(int n=0; n<SIMS && !tr[0].st && Clock::now()<end; n++) simulate(0,s,0);
	for(const Edge &ed:tr[0].e)
		if(ed.ch>=0)
		{
			const Node &c=tr[ed.ch];
			if(c.st<0) return ed.mv;
			if(c.st>0) ban.set(ed.mv);
			bonus[ed.mv]=1.3f*log1pf((float)c.vis)-2.0f*c.q();
		}
	return -1;
}

struct Entry
{
	uint64_t key;
	int16_t val,mv,dep,flag;
}cache[1<<20];

int pvs(int s,int dep,int ply,int alpha,int beta,int &best)
{
	if(timeout() || stones==M) return 0;
	uint64_t k=key_for(s);
	Entry &e=cache[k&((1<<20)-1)];
	int hint=-1,orig=alpha;
	if(e.key==k && e.flag)
	{
		hint=e.mv;
		if(ply && e.dep>=dep)
		{
			int v=e.val;
			if(v>WIN-512) v-=ply;
			if(v<-WIN+512) v+=ply;
			if(e.flag==1 || (e.flag==2 && v>=beta) || (e.flag==3 && v<=alpha)) return v;
		}
	}

	Danger d(s);
	if(int res=d.outcome())
	{
		best=d.win>=0? d.win:d.blks? d.blk:d.fork;
		return res>0? WIN-ply-res:-WIN+ply-res;
	}
	bool forced=d.blks || d.efork>=0;
	if(ply>=LIMIT || (dep<=0 && !forced)) return (int)(4000*evaluate(s));

	Cells mask=defenses(s,d);
	List moves;
	for(int p=0; p<M; p++)
		if(!board[p] && mask[p] && (ply || !ban[p]))
		{
			float ord=policy(s,p)+min(hist[s][p],512)/256.0f;
			if(p==hint) ord+=30;
			if(!ply) ord+=bonus[p];
			moves.add(p,ord);
		}
	if(!moves.n) return -WIN+ply+4;
	moves.order(!ply? 24:forced? M:dep>=5? 14:10);

	int res=-WIN;
	best=moves.a[0].p;
	for(int i=0; i<moves.n; i++)
	{
		int p=moves.a[i].p,ch=-1;
		int nxt=dep-(!d.blks);
		int red=!forced && i>=4 && dep>=3 && !at(s,p).tier && !at(3-s,p).tier?
			1+(int)(i>=9 && dep>=5):0;
		Play mv(p,s);
		int v;
		if(i==0) v=-pvs(3-s,nxt,ply+1,-beta,-alpha,ch);
		else
		{
			v=-pvs(3-s,nxt-red,ply+1,-alpha-1,-alpha,ch);
			if(!stopped && v>alpha && (red || v<beta))
				v=-pvs(3-s,nxt,ply+1,-beta,-alpha,ch);
		}
		if(stopped) return 0;
		if(v>res) res=v, best=p;
		alpha=max(alpha,v);
		if(alpha>=beta)
		{
			if(!forced) hist[s][p]=min(1024,hist[s][p]+dep*dep);
			break;
		}
	}

	int store=res;
	if(store>WIN-512) store+=ply;
	if(store<-WIN+512) store-=ply;
	e={k,(int16_t)store,(int16_t)best,(int16_t)dep,
		(int16_t)(res<=orig? 3:res>=beta? 2:1)};
	return res;
}

int book_move()
{
	if(stones>=14) return -1;
	auto it=lower_bound(begin(book),end(book),hkey,
		[](const Opening &a,uint64_t k){return a.key<k;});
	return it!=end(book) && it->key==hkey && !board[it->move]? it->move:-1;
}

int choose(int s,int ms)
{
	Time start=Clock::now(),end=start+chrono::milliseconds(ms);
	auto part=[&](int pct){return chrono::microseconds(10LL*ms*pct);};
	searched=0;

	Danger d(s);
	if(d.win>=0) return d.win;
	if(d.blks) return d.blk;
	if(d.fork>=0) return d.fork;
	int bk=book_move();
	if(bk>=0) return bk;

	Cells legal=defenses(s,d);
	List root;
	for(int p=0; p<M; p++)
		if(legal[p] && !board[p]) root.add(p,policy(s,p));
	if(!root.n) return -1;
	root.order(M);
	int ans=root.a[0].p;
	ban.reset();
	fill_n(bonus,M,0.0f);
	memset(hist,0,sizeof(hist));

	until(start+part(16));
	for(int dep:{5,9,13,17,21})
	{
		int atk=vct(s,dep);
		if(atk>=0) return atk;
		if(stopped) break;
	}
	until(min(end,Clock::now()+part(8)));
	int th=-1;
	for(int dep:{5,9,13,17})
	{
		th=vct(3-s,dep);
		if(th>=0 || stopped) break;
	}
	if(th>=0)
	{
		bonus[th]+=2;
		Time stop=min(end,Clock::now()+part(16));
		for(int i=0; i<min(root.n,24) && Clock::now()<stop; i++)
		{
			int p=root.a[i].p;
			Play mv(p,s);
			until(min(stop,Clock::now()+part(2)));
			for(int dep:{5,9,13,17})
			{
				if(vct(3-s,dep)>=0){ban.set(p); break;}
				if(stopped) break;
			}
		}
	}

	int sol=explore(s,min(end,Clock::now()+part(12)));
	if(sol>=0) return sol;

	float mx=-1e9f;
	for(int i=0; i<root.n; i++)
	{
		int p=root.a[i].p;
		float val=root.a[i].sc+bonus[p];
		if(!ban[p] && val>mx) ans=p, mx=val;
	}
	if(mx==-1e9f) ban.reset();

	until(end);
	for(int dep=1; dep<=30 && !stopped; dep++)
	{
		int q=-1,v=pvs(s,dep,0,-WIN,WIN,q);
		if(stopped || q<0) break;
		ans=q; searched=dep;
		if(v>WIN-512 || Clock::now()>=end) break;
	}
	return ans;
}

void start_game()
{
	clear_board();
	change(66,1); change(65,2); change(77,1); change(78,2);
	spent=0;
	memset(cache,0,sizeof(cache));
	memset(proofs,0,sizeof(proofs));
}

int solve()
{
	Time start=Clock::now();
	int left=(M-stones+1)/2;
	if(left<=0) return -1;
	LL ms=clamp((81000-spent)/left,1LL,1450LL);
	int mv=choose(me,(int)ms);
	spent+=1+chrono::duration_cast<chrono::milliseconds>(Clock::now()-start).count();
	return mv;
}

int main()
{
	init();
	char op[16];
	while(scanf("%15s",op)==1)
	{
		if(!strcmp(op,"START"))
		{
			if(scanf("%d",&me)!=1 || (me!=1 && me!=2)) break;
			start_game();
			puts("OK");
			fflush(stdout);
		}
		else if(!strcmp(op,"PLACE"))
		{
			int x,y;
			if(scanf("%d%d",&x,&y)!=2 || !inside(x,y) || board[x*N+y]) break;
			change(x*N+y,3-me);
		}
		else if(!strcmp(op,"TURN"))
		{
			int p=solve();
			if(p<0 || p>=M || board[p]) break;
			change(p,me);
			printf("%d %d\n",p/N,p%N);
			fflush(stdout);
		}
		else if(!strcmp(op,"END")) break;
	}

	return 0;
}

MODEL_DEF
BOOK_DEF
'''


def render_styled(val_params, pol_params):
    w1, b1, w2, b2, w3, b3 = val_params
    p_lin = np.stack([pol_params[0][0], pol_params[1][0]])
    p_w1 = np.stack([pol_params[0][1], pol_params[1][1]])
    p_b1 = np.stack([pol_params[0][2], pol_params[1][2]])
    p_w2 = np.stack([pol_params[0][3], pol_params[1][3]])

    entries = extract_book_entries()
    fields = [p_lin, p_w1, p_b1, p_w2, w1, b1, w2, b2, w3, b3]
    model_def = 'const Model model=\n{\n' + ',\n'.join(fmt_arr(f, 1) for f in fields) + '\n};\n'

    book_lines = []
    for i in range(0, len(entries), 6):
        chunk = entries[i:i + 6]
        book_lines.append('\t' + ','.join(f'{{{k},{m}}}' for k, m in chunk))
    book_def = f'const Opening book[{len(entries)}]=\n{{\n' + ',\n'.join(book_lines) + '\n};\n'

    src = TEMPLATE.replace('BOOK_SIZE', str(len(entries)))
    src = src.replace('MODEL_DEF\n', model_def + '\n')
    src = src.replace('BOOK_DEF\n', book_def)
    return src


def export_from_npz(npz_path, out_cpp):
    with np.load(npz_path) as f:
        arrs = [f[f'arr_{i}'] for i in range(len(f.files))]
    val_params = arrs[:6]
    pol_params = [arrs[6:10], arrs[10:14]]
    src = render_styled(val_params, pol_params)
    Path(out_cpp).write_text(src)
    print(f'Exported {out_cpp} ({len(src)} bytes, {src.count(chr(10))} lines)')


if __name__ == '__main__':
    npz = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / 'training/runs/forge-v2/r1_fast/model.npz')
    out = sys.argv[2] if len(sys.argv) > 2 else str(ROOT / 'submission/forgeV2.cpp')
    export_from_npz(npz, out)
