#include<algorithm>
#include<array>
#include<bitset>
#include<chrono>
#include<cmath>
#include<cstdint>
#include<cstdio>
#include<cstring>
#include<functional>
#include<utility>
#include<vector>
#define pii pair<int,int>
#define fi first
#define se second
using namespace std;

const int N=12,M=N*N,WIDTH=8,INF=1000;
const int dx[]={0,1,1,1},dy[]={1,0,1,-1};
const int cap[]={1,2,4,4,6,8},coef[]={0,6000,1200,400,120,40};
const int windowScore[]={0,5,25,125,625,3125};

constexpr int INF_PN=10000000;
constexpr int TT_SIZE=1<<18;
constexpr int MAX_PLY=32;

struct Net
{
	float w1[30][32],b1[32],w2[32][16],b2[16],w3[16],b3;
};
extern const Net net[2];

struct Shape
{
	bool ready;
	unsigned short win,four,three;
	unsigned char cnt[6],power[N],reply[N];
};
Shape table[(1594323-243)/2]; // 长度 5 到 12 的所有棋形

struct Line
{
	int dir,n,p[N],mask[3],key[3];
};
vector <Line> lines;
vector <pii> belong[M];
int pw[N+1],base[N+1],board[M],nearby[3][M],center[3],stones[3],me;
using Clock=chrono::steady_clock;
Clock::time_point deadline;
long long spent;
bool stopped;

uint64_t zob[M][3];
uint64_t cur_hash=0;

struct TTEntry
{
	uint64_t key;
	float score;
	int8_t depth;
	uint8_t flag; // 0 空，1 准确值，2 下界，3 上界
	int16_t best_move;
};
TTEntry tt[TT_SIZE];
int killer[MAX_PLY][2];
int hist_score[3][M];

inline uint64_t splitmix64(uint64_t &x)
{
	uint64_t z=(x+=0x9e3779b97f4a7c15ULL);
	z=(z^(z>>30))*0xbf58476d1ce4e5b9ULL;
	z=(z^(z>>27))*0x94d049bb133111ebULL;
	return z^(z>>31);
}

bool inside(int x,int y)
{
	return x>=0 && x<N && y>=0 && y<N;
}

void init()
{
	pw[0]=1;
	for(int i=1; i<=N; i++) pw[i]=pw[i-1]*3;
	for(int i=6; i<=N; i++) base[i]=base[i-1]+pw[i-1];
	for(int d=0; d<4; d++)
		for(int x=0; x<N; x++)
			for(int y=0; y<N; y++)
			{
				if(inside(x-dx[d],y-dy[d])) continue;
				Line a{};
				a.dir=d;
				for(int i=x,j=y; inside(i,j); i+=dx[d],j+=dy[d])
					a.p[a.n++]=i*N+j;
				if(a.n<5) continue;
				for(int i=0; i<a.n; i++)
					belong[a.p[i]].push_back({(int)lines.size(),i});
				lines.push_back(a);
			}
	uint64_t seed=20261205ULL;
	for(int p=0; p<M; p++)
	{
		zob[p][0]=0;
		zob[p][1]=splitmix64(seed);
		zob[p][2]=splitmix64(seed);
	}
}

void change(int p,int s,int delta)
{
	int x=p/N,y=p%N;
	board[p]=delta>0? s:0;
	center[s]+=delta*(22-abs(2*x-11)-abs(2*y-11));
	stones[s]+=delta;
	for(int i=max(0,x-1); i<=min(N-1,x+1); i++)
		for(int j=max(0,y-1); j<=min(N-1,y+1); j++)
			if(i!=x || j!=y) nearby[s][i*N+j]+=delta;
	for(auto [id,k]:belong[p])
	{
		Line &a=lines[id];
		a.mask[s]^=1<<k;
		a.key[s]+=delta*pw[k];
		a.key[3-s]+=2*delta*pw[k];
	}
}

inline void make_move(int p,int s)
{
	cur_hash^=zob[p][s];
	change(p,s,1);
}

inline void unmake_move(int p,int s)
{
	change(p,s,-1);
	cur_hash^=zob[p][s];
}

void start_game()
{
	for(int p=0; p<M; p++)
		if(board[p]) change(p,board[p],-1);
	change(66,1,1);
	change(77,1,1);
	change(65,2,1);
	change(78,2,1);
	memset(tt,0,sizeof(tt));
	spent=0;
	cur_hash=0;
	for(int p=0; p<M; p++)
		if(board[p]) cur_hash^=zob[p][board[p]];
}

int pop(int x){return __builtin_popcount((unsigned)x);}
int low(int x){return __builtin_ctz((unsigned)x);}
int high(int x){return 31-__builtin_clz((unsigned)x);}

bool open_ends(int mask,int occ,int n)
{
	int l=low(mask),r=high(mask);
	return l>0 && r+1<n && !(occ&(1<<(l-1))) && !(occ&(1<<(r+1)));
}

const Shape &shape(const Line &a,int s)
{
	Shape &res=table[base[a.n]+a.key[s]];
	if(res.ready) return res;
	res.ready=true;
	int own=a.mask[s],opp=a.mask[3-s],occ=own|opp;
	int group[N]{},ext[N]{},replies[N]{},tot=0;
	for(int k=0; k+5<=a.n; k++)
	{
		int win=31<<k,mask=own&win,holes=win^mask,cnt=pop(mask);
		if((win&opp) || !cnt) continue;
		if(cnt==4) res.win|=holes;
		if(cnt==3) res.four|=holes;
		for(int t=holes; t; t&=t-1)
		{
			int j=low(t);
			res.power[j]=max<int>(res.power[j],cnt);
			if(cnt==3) replies[j]|=holes^(1<<j);
		}
		if(cnt<2) continue;
		int j=0;
		while(j<tot && group[j]!=mask) j++;
		if(j==tot) group[tot++]=mask;
		ext[j]|=holes;
	}
	for(int k=0; k+6<=a.n; k++)
	{
		int mid=30<<k;
		if(!(occ&(33<<k)) && !(opp&mid) && pop(own&mid)==2)
			res.three|=mid&~occ;
	}
	for(int i=0; i<a.n; i++) res.reply[i]=pop(replies[i]);
	for(int i=0; i<tot; i++)
	{
		int mask=group[i],cnt=pop(mask);
		bool sub=false;
		for(int j=0; j<tot; j++)
			if(j!=i && (mask&group[j])==mask) sub=true;
		if(sub) continue;
		if(cnt==5) res.cnt[0]++;
		else if(cnt==4) res.cnt[pop(ext[i])>=2? 1:2]++;
		else if(cnt==3)
		{
			bool open=false;
			for(int t=ext[i]; t; t&=t-1)
			{
				int four=mask|(t&-t);
				if(high(four)-low(four)==3 && open_ends(four,occ,a.n)) open=true;
			}
			res.cnt[open? 3:4]++;
		}
		else if(high(mask)-low(mask)<=2 && open_ends(mask,occ,a.n)) res.cnt[5]++;
	}
	return res;
}

struct Threat
{
	bitset<M> win,four;
};

Threat threats(int s,bool needFour)
{
	Threat res;
	for(const Line &a:lines)
	{
		const Shape &v=shape(a,s);
		for(int t=v.win; t; t&=t-1) res.win.set(a.p[low(t)]);
		if(needFour)
			for(int t=v.four; t; t&=t-1) res.four.set(a.p[low(t)]);
	}
	return res;
}

int first_point(const bitset<M> &moves)
{
	for(int i=0; i<M; i++)
		if(moves[i]) return i;
	return -1;
}

pii vcf(int s,int dep)
{
	Threat own=threats(s,true);
	if(own.win.any()) return {first_point(own.win),1};
	if(dep<3 || own.four.none()) return {-1,0};
	auto danger=threats(3-s,false).win;
	if(danger.count()>1) return {-1,0};
	if(danger.any()) own.four&=danger;
	pii best={-1,0};
	for(int p=0; p<M; p++)
	{
		if(!own.four[p]) continue;
		if(Clock::now()>=deadline)
		{
			stopped=true;
			break;
		}
		change(p,s,1);
		auto win=threats(s,false).win;
		int len=0;
		if(win.count()>1) len=3;
		else if(win.any() && dep>=5)
		{
			int q=first_point(win);
			change(q,3-s,1);
			int next=vcf(s,dep-2).se;
			change(q,3-s,-1);
			if(next) len=next+2;
		}
		change(p,s,-1);
		if(stopped) break;
		if(len==3) return {p,len};
		if(len && (!best.se || len<best.se)) best={p,len};
	}
	return best;
}

pii vcf_witness(int s,int dep,bitset<M> &witness)
{
	Threat own=threats(s,true);
	if(own.win.any())
	{
		int p=first_point(own.win);
		witness.set(p);
		return {p,1};
	}
	if(dep<3 || own.four.none()) return {-1,0};
	auto danger=threats(3-s,false).win;
	if(danger.count()>1) return {-1,0};
	if(danger.any()) own.four&=danger;
	pii best={-1,0};
	bitset<M> best_wit;
	for(int p=0; p<M; p++)
	{
		if(!own.four[p]) continue;
		if(Clock::now()>=deadline)
		{
			stopped=true;
			break;
		}
		change(p,s,1);
		auto win=threats(s,false).win;
		int len=0;
		bitset<M> sub_wit;
		if(win.count()>1)
		{
			len=3;
			sub_wit|=win;
		}
		else if(win.any() && dep>=5)
		{
			int q=first_point(win);
			change(q,3-s,1);
			int next=vcf_witness(s,dep-2,sub_wit).se;
			change(q,3-s,-1);
			if(next)
			{
				len=next+2;
				sub_wit.set(q);
			}
		}
		change(p,s,-1);
		if(stopped) break;
		if(len)
		{
			sub_wit.set(p);
			if(len==3)
			{
				witness|=sub_wit;
				return {p,len};
			}
			if(!best.se || len<best.se)
			{
				best={p,len};
				best_wit=sub_wit;
			}
		}
	}
	if(best.se) witness|=best_wit;
	return best;
}

struct Rank
{
	int score,wins,threes;
	int tier() const
	{
		if(wins>=2) return threes? 6:5;
		if(wins) return threes? 4:3;
		return min(2,threes);
	}
};

void compute_rank(Rank (&rank)[3][M])
{
	for(const Line &a:lines)
		for(int col=1; col<=2; col++)
		{
			const Shape &v=shape(a,col);
			for(int i=0; i<a.n; i++)
			{
				Rank &r=rank[col][a.p[i]];
				r.score+=windowScore[v.power[i]];
				r.wins+=v.reply[i];
				if(!v.reply[i] && ((v.three>>i)&1)) r.threes++;
			}
		}
}

vector <int> candidates(int s)
{
	Rank rank[3][M]{};
	compute_rank(rank);
	array<int,5> key[M];
	vector <int> moves;
	for(int i=0; i<M; i++)
		if(!board[i])
		{
			int a=rank[s][i].tier(),b=rank[3-s][i].tier();
			key[i]={max(a,b),a,b,rank[s][i].score+rank[3-s][i].score,-i};
			moves.push_back(i);
		}
	int n=min<int>(WIDTH,moves.size());
	partial_sort(moves.begin(),moves.begin()+n,moves.end(),[&](int x,int y){return key[x]>key[y];});
	moves.resize(n);
	return moves;
}

void features(int s,float x[])
{
	int cnt[3][6]{},dir[4]{},front[3]{};
	for(const Line &a:lines)
		for(int col=1; col<=2; col++)
		{
			const Shape &v=shape(a,col);
			int score=0;
			for(int j=0; j<6; j++)
			{
				cnt[col][j]+=v.cnt[j];
				score+=coef[j]*v.cnt[j];
			}
			dir[a.dir]+=col==s? score:-score;
		}
	for(int p=0; p<M; p++)
		if(!board[p])
			for(int col=1; col<=2; col++) front[col]+=(nearby[col][p]>0);

	sort(dir,dir+4,greater<int>());

	int k=0;
	for(int col:{s,3-s})
		for(int j=0; j<6; j++) x[k++]=(float)min(cnt[col][j],cap[j])/cap[j];
	for(int d:dir) x[k++]=(float)clamp(d,-2500,2500)/2500;
	for(int col:{s,3-s}) x[k++]=(float)center[col]/1000;
	for(int col:{s,3-s}) x[k++]=(float)stones[col]/M;
	for(int col:{s,3-s}) x[k++]=(float)front[col]/M;
	for(int col:{s,3-s})
	{
		x[k++]=cnt[col][1]>0;
		x[k++]=cnt[col][2] && cnt[col][3];
		x[k++]=cnt[col][3]>=2 && !cnt[3-col][1] && !cnt[3-col][2];
	}
	x[k++]=(float)(stones[1]+stones[2])/M;
	x[k]=(s==1);
}

float value(int s,const Net &w)
{
	float x[30],h[32]{},g[16]{};
	features(s,x);
	for(int i=0; i<30; i++)
		for(int j=0; j<32; j++) h[j]+=x[i]*w.w1[i][j];
	for(int i=0; i<32; i++)
	{
		float t=max(0.0f,h[i]+w.b1[i]);
		for(int j=0; j<16; j++) g[j]+=t*w.w2[i][j];
	}
	float res=0;
	for(int i=0; i<16; i++) res+=max(0.0f,g[i]+w.b2[i])*w.w3[i];
	return tanh(res+w.b3);
}

inline int add_cap(int a,int b)
{
	long long s=(long long)a+b;
	return s>=INF_PN? INF_PN:(int)s;
}

inline bool aligned4(int a,int b)
{
	int x1=a/N,y1=a%N,x2=b/N,y2=b%N;
	int dx1=x2-x1,dy1=y2-y1;
	if(max(abs(dx1),abs(dy1))>4) return false;
	return dx1==0 || dy1==0 || abs(dx1)==abs(dy1);
}

struct PnsNode
{
	int parent=-1,first_child=-1,num_children=0,move=-1;
	int quiet_left=0,depth=0;
	bool is_or=true,expanded=false;
	int pn=1,dn=1;
	bitset<M> leaf_wit;
};

void expand_pns(vector <PnsNode> &nodes,int idx,int att,int max_depth)
{
	int def=3-att;
	bool is_or=nodes[idx].is_or;
	int depth=nodes[idx].depth;
	int qleft=nodes[idx].quiet_left;

	vector <pii> children;

	if(is_or)
	{
		auto own=threats(att,true);
		if(own.win.any())
		{
			nodes[idx].pn=0;
			nodes[idx].dn=INF_PN;
			nodes[idx].leaf_wit=own.win;
			nodes[idx].expanded=true;
			return;
		}
		auto danger=threats(def,false).win;
		if(danger.count()>1)
		{
			nodes[idx].pn=INF_PN;
			nodes[idx].dn=0;
			nodes[idx].expanded=true;
			return;
		}
		if(depth>=max_depth)
		{
			bitset<M> wit;
			auto res=vcf_witness(att,5,wit);
			if(stopped) return;
			if(res.se)
			{
				nodes[idx].pn=0;
				nodes[idx].dn=INF_PN;
				nodes[idx].leaf_wit=wit;
			}
			else
			{
				nodes[idx].pn=INF_PN;
				nodes[idx].dn=0;
			}
			nodes[idx].expanded=true;
			return;
		}

		Rank rank[3][M]{};
		compute_rank(rank);

		if(danger.any())
		{
			int b=first_point(danger);
			if(own.four[b])
			{
				change(b,att,1);
				bool instant=threats(att,false).win.count()>=2;
				change(b,att,-1);
				if(instant)
				{
					int fc=(int)nodes.size();
					nodes[idx].first_child=fc;
					nodes[idx].num_children=1;
					nodes[idx].expanded=true;
					nodes[idx].pn=0;
					nodes[idx].dn=INF_PN;
					PnsNode ch;
					ch.parent=idx;
					ch.move=b;
					ch.quiet_left=qleft;
					ch.depth=depth+1;
					ch.is_or=false;
					ch.pn=0;
					ch.dn=INF_PN;
					nodes.push_back(ch);
					return;
				}
				children.push_back({b,qleft});
			}
			else if(qleft>0)
			{
				change(b,att,1);
				auto res=vcf(att,5);
				change(b,att,-1);
				if(stopped) return;
				if(res.se) children.push_back({b,qleft-1});
			}
		}
		else
		{
			vector <int> fours;
			for(int p=0; p<M; p++)
				if(!board[p] && own.four[p]) fours.push_back(p);
			sort(fours.begin(),fours.end(),[&](int a,int b){
				int sa=rank[att][a].score+rank[def][a].score;
				int sb=rank[att][b].score+rank[def][b].score;
				return sa==sb? a<b:sa>sb;
			});
			for(int p:fours)
			{
				change(p,att,1);
				bool instant=threats(att,false).win.count()>=2;
				change(p,att,-1);
				if(instant)
				{
					int fc=(int)nodes.size();
					nodes[idx].first_child=fc;
					nodes[idx].num_children=1;
					nodes[idx].expanded=true;
					nodes[idx].pn=0;
					nodes[idx].dn=INF_PN;
					PnsNode ch;
					ch.parent=idx;
					ch.move=p;
					ch.quiet_left=qleft;
					ch.depth=depth+1;
					ch.is_or=false;
					ch.pn=0;
					ch.dn=INF_PN;
					nodes.push_back(ch);
					return;
				}
				children.push_back({p,qleft});
			}

			if(qleft>0)
			{
				vector <int> quiet_cands;
				for(int p=0; p<M; p++)
					if(!board[p] && !own.four[p]) quiet_cands.push_back(p);
				int keep=min<int>(14,quiet_cands.size());
				auto qkey=[&](int p)
				{
					return array<int,4>{rank[att][p].threes>0? 1:0,rank[att][p].tier(),
						rank[att][p].score+rank[def][p].score,-p};
				};
				partial_sort(quiet_cands.begin(),quiet_cands.begin()+keep,quiet_cands.end(),
					[&](int a,int b){return qkey(a)>qkey(b);});
				quiet_cands.resize(keep);

				for(int p:quiet_cands)
				{
					change(p,att,1);
					auto res=vcf(att,5);
					change(p,att,-1);
					if(stopped) return;
					if(res.se) children.push_back({p,qleft-1});
				}
			}
		}

		if(children.empty())
		{
			nodes[idx].pn=INF_PN;
			nodes[idx].dn=0;
			nodes[idx].expanded=true;
			return;
		}
	}
	else
	{
		auto att_win=threats(att,false).win;
		if(att_win.count()>=2)
		{
			nodes[idx].pn=0;
			nodes[idx].dn=INF_PN;
			nodes[idx].leaf_wit=att_win;
			nodes[idx].expanded=true;
			return;
		}
		if(att_win.count()==1)
		{
			children.push_back({first_point(att_win),qleft});
		}
		else
		{
			bitset<M> wit;
			auto res=vcf_witness(att,5,wit);
			if(stopped) return;
			if(!res.se)
			{
				nodes[idx].pn=INF_PN;
				nodes[idx].dn=0;
				nodes[idx].expanded=true;
				return;
			}
			auto def_four=threats(def,true).four;
			Rank rank[3][M]{};
			compute_rank(rank);

			vector <int> defs;
			for(int q=0; q<M; q++)
			{
				if(board[q]) continue;
				bool rel=wit[q] || def_four[q];
				if(!rel && res.se>=5 && rank[def][q].score>=25)
				{
					for(int w=0; w<M; w++)
					{
						if(wit[w] && aligned4(q,w))
						{
							rel=true;
							break;
						}
					}
				}
				if(rel) defs.push_back(q);
			}
			if(defs.empty())
			{
				nodes[idx].pn=0;
				nodes[idx].dn=INF_PN;
				nodes[idx].leaf_wit=wit;
				nodes[idx].expanded=true;
				return;
			}
			auto dkey=[&](int q)
			{
				return array<int,5>{wit[q]? 1:0,def_four[q]? 1:0,rank[def][q].tier(),
					rank[def][q].score+rank[att][q].score,-q};
			};
			int cap_d=min<int>(16,defs.size());
			partial_sort(defs.begin(),defs.begin()+cap_d,defs.end(),
				[&](int a,int b){return dkey(a)>dkey(b);});
			defs.resize(cap_d);
			for(int q:defs) children.push_back({q,qleft});
		}
	}

	int fc=(int)nodes.size();
	nodes[idx].first_child=fc;
	nodes[idx].num_children=(int)children.size();
	nodes[idx].expanded=true;
	int new_pn=is_or? INF_PN:0;
	int new_dn=is_or? 0:INF_PN;

	for(auto [mv,nq]:children)
	{
		PnsNode ch;
		ch.parent=idx;
		ch.move=mv;
		ch.quiet_left=nq;
		ch.depth=depth+1;
		ch.is_or=!is_or;
		ch.pn=1;
		ch.dn=1;
		nodes.push_back(ch);
		if(is_or)
		{
			new_pn=min(new_pn,1);
			new_dn=add_cap(new_dn,1);
		}
		else
		{
			new_pn=add_cap(new_pn,1);
			new_dn=min(new_dn,1);
		}
	}
	nodes[idx].pn=new_pn;
	nodes[idx].dn=new_dn;
}

struct VctResult
{
	bool proven=false;
	bool disproven=false;
	int move=-1;
	vector <PnsNode> tree;
};

VctResult solve_vct(int att,int max_depth,int max_quiet,int max_nodes,int budget_ms,Clock::time_point hard_end)
{
	int def=3-att;
	auto now=Clock::now();
	deadline=min(hard_end,now+chrono::milliseconds(max(1,budget_ms)));
	stopped=false;

	vector <PnsNode> nodes;
	nodes.reserve(min(max_nodes+64,14000));
	PnsNode root;
	root.is_or=true;
	root.quiet_left=max_quiet;
	root.depth=0;
	nodes.push_back(root);

	while(!stopped && (int)nodes.size()<max_nodes && nodes[0].pn>0 && nodes[0].dn>0)
	{
		if(Clock::now()>=deadline)
		{
			stopped=true;
			break;
		}
		int cur=0;
		vector <pii> played;
		while(nodes[cur].expanded && nodes[cur].num_children>0)
		{
			int best_c=-1;
			int fc=nodes[cur].first_child,nc=nodes[cur].num_children;
			if(nodes[cur].is_or)
			{
				for(int i=0; i<nc; i++)
					if(nodes[fc+i].pn==nodes[cur].pn)
					{
						best_c=fc+i;
						break;
					}
			}
			else
			{
				for(int i=0; i<nc; i++)
					if(nodes[fc+i].dn==nodes[cur].dn)
					{
						best_c=fc+i;
						break;
					}
			}
			if(best_c<0) break;
			int s=nodes[cur].is_or? att:def;
			change(nodes[best_c].move,s,1);
			played.push_back({nodes[best_c].move,s});
			cur=best_c;
		}
		expand_pns(nodes,cur,att,max_depth);
		for(int i=(int)played.size()-1; i>=0; i--)
			change(played[i].fi,played[i].se,-1);
		if(stopped) break;

		int p=nodes[cur].parent;
		while(p>=0)
		{
			int fc=nodes[p].first_child,nc=nodes[p].num_children;
			int new_pn=nodes[p].is_or? INF_PN:0;
			int new_dn=nodes[p].is_or? 0:INF_PN;
			for(int i=0; i<nc; i++)
			{
				const PnsNode &ch=nodes[fc+i];
				if(nodes[p].is_or)
				{
					new_pn=min(new_pn,ch.pn);
					new_dn=add_cap(new_dn,ch.dn);
				}
				else
				{
					new_pn=add_cap(new_pn,ch.pn);
					new_dn=min(new_dn,ch.dn);
				}
			}
			if(new_pn==nodes[p].pn && new_dn==nodes[p].dn) break;
			nodes[p].pn=new_pn;
			nodes[p].dn=new_dn;
			p=nodes[p].parent;
		}
	}

	VctResult res;
	if(nodes[0].pn==0)
	{
		res.proven=true;
		if(nodes[0].num_children>0)
		{
			for(int i=0; i<nodes[0].num_children; i++)
			{
				const PnsNode &ch=nodes[nodes[0].first_child+i];
				if(ch.pn==0)
				{
					res.move=ch.move;
					break;
				}
			}
		}
		else if(nodes[0].leaf_wit.any())
		{
			res.move=first_point(nodes[0].leaf_wit);
		}
		res.tree=std::move(nodes);
	}
	else if(nodes[0].dn==0 && !stopped)
	{
		res.disproven=true;
	}
	return res;
}

void collect_threat_zone(const vector <PnsNode> &tree,int idx,bitset<M> &zone,bitset<M> &att_moves)
{
	const PnsNode &nd=tree[idx];
	zone|=nd.leaf_wit;
	if(!nd.expanded || nd.num_children==0) return;
	if(nd.is_or)
	{
		for(int i=0; i<nd.num_children; i++)
		{
			int c=nd.first_child+i;
			if(tree[c].pn==0)
			{
				zone.set(tree[c].move);
				att_moves.set(tree[c].move);
				collect_threat_zone(tree,c,zone,att_moves);
				break;
			}
		}
	}
	else
	{
		for(int i=0; i<nd.num_children; i++)
		{
			int c=nd.first_child+i;
			zone.set(tree[c].move);
			collect_threat_zone(tree,c,zone,att_moves);
		}
	}
}

float pvs(int s,int dep,int ply,float alpha,float beta,int &best_move,int root_side,const vector <int> *root_override)
{
	if(Clock::now()>=deadline)
	{
		stopped=true;
		return 0.0f;
	}
	if(stones[1]+stones[2]==M) return 0.0f;

	auto [vp,vlen]=vcf(s,5);
	if(stopped) return 0.0f;
	if(vlen)
	{
		best_move=vp;
		return INF-ply-vlen;
	}

	auto danger=threats(3-s,false).win;
	int block=first_point(danger);
	if(danger.count()>1)
	{
		best_move=block;
		return -INF+ply+2;
	}

	if(ply>=MAX_PLY-1) return value(s,net[root_side-1]);
	if(dep<=0 && block<0) return value(s,net[root_side-1]);

	uint64_t key=cur_hash^(s==2? 0x517cc1b727220a95ULL:0ULL);
	TTEntry &entry=tt[key&(TT_SIZE-1)];
	int tt_move=-1;
	float orig_alpha=alpha;

	if(entry.key==key && entry.flag!=0)
	{
		int cand_tt=entry.best_move;
		if(cand_tt>=0 && cand_tt<M && !board[cand_tt]) tt_move=cand_tt;
		if(!root_override && tt_move>=0 && entry.depth>=dep)
		{
			float sc=entry.score;
			if(sc>900.0f) sc-=ply;
			else if(sc<-900.0f) sc+=ply;
			if(entry.flag==1)
			{
				best_move=tt_move;
				return sc;
			}
			if(entry.flag==2) alpha=max(alpha,sc);
			else if(entry.flag==3) beta=min(beta,sc);
			if(alpha>=beta)
			{
				best_move=tt_move;
				return sc;
			}
		}
	}

	vector <int> moves;
	int tier_of[M]{};
	if(root_override && ply==0)
	{
		moves=*root_override;
		if(tt_move>=0)
		{
			auto it=find(moves.begin(),moves.end(),tt_move);
			if(it!=moves.end()) iter_swap(moves.begin(),it);
		}
	}
	else if(block>=0)
	{
		moves={block};
	}
	else
	{
		Rank rank[3][M]{};
		compute_rank(rank);
		array<int,7> mkey[M];
		for(int p=0; p<M; p++)
		{
			if(board[p]) continue;
			int ta=rank[s][p].tier(),tb=rank[3-s][p].tier();
			tier_of[p]=max(ta,tb);
			int is_tt=(p==tt_move)? 1:0;
			int is_kill=(ply<MAX_PLY && (p==killer[ply][0] || p==killer[ply][1]))? 1:0;
			mkey[p]={is_tt,max(ta,tb),ta,tb,
				rank[s][p].score+rank[3-s][p].score+is_kill*150+min(hist_score[s][p],500),
				-p,0};
			moves.push_back(p);
		}
		int width=min<int>(ply==0? 14:12,moves.size());
		partial_sort(moves.begin(),moves.begin()+width,moves.end(),
			[&](int a,int b){return mkey[a]>mkey[b];});
		moves.resize(width);
	}

	if(moves.empty()) return 0.0f;

	float best=-INF;
	int local_best=moves[0];
	int next_dep=block>=0? dep:dep-1;

	for(size_t idx=0; idx<moves.size(); idx++)
	{
		int q=moves[idx];
		int child_best=-1;
		make_move(q,s);
		float sc;
		if(idx==0)
		{
			sc=-pvs(3-s,next_dep,ply+1,-beta,-alpha,child_best,root_side,nullptr);
		}
		else
		{
			int r=(block<0 && next_dep>=3 && idx>=5 && tier_of[q]<2)? 1:0;
			sc=-pvs(3-s,next_dep-r,ply+1,-alpha-1e-4f,-alpha,child_best,root_side,nullptr);
			if(!stopped && sc>alpha && (r>0 || sc<beta))
				sc=-pvs(3-s,next_dep,ply+1,-beta,-alpha,child_best,root_side,nullptr);
		}
		unmake_move(q,s);
		if(stopped) return 0.0f;

		if(sc>best)
		{
			best=sc;
			local_best=q;
		}
		if(sc>alpha) alpha=sc;
		if(alpha>=beta)
		{
			if(ply<MAX_PLY && block<0 && killer[ply][0]!=q)
			{
				killer[ply][1]=killer[ply][0];
				killer[ply][0]=q;
			}
			hist_score[s][q]=min(hist_score[s][q]+max(1,dep)*max(1,dep),10000);
			break;
		}
	}

	best_move=local_best;
	if(!root_override)
	{
		float store=best;
		if(store>900.0f) store+=ply;
		else if(store<-900.0f) store-=ply;
		entry.key=key;
		entry.score=store;
		entry.depth=(int8_t)min(dep,127);
		entry.best_move=(int16_t)local_best;
		entry.flag=best<=orig_alpha? 3:(best>=beta? 2:1);
	}
	return best;
}

int first_empty()
{
	for(int p=0; p<M; p++)
		if(!board[p]) return p;
	return -1;
}

int solve()
{
	auto start=Clock::now();
	int left=(M-stones[1]-stones[2]+1)/2;
	if(left<=0) return -1;

	cur_hash=0;
	for(int p=0; p<M; p++)
		if(board[p]) cur_hash^=zob[p][board[p]];

	auto own_win=threats(me,false).win;
	if(own_win.any()) return first_point(own_win);
	auto opp_win=threats(3-me,false).win;
	if(opp_win.any()) return first_point(opp_win);

	long long move_budget=min(clamp((85000LL-spent)/left,15LL,1500LL),450LL);
	auto hard_end=start+chrono::milliseconds(move_budget);

	auto finish=[&](int move)
	{
		if(move<0 || move>=M || board[move]) move=first_empty();
		spent+=chrono::duration_cast<chrono::milliseconds>(Clock::now()-start).count()+1;
		return move;
	};

	deadline=min(hard_end,start+chrono::milliseconds(min(move_budget/5,25LL)));
	stopped=false;
	auto direct=vcf(me,7);
	if(direct.se && !stopped && !board[direct.fi]) return finish(direct.fi);

	// 先搜自己能不能杀
	int own_ms=(int)min(move_budget*22/100,60LL);
	auto own_vct=solve_vct(me,13,2,12000,own_ms,hard_end);
	if(own_vct.proven && own_vct.move>=0 && !board[own_vct.move]) return finish(own_vct.move);

	// 对方有杀就优先试威胁区内的防点
	vector <int> surviving;
	int opp_ms=(int)min(move_budget*24/100,65LL);
	auto opp_vct=solve_vct(3-me,13,2,12000,opp_ms,hard_end);
	if(opp_vct.proven)
	{
		bitset<M> zone,att_moves;
		collect_threat_zone(opp_vct.tree,0,zone,att_moves);
		zone|=threats(me,true).four;

		Rank rank[3][M]{};
		compute_rank(rank);
		for(int q=0; q<M; q++)
		{
			if(board[q] || zone[q]) continue;
			if(rank[me][q].score<25 && rank[3-me][q].score<25) continue;
			for(int m=0; m<M; m++)
				if(att_moves[m] && aligned4(q,m))
				{
					zone.set(q);
					break;
				}
		}

		vector <int> zone_moves,other_moves;
		for(int q=0; q<M; q++)
		{
			if(board[q]) continue;
			if(zone[q]) zone_moves.push_back(q);
			else other_moves.push_back(q);
		}
		auto skey=[&](int q)
		{
			return array<int,3>{rank[3-me][q].tier()+rank[me][q].tier(),
				rank[3-me][q].score+rank[me][q].score,-q};
		};
		sort(zone_moves.begin(),zone_moves.end(),[&](int a,int b){return skey(a)>skey(b);});
		sort(other_moves.begin(),other_moves.end(),[&](int a,int b){return skey(a)>skey(b);});

		vector <int> maybe_surviving;
		auto verify_end=min(hard_end,Clock::now()+chrono::milliseconds(min(move_budget*36/100,120LL)));
		auto try_list=[&](const vector <int> &cands,int limit)
		{
			for(int i=0; i<(int)cands.size() && i<limit; i++)
			{
				long long rem=chrono::duration_cast<chrono::milliseconds>(verify_end-Clock::now()).count();
				if(rem<=0) break;
				int q=cands[i];
				int cand_ms=(int)min(18LL,rem);
				change(q,me,1);
				auto own_w=threats(me,false).win;
				int state=0; // 1 排除对方这条杀棋，0 未知，-1 对方有杀
				if(own_w.any())
				{
					if(own_w.count()>=2) state=1;
					else
					{
						int r=first_point(own_w);
						change(r,3-me,1);
						auto ref=solve_vct(3-me,11,2,12000,cand_ms,verify_end);
						change(r,3-me,-1);
						state=ref.proven? -1:(ref.disproven? 1:0);
					}
				}
				else
				{
					auto ref=solve_vct(3-me,11,2,12000,cand_ms,verify_end);
					state=ref.proven? -1:(ref.disproven? 1:0);
				}
				change(q,me,-1);
				if(state==1)
				{
					surviving.push_back(q);
					if((int)surviving.size()>=8) break;
				}
				else if(state==0 && (int)maybe_surviving.size()<8)
				{
					maybe_surviving.push_back(q);
				}
			}
		};
		try_list(zone_moves,36);
		if(surviving.empty()) try_list(other_moves,16);
		if(surviving.empty()) surviving=std::move(maybe_surviving);
		if(surviving.size()==1) return finish(surviving[0]);
	}

	// 迭代加深
	memset(killer,-1,sizeof(killer));
	memset(hist_score,0,sizeof(hist_score));
	int best_move=-1;
	if(!surviving.empty()) best_move=surviving[0];
	else
	{
		auto cands=candidates(me);
		best_move=cands.empty()? first_empty():cands[0];
	}
	if(Clock::now()>=hard_end) return finish(best_move);

	deadline=hard_end;
	stopped=false;
	const vector <int> *override_ptr=surviving.empty()? nullptr:&surviving;
	for(int dep=2; dep<=10; dep+=2)
	{
		if(Clock::now()>=deadline) break;
		int cur_best=-1;
		float sc=pvs(me,dep,0,-INF,INF,cur_best,me,override_ptr);
		if(stopped) break;
		if(cur_best>=0 && cur_best<M && !board[cur_best]) best_move=cur_best;
		if(sc>900.0f) break;
	}
	return finish(best_move);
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
			change(x*N+y,3-me,1);
		}
		else if(!strcmp(op,"TURN"))
		{
			int p=solve();
			if(p<0) break;
			change(p,me,1);
			printf("%d %d\n",p/N,p%N);
			fflush(stdout);
		}
		else if(!strcmp(op,"END")) break;
	}
	return 0;
}

const Net net[2]=
{
	{
		{
			{0.0786776096f,-0.268522739f,0.19376567f,0.242852762f,-0.503755093f,-0.336221308f,0.0330082513f,-0.0816534832f,-0.00433804002f,-0.220255002f,0.227059588f,0.200825021f,0.0170490537f,0.291052431f,0.120710395f,-0.221868366f,0.095211044f,-0.247582421f,0.226814896f,-0.0128908148f,-0.047731258f,-0.175815254f,0.315658808f,-0.0398993418f,-0.110593766f,-0.090920493f,0.137441635f,0.0943572521f,0.1065671f,0.111237504f,0.552971005f,-0.104935907f},
			{-0.132260501f,-0.142733797f,0.222960263f,0.237668797f,0.0267347638f,-0.218809679f,-0.212880135f,0.221443117f,0.191907406f,0.194910005f,-0.227103576f,0.125734717f,0.0301281456f,0.0191831216f,0.291314781f,0.0496153347f,0.122086577f,-0.0437602475f,0.07465031f,0.162997916f,-0.318769932f,-0.0756912678f,-0.129719198f,-0.098870337f,-0.0710414201f,0.385992199f,-0.223556638f,0.250008404f,-0.436848193f,-0.144758895f,0.0988756716f,0.17052269f},
			{0.183637917f,0.922429085f,0.626332343f,-0.221310779f,0.308808446f,-0.415956438f,-0.730522275f,0.146757543f,0.036488995f,0.658801615f,-0.530885458f,0.76745379f,-0.624109626f,-0.361660957f,0.735256016f,-0.40343225f,-0.394156724f,-0.429106265f,-0.605469525f,-0.43280825f,-0.0669826642f,0.490409255f,-0.567906916f,0.770331383f,0.260011405f,0.120310687f,0.171801701f,-0.463423669f,-0.325798362f,-0.0638664141f,0.120832846f,-0.0148196248f},
			{-0.341519564f,0.183572561f,0.640070677f,-0.282404453f,-0.28028512f,0.293554932f,-0.497729897f,0.600302339f,-0.39833951f,0.295793861f,-0.57138747f,0.317764699f,-0.391609162f,-0.725323737f,0.508166492f,-0.0580977127f,-0.496980429f,-0.0842319652f,-0.384726226f,-0.251628727f,-0.0579143055f,0.594438791f,0.150991514f,0.592511535f,-0.393793523f,0.0453757383f,0.0568028986f,0.137918547f,0.145419672f,-0.0581079423f,0.605178833f,-0.304449171f},
			{-0.165183142f,0.0480785556f,-0.151626214f,-0.3976129f,0.378265798f,-0.188273057f,-0.489078969f,-0.16916196f,0.0138946315f,0.318938166f,0.432579488f,0.710618258f,0.197455704f,-0.477248847f,-0.56394279f,0.117147841f,-0.0705184937f,-0.104774967f,-0.0796159804f,-0.0920459628f,0.397976846f,0.0845919997f,0.0698503926f,-0.235064864f,-0.464609176f,-0.132629514f,-0.0601150393f,0.386738777f,0.0914682001f,0.217010841f,-0.0246239938f,-0.325741142f},
			{-0.249192074f,-0.0910258219f,0.565113842f,-0.211118013f,0.035934113f,-0.0635590255f,0.506795228f,0.122024894f,-0.391960561f,-0.0811705664f,-0.11779353f,0.260210693f,-0.151676953f,-0.501601398f,-0.43140465f,0.171422213f,0.497525781f,0.0491503626f,0.026381731f,0.148776323f,0.197044566f,-0.0939224362f,0.202171236f,0.337398291f,-0.0898304805f,0.380011916f,0.043300923f,-0.296045393f,-0.250085026f,0.276730746f,0.235667259f,0.0154105565f},
			{-0.0989385396f,0.377343297f,-0.285837978f,-0.23101753f,0.166106269f,-0.101886608f,-0.00132246024f,-0.042200774f,0.0871613771f,0.363410264f,0.0233889222f,0.166264281f,-0.529352188f,-0.0125790369f,-0.21772112f,-0.314696193f,-0.226737961f,-0.0862703025f,0.236485019f,-0.342473119f,0.00790901762f,-0.12501201f,-0.0846048295f,0.258910954f,0.138940811f,0.345314711f,-0.039893195f,-0.179691613f,-0.0578000993f,0.0626123995f,0.0455910452f,-0.279987782f},
			{0.0233643614f,0.0869464502f,0.679575682f,0.54610306f,-0.314456105f,0.00568252569f,-0.190100864f,-0.289905071f,0.111704096f,0.274922073f,-0.185398266f,-0.149034739f,-0.511727214f,-0.0287587997f,-0.275227904f,-0.225023791f,-0.280653328f,-0.144669518f,-0.486750573f,-0.362742007f,0.530533493f,-0.368407488f,-0.22886087f,0.470484644f,0.833441198f,-0.325660229f,-0.0950814709f,0.194328621f,0.530436814f,-0.254805416f,-0.0537286736f,0.159401029f},
			{0.112256117f,0.0773151368f,-0.0267250221f,-0.202186897f,0.0421860851f,0.0200649537f,-0.0192459021f,-0.0863343403f,0.239551082f,0.212617561f,0.139064789f,0.040611133f,0.0764760524f,-0.0321097746f,-0.320815623f,0.125003263f,0.0494794436f,0.557142913f,0.430322647f,0.0757054985f,-0.0878121108f,-0.265273213f,0.393668443f,0.07632716f,0.104533255f,-0.47861582f,0.239463583f,0.214760542f,-0.332335919f,-0.217144117f,0.15805003f,0.082741119f},
			{-0.0754382759f,0.0882664844f,-0.0383171141f,0.257544249f,0.324587733f,-0.488124937f,0.0967821479f,-0.173438102f,0.00820192415f,-0.216188341f,-0.161732823f,-0.0395439193f,0.633972228f,-0.295341909f,0.29208377f,-0.0887722895f,0.0969756022f,-0.247201085f,0.0644724667f,0.615184128f,0.0144307381f,0.46420753f,0.424666524f,0.0212437697f,0.254056454f,0.119293094f,0.213785633f,0.237794861f,0.197752699f,-0.342239529f,0.266989231f,-0.362998515f},
			{0.202105626f,0.222282767f,0.251013726f,0.120202556f,0.388015598f,0.205380082f,-0.146779612f,-0.0764425769f,-0.352933556f,-0.145526379f,0.457875431f,0.14615941f,-0.0936597511f,-0.152381539f,-0.0463707335f,-0.266752243f,-0.0933712572f,0.188178197f,0.406470388f,0.211412489f,-0.764189899f,0.0039758468f,0.0337366574f,0.0223410781f,0.315724432f,-0.52404964f,-0.152622253f,0.276704073f,-0.0620813668f,0.241318598f,-0.0181306433f,0.0547288395f},
			{-0.147417024f,0.293319911f,0.192548111f,0.320169747f,0.194364011f,0.15327616f,-0.234634295f,-0.0689099804f,-0.151868507f,0.0725670755f,0.355877101f,-0.211694911f,-0.0264401063f,0.540996075f,-0.218121216f,-0.22540316f,0.148454621f,0.290883511f,0.120885842f,0.501544893f,0.20701313f,0.243388683f,0.388641834f,0.520363927f,-0.351387739f,-0.516072035f,0.366335779f,0.0486968793f,0.335835725f,0.104889795f,-0.618791223f,-0.275919467f},
			{-0.413543105f,0.469830304f,0.45997861f,0.0676219761f,0.17209439f,-0.600381017f,-0.6646474f,0.302966595f,-0.294495046f,0.410306334f,-0.152361885f,0.291019499f,-0.0624106415f,-0.349685669f,0.502239287f,-0.104364358f,-0.132793218f,0.119103059f,-0.02462334f,-0.235767245f,0.387940228f,0.397810668f,-0.0731334835f,0.743909538f,-0.508653104f,-0.348422378f,-0.422501504f,-0.857739866f,-0.143438488f,0.215373352f,0.10070283f,0.280250281f},
			{0.281139821f,0.488399714f,0.295499712f,0.0763021484f,-0.08320079f,-0.41356203f,-0.652041793f,0.00802660827f,-0.249063581f,0.0897367522f,-0.0546517745f,0.594147444f,-0.780514777f,-0.41563338f,-0.0487973988f,0.105016515f,-0.212564811f,-0.432482064f,-0.157611087f,-0.276323915f,-0.0712755248f,-0.110577591f,-0.223987907f,0.582689106f,0.0615069307f,0.0760546997f,0.141061991f,-0.0473130755f,-0.4511998f,-0.250730842f,0.431990504f,0.142254278f},
			{0.287691623f,0.173811167f,0.390792638f,-0.0316232704f,0.416340083f,0.20241116f,-0.508570433f,0.357449472f,0.341833353f,0.181803167f,-0.4081662f,0.441240221f,-0.388247013f,-0.503691971f,-0.284763068f,-0.784251511f,-0.756308317f,-0.511971056f,-0.553652883f,-0.0276789702f,0.544481397f,-0.0462720208f,-0.52741152f,0.341908514f,0.235398382f,0.0149058513f,0.209376857f,-0.66496563f,-0.148867607f,0.0268661082f,0.214852229f,0.839258373f},
			{0.0574994721f,0.317069143f,0.0393384807f,-0.00377733679f,-0.0618107617f,-0.1416765f,-0.166655064f,0.151624873f,-0.304398775f,0.23715581f,0.147330076f,0.170873076f,-0.199535161f,0.0850604773f,0.0490121357f,0.215424716f,-0.50229466f,-0.0557973757f,-0.54168731f,-0.397616625f,0.312362432f,0.333688885f,-0.241279185f,-0.346824348f,-0.78049159f,-0.114647076f,0.680304527f,-0.0421653613f,-0.32399559f,0.207030162f,-0.4496108f,-0.10902527f},
			{0.0260938574f,-0.0194465872f,0.179707304f,0.0623020418f,0.297442436f,-0.159842625f,0.215701148f,0.457907498f,-0.265861332f,-0.1583592f,0.348183155f,-0.146073267f,0.437529534f,-0.11389105f,0.439431727f,-0.0666417331f,0.114308879f,0.340217292f,-0.0982452333f,-0.398675978f,-0.132310703f,0.157803312f,-0.381697357f,0.277960837f,-0.105602898f,0.286721438f,-0.664505959f,-0.196323633f,-0.454379678f,-0.299450845f,0.117864683f,-0.0751005486f},
			{-0.0651318729f,-0.0537496246f,-0.0082648145f,-0.256622553f,0.299849451f,0.195218429f,0.106488712f,0.148730442f,0.0619779564f,0.569441974f,0.0059688054f,-0.189401463f,-0.0837810487f,-0.252523363f,-0.288033366f,-0.304239601f,0.0542816631f,0.0330260694f,0.0451796912f,-0.334149927f,0.229400665f,0.204117686f,0.0158792287f,-0.0950518847f,0.163134232f,0.0383087508f,-0.4187769f,0.0161491875f,0.0581855141f,-0.316700459f,0.0617689081f,-0.417586714f},
			{0.345383734f,0.323977321f,-0.116822019f,0.102643117f,-0.498530865f,-0.302775264f,-0.082003139f,-0.252959102f,0.134822339f,0.577846766f,-0.295231968f,-0.325221479f,0.166139632f,0.417488486f,-0.239053801f,-0.034300141f,0.533137381f,-0.499027103f,-0.315865546f,-0.28526023f,-0.142351598f,0.235488012f,0.103372172f,-0.353870004f,0.179394037f,-0.156917751f,0.282931149f,-0.167606145f,-0.190182582f,0.0935209394f,0.223528326f,0.0952143669f},
			{-0.43486467f,0.142965019f,-0.316139221f,0.0769978985f,-0.253540605f,0.110128336f,-0.214989424f,-0.309282243f,0.136691719f,0.120907448f,-0.14940773f,0.269996464f,-0.0072686607f,0.0153542943f,0.142318964f,-0.256897807f,0.181659579f,-0.211745456f,-0.0912680551f,0.183879972f,-0.270995557f,-0.600905538f,0.453435928f,0.761579394f,-0.0602252223f,-0.50896734f,-0.125543967f,-0.0784175396f,-0.0720003843f,-0.333660603f,0.174748302f,0.112967461f},
			{-0.385985494f,0.301216274f,0.641999483f,0.0502156951f,-0.136812195f,-0.0758928582f,0.111447908f,-0.394854546f,0.0575786754f,0.0258523393f,0.389083862f,0.0299777482f,0.42144087f,-0.377669513f,0.13656114f,0.0558741167f,-0.285529524f,-0.0980654284f,0.291302025f,-0.249705374f,-0.379329175f,-0.0229226612f,-0.322825223f,0.0285374708f,0.0193881169f,-0.449638933f,-0.459070593f,0.16155234f,-0.21428214f,-0.811454475f,0.226457074f,0.0248804316f},
			{-0.184258372f,-0.2945759f,0.1915223f,0.108798146f,0.651118577f,0.141398966f,0.0920430571f,-0.0368813947f,0.23317188f,0.207435459f,0.319923818f,-0.188448802f,-0.0841690674f,-0.155905262f,0.167029276f,0.416852564f,-0.0749519542f,-0.151607737f,0.146820307f,-0.158776283f,0.374457479f,-0.512595713f,-0.175085232f,-0.24123168f,-0.687503278f,-0.263630241f,-0.278065026f,0.088461943f,0.199963719f,-0.243976519f,-0.300659716f,-0.0793680325f},
			{0.270895451f,-0.1839571f,-0.169162795f,0.0881902501f,0.00255826209f,0.164515018f,-0.00352358655f,0.23729299f,-0.267256021f,0.0544300787f,-0.111861981f,-0.247272745f,-0.403688282f,0.139131531f,-0.0228368472f,-0.272265434f,-0.0798983946f,0.227050915f,-0.588883996f,-0.386430442f,-0.178148434f,0.384941489f,0.0629994199f,0.265362471f,-0.294388294f,-0.289062917f,0.115625001f,0.0150463674f,0.138958454f,-0.110054813f,0.132984251f,0.0656454563f},
			{0.200818673f,0.306275487f,-0.287464589f,-0.580242217f,0.362423688f,0.199201122f,-0.269706696f,-0.413013101f,0.0319770426f,0.33243677f,0.346904874f,0.254385412f,-0.118641436f,-0.230605334f,0.126374394f,-0.0820914283f,-0.281365544f,0.510117948f,0.433632672f,0.208763123f,-0.163526133f,0.310666114f,0.0688450858f,0.25561291f,0.293880612f,0.164052129f,0.191070855f,0.0877078474f,0.0512774512f,-0.411588639f,0.100049987f,-0.1363592f},
			{-0.330453515f,0.442079246f,0.44550705f,0.413452208f,-0.00897731539f,0.404780507f,0.00810774695f,0.0360926725f,-0.282333106f,0.0922009498f,0.0445338413f,-0.34511739f,-0.0290006157f,-0.0205860846f,0.427705735f,0.226009697f,-0.050756231f,0.0645406246f,-0.0399510637f,-0.0474634729f,-0.324880987f,-0.0593754239f,-0.192425624f,-0.329338998f,0.1319969f,0.101024099f,-0.461325884f,-0.0413002819f,0.287088752f,0.306824714f,0.225958958f,0.0337626711f},
			{-0.218189761f,-0.251791745f,0.118268862f,0.159371361f,0.238314644f,0.363872468f,0.153533444f,-0.458567291f,-0.0501027219f,0.0198277794f,-0.0494787171f,-0.129281327f,0.107782759f,-0.116532974f,-0.162951872f,-0.00625739852f,-0.157666534f,-0.0624261908f,0.0379460007f,-0.281707495f,-0.143430874f,0.335294932f,-0.246000797f,-0.55027777f,-0.397415519f,-0.0174135473f,0.00798280723f,0.0755131319f,0.397580713f,-0.690122902f,0.111632951f,0.361625552f},
			{-0.291191727f,-0.0328302383f,-0.248539984f,-0.220029652f,-0.0472818837f,0.494212717f,0.687512934f,-0.252493054f,0.443471044f,-0.079544045f,0.580575347f,-0.079667367f,0.161499515f,0.210702658f,0.756615996f,0.300149411f,-0.0523257442f,0.239662662f,0.0555814058f,0.040936023f,0.0968632177f,-0.0348864421f,0.266194791f,-0.069073163f,0.0189481955f,0.0830654874f,-0.500122726f,0.408551663f,-0.261343777f,-0.434687793f,-0.0905775577f,-0.0152532877f},
			{-0.179062515f,0.172277719f,-0.273380756f,-0.120898269f,-0.343603283f,-0.0360673815f,0.248622283f,-0.24425222f,0.00871908572f,0.0453335382f,-0.482499331f,-0.43418166f,0.21014896f,-0.0240150932f,0.00733916601f,0.079654105f,0.105543092f,0.283394635f,-0.13932322f,-0.0272173304f,-0.211187199f,-0.0632999092f,0.536955535f,-0.108166918f,-0.640901089f,-0.439969063f,-0.215089157f,-0.166055992f,-0.156556264f,0.00186569651f,-0.151078582f,0.33685118f},
			{-0.174176678f,-0.219740495f,0.0733000264f,-0.384123027f,0.219455525f,0.021804316f,-0.0445114933f,0.43326056f,-0.209260792f,0.592276573f,-0.04966956f,-0.43656975f,0.123985596f,-0.273506612f,-0.119381711f,0.00450879894f,0.204888999f,-0.233940065f,0.269909412f,0.127058715f,0.365746379f,0.160513937f,0.391245216f,-0.381729245f,-0.0367238298f,-0.232709244f,-0.0150728356f,-0.15259099f,-0.0672718212f,0.439780712f,-0.0179963037f,0.085061118f},
			{-0.0599716827f,-0.0113930674f,0.0205948297f,0.113488391f,0.298873484f,0.413228273f,0.144239172f,0.260120988f,-0.314096779f,-0.0205294024f,0.221526206f,0.171946153f,-0.00244078576f,0.132117018f,0.190914258f,0.368067145f,0.113535918f,-0.016046783f,0.0536650345f,-0.756676197f,0.105419792f,-0.941879511f,-0.117032029f,0.188165516f,0.0481105112f,-0.300137818f,-0.183863953f,0.352125883f,-0.163005963f,0.490424037f,0.0523750484f,0.174151659f}
		},
		{0.000103768863f,0.0110348361f,0.0153873768f,0.070212394f,-0.0674106702f,-0.0281927753f,0.00587534718f,0.0656932369f,-0.00370498863f,0.00418511312f,-0.012121507f,-0.00584960682f,-0.0363444351f,-0.0333269984f,0.00885067228f,0.0760090128f,0.0122318212f,-0.0655482039f,0.0227411631f,-0.0429955684f,0.0925122574f,-0.0347754806f,0.0332377143f,0.0382646509f,-0.0492571257f,-0.0168873779f,-0.0420888364f,0.021758534f,0.0173528995f,-0.100282073f,0.00293536694f,0.0384941958f},
		{
			{0.406283081f,0.0295484923f,-0.250586003f,-0.0254050959f,-0.0109438654f,-0.339138687f,-0.0619301423f,-0.185548022f,0.231089443f,0.00865296833f,-0.0706989393f,-0.0265454818f,0.0537642315f,0.156246036f,-0.251981318f,-0.258347631f},
			{0.23535496f,-0.150054142f,-0.497465611f,-0.184396207f,0.43735671f,-0.679490209f,-0.284413069f,0.539596736f,-0.00400009193f,0.943509161f,0.394298762f,0.455634296f,0.247148097f,-0.294803381f,0.677490771f,0.197007328f},
			{0.449638605f,0.331271738f,0.073417373f,0.0165777672f,0.285972774f,-0.0471124798f,-0.00764243305f,0.267267376f,0.0783785731f,-0.0933352336f,-0.0710929856f,0.351696491f,0.089062348f,0.0960699618f,0.279855877f,-0.191901177f},
			{0.4868415f,0.103593618f,-0.155310541f,0.369137466f,-0.108771786f,-0.402027935f,-0.230889797f,-0.261682719f,0.117905438f,-0.0353687406f,-0.206148803f,0.21881403f,0.0931348875f,0.199264482f,-0.0624092445f,0.220086679f},
			{-0.524528027f,-0.132168368f,-0.513151944f,0.0134423347f,0.0133501021f,0.265378714f,0.320040047f,0.0370290987f,-0.0854617357f,0.15038982f,-0.184171438f,0.0712888166f,0.256227732f,-0.0967566893f,0.232780337f,0.116157971f},
			{0.0364229605f,0.310068637f,0.257074386f,0.0551266707f,-0.207981035f,-0.180209458f,-0.0645099878f,0.126546204f,-0.186416551f,0.0827729777f,-0.40489611f,-0.0614744015f,-0.000436162256f,0.682668805f,-0.549848199f,0.330129266f},
			{0.200495631f,0.146778449f,0.307423443f,0.235362053f,-0.0915975049f,0.478147626f,0.0115375668f,0.178025112f,-0.101329863f,-0.0179933105f,-0.371672511f,0.085506469f,0.246920347f,0.122768097f,-0.179298431f,-0.263097316f},
			{-0.443990201f,-0.552428663f,-0.320428699f,0.0930085331f,0.295092165f,0.739683211f,-0.095874168f,0.362580866f,0.0274415873f,0.0774555206f,0.0928876847f,0.109836765f,-0.0162814092f,-0.0830606967f,-0.436597437f,-0.412874967f},
			{0.171286628f,0.00576403318f,-0.219353378f,-0.0772187635f,0.300051928f,0.00501825754f,-0.234467015f,0.323086888f,0.405684233f,0.199119925f,0.367552996f,0.266866595f,0.346037447f,0.110664748f,0.221630305f,0.0786480829f},
			{-0.496905267f,0.0966666341f,-0.342509538f,-0.183570534f,0.331046253f,0.215531841f,0.377437204f,-0.044883877f,-0.369845688f,0.000932217867f,0.0622104146f,0.0526611432f,0.275159955f,-0.214126185f,0.163256928f,-0.312044561f},
			{0.12230321f,-0.05564842f,-0.101787671f,-0.0393270142f,-0.036078807f,-0.0532064959f,0.468463689f,-0.0894546807f,-0.0548978932f,-0.496864319f,-0.334801376f,-0.0192436147f,-0.159289747f,0.346686274f,0.00199733302f,0.254311383f},
			{-0.353922099f,-0.151600406f,-0.190990806f,-0.0524805747f,0.492513925f,-0.626737595f,-0.561214328f,0.0319895484f,0.0767299235f,0.388154298f,0.220183104f,0.144183487f,0.317520738f,0.215266064f,0.119061135f,0.112485304f},
			{0.154361889f,-0.150957555f,0.337158322f,0.0457739234f,0.0484941341f,0.3891159f,-0.584992409f,-0.391837001f,-0.422653824f,-0.131952554f,-0.0695188418f,-0.419066638f,-0.257407814f,-0.218110383f,0.675278425f,0.435831487f},
			{0.411288023f,-0.023399964f,-0.330860168f,-0.499019176f,-0.000850221957f,-0.256831855f,-0.121055827f,-0.628043771f,-0.0923862979f,0.0696550533f,-0.0777058005f,0.0857361108f,-0.229604274f,0.223725826f,-0.49886933f,0.229041323f},
			{-0.118470274f,-0.348799676f,0.163313672f,0.0363077708f,0.257653981f,-0.0961604044f,0.387519717f,0.286508501f,0.0619511977f,0.331712425f,0.6160267f,0.582980335f,-0.22975859f,-0.161898196f,0.394272268f,-0.372494459f},
			{-0.428725213f,-0.150190815f,0.368179053f,-0.0077915201f,-0.158812657f,-0.14773488f,-0.114948228f,-0.209810913f,0.649160206f,0.0970953405f,0.211881354f,-0.0887173191f,-0.0653344244f,-0.13888745f,-0.776103139f,-0.413171172f},
			{-0.360183984f,-0.491627991f,-0.199061796f,0.459195018f,-0.0882639065f,0.438400388f,0.209078491f,0.114352912f,-0.34480682f,0.0971414968f,0.0847533196f,-0.205821231f,0.0328459181f,0.245679125f,-0.218666583f,-0.223414466f},
			{-0.092663832f,0.0997629315f,0.294263214f,0.106319278f,-0.148930743f,0.372299939f,0.379487187f,0.215944588f,0.333901852f,-0.217020348f,0.264285803f,-0.318022251f,0.0679770783f,0.293866754f,-0.174233094f,-0.300304204f},
			{0.114768744f,-0.370421559f,0.359342337f,0.456244975f,-0.232913986f,0.148055449f,-0.0949399248f,-0.218897805f,0.186889246f,-0.0817154944f,0.297370434f,-0.167439252f,0.200135514f,0.0927955657f,0.195662811f,-0.124325514f},
			{0.402095824f,0.0958430395f,-0.182667986f,0.42212829f,-0.00231092563f,0.375463992f,0.612946033f,0.177011922f,-0.256203413f,0.0804207399f,-0.296492219f,-0.0727469772f,-0.2914159f,0.648558736f,-0.0800783709f,0.303731084f},
			{-0.032752227f,-0.650236487f,-0.588502109f,0.206050217f,0.0273905247f,0.0659588128f,-0.345797628f,0.0169337075f,0.588057101f,0.314999431f,0.180899665f,-0.0189892706f,-0.07504493f,-0.663470387f,0.0263687838f,0.129967898f},
			{-0.525912941f,-0.256584942f,0.0396841057f,-0.465738446f,0.271277517f,-0.717358768f,-0.111178659f,0.387885034f,0.079709053f,-0.416223705f,0.0185876358f,0.75607729f,-0.459460676f,-0.144751683f,0.0546717681f,0.100905634f},
			{-0.0863312706f,0.150076926f,0.285362422f,0.670627177f,-0.11447823f,0.275915951f,-0.201083004f,0.145977974f,-0.255402505f,-0.0710943118f,-0.0386039279f,-0.502158523f,-0.099904649f,0.458708376f,-0.0155751444f,-0.114468373f},
			{-0.0408394225f,0.153744012f,-0.58509618f,-0.327042133f,0.315397739f,0.00435139798f,0.0275262799f,0.562812388f,0.192922369f,0.302289754f,0.721111f,0.165179551f,-0.0796772614f,0.203660637f,0.167850748f,-0.156664655f},
			{-0.0741712674f,0.636366963f,-0.11012876f,-0.170567021f,0.240232527f,-0.012087618f,-0.0518662371f,0.142155215f,-0.351034701f,0.0958088413f,0.47089389f,0.0310110934f,-0.0988999158f,-0.133260056f,-0.0568089783f,-0.0136379385f},
			{-0.110726297f,0.254971027f,-0.414240122f,0.219680175f,-0.0979392827f,0.100848533f,-0.276198387f,0.32615906f,0.288449734f,0.23441793f,-0.376677483f,0.200985387f,0.0922413841f,-0.394007921f,-0.0116773248f,0.100448586f},
			{0.205947593f,0.0443153419f,0.0728078559f,0.421256155f,0.266068131f,-0.668414533f,-0.0308235493f,-0.0812557489f,-0.460867316f,0.00834640302f,0.28861928f,-0.27164197f,0.0959543884f,-0.183798015f,-0.184643313f,0.412862569f},
			{-0.192356899f,0.059894532f,-0.200162128f,0.525809348f,0.114271872f,0.0237013251f,0.258776903f,-0.443610162f,0.334283561f,-0.0800954103f,-0.158866659f,-0.113102525f,-0.197066173f,0.237209037f,-0.0786408558f,0.122289546f},
			{0.576180041f,0.214639112f,-0.229883119f,0.905753553f,-0.577831268f,0.553677142f,0.626104414f,-0.39237541f,0.642904282f,0.320610374f,0.143446833f,-0.0903797075f,-0.120624296f,0.267942667f,-0.14109543f,0.631407976f},
			{0.134249985f,-0.297797829f,0.205973357f,0.178723365f,0.21027723f,0.146820843f,-0.108766109f,-0.119224109f,-0.14366819f,-0.0873662159f,0.0675423592f,0.14187777f,-0.0641275346f,-0.732075036f,-0.273251772f,0.206568494f},
			{0.0415002555f,0.158337787f,-0.367598146f,0.338508368f,-0.00624027802f,0.0673643127f,0.600586116f,0.419063717f,-0.073383905f,-0.193474039f,-0.091225177f,0.035684891f,-0.0216596797f,-0.0841981024f,0.3934865f,-0.0457466319f},
			{1.00177145f,0.0470964275f,0.410360396f,-0.0374044366f,0.369570524f,-0.298257709f,-0.271943897f,0.266390383f,0.436625689f,0.0570786037f,-0.228329509f,-0.210217908f,-0.252079546f,-0.513021171f,-0.0363415778f,0.194965065f}
		},
		{0.148731917f,-0.0131812356f,0.145352453f,0.025636116f,0.0161229633f,0.0169784483f,0.0363932289f,0.00177147333f,0.0617419183f,0.0250269342f,0.000892538344f,0.0354687274f,0.00996958837f,0.0117767053f,-0.0448938124f,-0.0316680148f},
		{-0.540208876f,-0.894375086f,-0.714052379f,-0.150521994f,0.794556856f,-0.597194016f,-0.220997468f,0.600545466f,0.524853647f,0.472703725f,0.0491764024f,0.421952993f,0.210117087f,-0.53946656f,0.573510885f,-0.413985133f},
		-0.0114512378f
	},
	{
		{
			{0.0786776096f,-0.268522739f,0.19376567f,0.242852762f,-0.503755093f,-0.336221308f,0.0330082513f,-0.0816534832f,-0.00433804002f,-0.220255002f,0.227059588f,0.200825021f,0.0170490537f,0.291052431f,0.120710395f,-0.221868366f,0.095211044f,-0.247582421f,0.226814896f,-0.0128908148f,-0.047731258f,-0.175815254f,0.315658808f,-0.0398993418f,-0.110593766f,-0.090920493f,0.137441635f,0.0943572521f,0.1065671f,0.111237504f,0.552971005f,-0.104935907f},
			{-0.132260501f,0.0523035303f,0.316891015f,0.270860344f,0.0660094991f,-0.384643018f,-0.213171795f,0.318277001f,0.191907406f,0.272118777f,-0.282752663f,0.276580781f,0.0351814516f,-0.113307878f,0.317876369f,0.179898337f,0.22679235f,-0.0693810433f,-0.122040369f,0.121506609f,-0.364863515f,0.00379664754f,-0.27476564f,0.00932384003f,-0.0710414201f,0.385992199f,-0.223556638f,0.19682084f,-0.567246497f,-0.113035925f,0.13545306f,0.22822991f},
			{0.183637917f,1.2964654f,1.05845273f,-0.112407476f,0.17126821f,-0.836712062f,-1.14677823f,0.217967883f,0.239102259f,0.946251512f,-0.792728364f,1.05630183f,-0.0145318499f,-0.610472322f,1.17980909f,-0.70161289f,-0.230692059f,-0.79989922f,-1.04745603f,-0.726445258f,-0.0561092868f,0.839599013f,-0.762306511f,1.19838202f,0.812766552f,0.115293853f,0.171801701f,-0.61006552f,-0.695505381f,0.28379488f,0.449994653f,0.298337579f},
			{-0.341519564f,0.1518929f,0.546062946f,0.0928450897f,-0.175981134f,0.475934714f,-0.925836444f,0.538858712f,-0.693736196f,0.0710938275f,-0.570777774f,0.146926627f,-0.834899902f,-1.1814667f,0.363550454f,-0.927835107f,-0.437654614f,0.138143286f,-0.225742489f,-0.241545141f,0.53205663f,0.769708931f,-0.00810678583f,0.503911674f,-0.864883542f,0.0462887697f,0.0568028986f,0.1993341f,0.533258915f,0.725509167f,0.803355336f,-1.17989504f},
			{-0.165183142f,0.0980078951f,-0.191005185f,-0.307994515f,0.281838298f,-0.399862677f,-0.539004624f,-0.0576135926f,0.111202359f,0.248808041f,0.456657887f,0.730964482f,0.115233831f,-0.17245172f,-0.272455573f,0.00911454111f,-0.0338158496f,-0.0471605286f,-0.113284722f,-0.0586420186f,0.34694466f,0.0906761885f,0.194797829f,-0.170874178f,-0.219226703f,-0.132419333f,-0.0361996032f,0.284264654f,0.152202442f,0.301699936f,0.0756094083f,-0.198952079f},
			{-0.249192074f,-0.191017166f,0.527977467f,-0.548665047f,0.199683055f,-0.15303123f,0.243863001f,0.240449443f,-0.018317448f,-0.095605284f,-0.163406447f,0.217527628f,-0.306928217f,-0.248447478f,-0.315020651f,0.242618978f,0.638354599f,0.177494064f,-0.0408012122f,-0.0811517611f,0.35167411f,0.0999742374f,0.199552372f,0.430548906f,-0.685658872f,0.371795624f,0.0537798926f,-0.150135994f,-0.227337912f,0.350583583f,0.447131664f,-0.0169112347f},
			{-0.0989385396f,0.377343297f,-0.285837978f,-0.23101753f,0.166106269f,-0.101886608f,-0.00132246024f,-0.042200774f,0.0871613771f,0.363410264f,0.0233889222f,0.166264281f,-0.529352188f,-0.0125790369f,-0.21772112f,-0.314696193f,-0.226737961f,-0.0862703025f,0.236485019f,-0.342473119f,0.00790901762f,-0.12501201f,-0.0846048295f,0.258910954f,0.138940811f,0.345314711f,-0.039893195f,-0.179691613f,-0.0578000993f,0.0626123995f,0.0455910452f,-0.279987782f},
			{0.0233643614f,0.304438889f,0.780601144f,0.45033586f,-0.309658557f,0.0931801647f,-0.197935417f,-0.130545408f,0.0396833681f,0.425741613f,-0.0642568022f,-0.158221781f,-0.2639893f,-0.223356977f,0.0261482671f,-0.0208730754f,-0.293636382f,-0.0563859083f,-0.401791185f,-0.220385283f,0.398774058f,-0.344353527f,-0.262957782f,0.413009048f,0.917543828f,-0.303492934f,-0.0950814709f,0.189885348f,0.564712882f,-0.241842955f,-0.116950877f,0.236595288f},
			{0.112256117f,0.37154457f,-0.0245351847f,-0.2726807f,0.0933183581f,-0.0865613222f,-0.323644251f,-0.053948231f,0.426587135f,0.172211736f,0.0495874025f,0.144619271f,0.0743619204f,-0.277451634f,-0.408157796f,-0.114456706f,0.120407984f,0.465235174f,0.34928751f,0.146572277f,0.0387094952f,-0.561602235f,0.451274574f,0.152975604f,0.261872709f,-0.44679448f,0.239463583f,0.231554449f,-0.330440134f,-0.261628926f,0.212932467f,0.192454144f},
			{-0.0754382759f,0.14274092f,-0.151365429f,0.222652331f,0.430915326f,-0.431220353f,0.281833023f,-0.0691922083f,-0.188782901f,-0.0860252753f,-0.166459963f,0.140406996f,0.766404927f,-0.104355656f,0.150409326f,0.0124955447f,0.189363465f,-0.156782031f,0.103314564f,0.561355174f,0.0886404589f,0.487750798f,0.662225604f,0.0136143928f,-0.0914228186f,0.0860623568f,0.213785633f,0.334748656f,-0.0600927733f,-0.401466638f,0.357631177f,-0.441290379f},
			{0.199568167f,0.174513131f,0.296335667f,-0.0372172706f,0.144885853f,0.132181123f,-0.19668518f,0.0206622165f,-0.153229967f,-0.248781189f,0.399006605f,-0.0807783008f,-0.225891516f,-0.0711671636f,0.0265885796f,-0.182518601f,-0.0689682662f,0.422684014f,0.422029108f,0.292377889f,-0.371088624f,0.246376902f,-0.0705199912f,0.0665575415f,0.289984167f,-0.532725811f,-0.152622253f,0.411279172f,-0.238045275f,0.176194385f,-0.074088186f,0.0765096396f},
			{-0.147417024f,0.248907745f,0.196735874f,0.385152608f,0.163087681f,0.0842698365f,-0.065970622f,-0.0152513264f,0.208209649f,-0.166353375f,0.299315393f,0.100025937f,-0.0341559537f,0.501336336f,-0.191366136f,-0.115546927f,0.101220317f,0.158896819f,0.130769372f,0.54001683f,0.111810051f,0.393372357f,0.38412708f,0.503081679f,-0.205689088f,-0.502616167f,0.374509364f,0.219935358f,0.230008632f,0.194263652f,-0.368435144f,-0.358222693f},
			{-0.411017209f,0.27313444f,0.245763093f,0.32637313f,0.348615885f,-0.513252735f,-0.361063749f,0.0983657464f,-0.579741418f,0.0458992757f,0.0841869786f,0.0913359448f,-0.0713814124f,0.546536982f,0.18527475f,-0.219733655f,-0.102021955f,0.287254125f,0.205749497f,-0.108910322f,0.377700299f,0.5069381f,-0.107344717f,0.531483531f,-1.21682656f,-0.363016307f,-0.389947087f,-1.45581472f,0.0199385956f,0.422920078f,0.147702187f,-0.521270752f},
			{0.283665717f,0.258820206f,0.0962405205f,-0.205968887f,0.0863669813f,0.00484928349f,-0.673583448f,-0.163155168f,-0.427466333f,-0.0634317994f,0.0586788133f,0.474247575f,-0.719129741f,0.105006754f,-0.673380733f,-0.153249696f,-0.260786414f,-0.520011067f,-0.13670218f,-0.467289209f,-0.0172137376f,0.0608447231f,-0.304783046f,0.494110107f,-0.446747065f,0.080206342f,0.129853547f,0.318917066f,-0.309740335f,0.282844961f,0.611067593f,-0.501253128f},
			{0.290217519f,0.168326378f,0.119818829f,-0.000459006813f,0.788393199f,0.273639321f,-0.159233302f,0.342356324f,-0.0462264866f,0.573310554f,-0.274276048f,0.33620593f,-0.312775344f,-0.44623816f,-0.225201041f,-0.50131613f,-0.504922211f,-0.588710964f,-0.421774596f,-0.259357274f,0.0751021057f,-0.225417316f,-0.398796976f,0.0883524716f,-0.150209174f,0.0312305614f,0.197014466f,-0.572959363f,0.0643516257f,0.403438181f,0.0949945673f,0.418278843f},
			{0.0600314364f,0.221935064f,0.173112422f,0.101879373f,-0.116652176f,-0.214631572f,-0.157310635f,0.266833425f,-0.403039455f,0.390623569f,0.119168639f,0.178374067f,-0.347639322f,0.0602112748f,0.193346217f,0.172776401f,-0.590136409f,-0.0976822451f,-0.644643664f,-0.528868139f,0.312804699f,0.223557085f,-0.28526774f,-0.228985474f,-0.741504014f,-0.110688888f,0.663760483f,-0.164229289f,-0.194235817f,0.192207173f,-0.389450401f,-0.0827889666f},
			{0.0232517291f,0.168279558f,0.318371207f,0.15452987f,0.0662648752f,-0.217948556f,0.120156564f,0.565017879f,-0.181626916f,-0.229701787f,0.240805492f,0.0549232513f,0.435499102f,-0.298815221f,0.643112779f,-0.208684474f,-0.0141278971f,0.298433304f,-0.262356311f,-0.494241536f,-0.228348494f,0.263359249f,-0.478193581f,0.448825121f,0.022326231f,0.268473268f,-0.65698117f,-0.317628205f,-0.387478888f,-0.213640556f,0.301866353f,0.0897742733f},
			{-0.0678550526f,-0.258314997f,-0.194178417f,-0.435150713f,0.421614617f,0.401298076f,0.311117649f,-0.0661408901f,0.12954621f,0.45855701f,0.206800774f,-0.2410191f,-0.193737477f,-0.145800665f,-0.415548891f,-0.180609182f,0.22207661f,0.166073993f,0.22979784f,-0.356732607f,0.0288758725f,0.0817001462f,0.180087864f,-0.279721022f,-0.000849435746f,0.0201919563f,-0.411441594f,-0.0228896551f,0.315773249f,-0.158857018f,-0.0443462618f,-0.56859076f},
			{0.342569441f,0.35571456f,-0.0998858958f,0.0945760012f,-0.624866605f,-0.22896409f,-0.0632363856f,-0.246975392f,0.258915901f,0.561351299f,-0.319097608f,-0.204290852f,0.099247843f,0.35322243f,-0.178957999f,-0.11673478f,0.521047771f,-0.551499367f,-0.37803033f,-0.347831726f,-0.29921931f,0.249183863f,0.0766085908f,-0.318956196f,0.160508335f,-0.176444352f,0.289756179f,-0.260301173f,-0.0961450562f,0.25095275f,0.307727754f,0.119019575f},
			{-0.437651783f,0.171099558f,-0.3005777f,0.0675653443f,-0.376157492f,0.183213905f,-0.197673202f,-0.299827576f,0.255576789f,0.0992112234f,-0.174075499f,0.38728705f,-0.0745506361f,-0.0404096842f,0.203395396f,-0.333195835f,0.171564639f,-0.258350581f,-0.151588604f,0.125921965f,-0.424949676f,-0.581363976f,0.429585934f,0.797179461f,-0.083713606f,-0.527676046f,-0.118472345f,-0.171156272f,0.0160524715f,-0.174825668f,0.257793307f,0.134465247f},
			{-0.388287097f,0.415590137f,0.662319183f,0.22029224f,-0.066754058f,-0.214903191f,0.117184214f,-0.430686504f,-0.0255573355f,0.0446921773f,0.448010057f,0.145702466f,0.439160675f,-0.531473935f,0.317015976f,-0.139864445f,-0.296248466f,0.072132796f,0.318075925f,-0.0337826945f,-0.878467798f,0.109417707f,-0.305564553f,0.0820201859f,0.0893059969f,-0.467884928f,-0.451849014f,0.0433875844f,-0.0146668823f,-1.00865483f,0.322919458f,0.218980804f},
			{-0.186754808f,-0.280664563f,0.190244615f,0.377193809f,0.559467077f,0.140241712f,0.249214858f,-0.111367844f,0.150543988f,-0.0238071885f,0.423782974f,-0.140701398f,0.0598057844f,-0.321556449f,0.0500955507f,0.589705586f,-0.0999298617f,0.0199520476f,0.27465719f,-0.260723799f,0.27353552f,-0.381888896f,-0.156436399f,-0.254490763f,-0.639436007f,-0.275315672f,-0.270501375f,0.132367909f,0.371519685f,-0.204465196f,-0.317010552f,-0.198705569f},
			{0.270895451f,0.0169612039f,-0.0723134726f,0.122722626f,0.0333520956f,-0.00395060703f,-0.00410503708f,0.335630357f,-0.267256021f,0.131542534f,-0.170052975f,-0.0914666429f,-0.380708635f,0.00277601671f,0.00693961792f,-0.137542933f,0.0249929372f,0.207062021f,-0.856607318f,-0.431767404f,-0.221754268f,0.468454868f,-0.0869243518f,0.377192229f,-0.294388294f,-0.289062917f,0.115625001f,-0.0420920849f,0.00570363505f,-0.0751768276f,0.165450662f,0.121379517f},
			{0.200818673f,0.272031963f,-0.314778864f,-0.580242217f,0.331442475f,0.221074536f,-0.263523728f,-0.415303648f,0.0308248755f,0.307138562f,0.373126686f,0.225581363f,-0.106125668f,-0.230605349f,0.100338906f,-0.0762256831f,-0.277796865f,0.527595401f,0.430488557f,0.216496781f,-0.191078767f,0.321324766f,0.0915261135f,0.225984365f,0.314785093f,0.164052129f,0.191070855f,0.0983846337f,0.0199132729f,-0.415909141f,0.079314962f,-0.143256411f},
			{-0.330453515f,0.253239512f,0.286298752f,0.434430033f,-0.112065695f,0.549102962f,-0.0494255088f,-0.098464191f,-0.282333106f,0.16679199f,0.263122231f,-0.429611236f,-0.0441706739f,-0.149026722f,0.309667438f,0.776324213f,0.266273499f,0.0348520987f,0.0472669043f,0.167167395f,-0.517629445f,-0.140690655f,-0.506484747f,-0.419775873f,0.102670468f,0.101024099f,-0.461325884f,-0.24629125f,0.298390538f,0.000665804604f,-0.00367867295f,0.0627644435f},
			{-0.218189761f,-0.0341180749f,0.22020568f,0.0641402155f,0.242985532f,0.451180488f,0.145113319f,-0.295585155f,-0.123939507f,0.171989858f,0.0715986118f,-0.138065517f,0.356037289f,-0.313984185f,0.138802409f,0.196823999f,-0.171089098f,0.0307141058f,0.122186437f,-0.135811016f,-0.275116563f,0.35951817f,-0.279924631f,-0.607602596f,-0.312505692f,0.00710871024f,0.00798280723f,0.0716057122f,0.431750655f,-0.676511824f,0.0490371697f,0.439793259f},
			{-0.291191727f,0.00379147241f,-0.180119589f,-0.204601154f,0.0018380743f,0.585144043f,0.758731842f,-0.122261688f,0.309182525f,0.00473837787f,0.613580883f,0.00744305179f,0.0415026173f,0.0379405953f,0.730725467f,0.347205609f,0.0140636386f,0.275130302f,0.10089653f,0.0695882291f,0.205824226f,0.0439677089f,0.303301424f,-0.116363414f,-0.0515588261f,0.113496937f,-0.500122726f,0.406659395f,0.0659532398f,-0.347339392f,-0.128956467f,-0.0340364464f},
			{-0.179062515f,0.166204289f,-0.348663568f,-0.0824183896f,-0.625437319f,0.0242977999f,0.277076036f,-0.287936002f,0.0967610255f,0.235384464f,-0.575181186f,-0.290689737f,0.395269543f,0.0738717243f,0.0497617349f,0.0566211268f,0.0809289664f,0.214287221f,-0.144779325f,0.0406402908f,-0.0111172665f,-0.173894957f,0.566675067f,-0.03811571f,-0.653769076f,-0.439969063f,-0.215089157f,-0.0471607521f,-0.261728704f,-0.358114809f,-0.194471925f,0.252104938f},
			{-0.176980108f,-0.189820796f,0.0895458907f,-0.392691076f,0.0950104967f,0.0952660441f,-0.0264722258f,0.440701187f,-0.0877950266f,0.573158205f,-0.073630549f,-0.317454487f,0.0566453077f,-0.333598882f,-0.0587910116f,-0.0745816082f,0.193799719f,-0.283426553f,0.208971053f,0.0668267757f,0.210670933f,0.177199841f,0.365960062f,-0.346476734f,-0.0579134338f,-0.251393616f,-0.00785319787f,-0.245305061f,0.0236629769f,0.597928643f,0.065612711f,0.108009592f},
			{-0.0599716827f,-0.00760305347f,-0.0493103527f,0.129936382f,0.385555476f,0.390016615f,0.0578949936f,0.183432952f,-0.696771801f,0.0651136786f,0.227278918f,0.282068282f,-0.00697638467f,0.234760106f,0.0867308006f,0.391267806f,0.120118268f,-0.0601104349f,0.0629193857f,-0.761347592f,0.0345435999f,-0.697975695f,-0.217392355f,0.135478839f,0.274293005f,-0.300137818f,-0.183863953f,0.29673636f,-0.145038962f,0.571227074f,0.0326129012f,0.254098147f}
		},
		{-0.0024338651f,-0.0439677425f,-0.0135767534f,0.0710693002f,-0.101440139f,-0.0524552315f,-0.0631950945f,0.099349767f,-0.116030879f,-0.0930401608f,-0.0421240367f,0.0509792566f,0.00712934136f,0.269389063f,-0.0146998912f,0.115555383f,0.0351464003f,0.0190917887f,0.0108479373f,0.0151661495f,0.0151930489f,0.130792037f,0.0147331739f,0.0803727061f,-0.149214f,-0.0288112294f,-0.0338223502f,-0.0317853764f,0.0418553278f,0.0433512814f,0.0294248294f,0.00346636679f},
		{
			{0.404218614f,0.0327567793f,-0.248157024f,-0.0250216518f,-0.0113307266f,-0.338760227f,-0.0615341663f,-0.187975153f,0.228660837f,0.00865296833f,-0.0731188878f,-0.0289721452f,0.0557805039f,0.156631142f,-0.249928057f,-0.260396898f},
			{0.161325917f,-0.410379678f,-0.845977783f,-0.337387353f,0.581046939f,-0.852349162f,-0.353958458f,0.708467424f,-0.0277190488f,1.16098368f,0.507394493f,0.746381044f,0.368319362f,-0.386097074f,0.725597858f,0.308426708f},
			{0.421410769f,0.306375593f,0.106156625f,-0.0729388371f,0.282415807f,-0.152546257f,-0.0488391705f,0.335554451f,0.112810351f,-0.0761026815f,0.0400964878f,0.435602456f,0.160808444f,0.203228846f,0.321103424f,-0.320621282f},
			{0.418347299f,0.197049648f,-0.457487375f,0.0597046018f,0.0421164222f,-0.677955747f,-1.02356005f,-0.262437791f,0.207392648f,0.122412719f,-0.00297792186f,0.400770307f,0.209343404f,-0.286007196f,0.198423073f,0.299312294f},
			{-0.622626364f,-0.183324635f,-0.304416686f,0.105005041f,-0.137725577f,0.360433906f,0.48278001f,-0.105303608f,-0.0668882504f,0.00358475791f,-0.378974825f,-0.0720288828f,0.133969843f,-0.0938518792f,0.0666853935f,0.0843808576f},
			{0.173490942f,0.399758279f,0.371281683f,0.160311982f,-0.306571245f,-0.0584562831f,0.0259334985f,-0.0356863178f,-0.478431255f,-0.128788546f,-0.567483544f,-0.268506855f,-0.0963239744f,0.614684045f,-0.703619719f,0.584260285f},
			{0.199946791f,0.122885026f,0.309413403f,0.210770145f,-0.108833984f,0.482708782f,-0.0145931961f,0.146424383f,-0.0989267007f,-0.0872233585f,-0.352006972f,-0.0265681837f,0.281402767f,0.234680548f,-0.238831729f,-0.236695394f},
			{-0.458377391f,-0.670075357f,-0.312714934f,0.0142588066f,0.34351024f,0.680758178f,-0.151566267f,0.406531811f,0.219822004f,0.120824367f,0.181882709f,0.145441979f,0.0525469258f,-0.0830538496f,-0.297681212f,-0.671009898f},
			{0.219935998f,-0.257493317f,-0.0932761431f,-0.429713607f,0.497303933f,-0.321262836f,-0.60276103f,0.653681695f,0.223006397f,0.316268802f,0.76620698f,0.230601951f,0.636652172f,-0.234046236f,0.581233084f,0.153658584f},
			{-0.542464852f,-0.00785684958f,-0.16153498f,-0.127369314f,0.249894544f,0.270146906f,0.488861114f,-0.0999852568f,-0.48025772f,-0.106889732f,-0.0488996357f,-0.0303726997f,0.211204931f,-0.103006095f,0.064627558f,-0.417179525f},
			{0.0917475596f,-0.0948258191f,0.0344057269f,-0.0699482933f,-0.0662088022f,-0.100879952f,0.514926195f,-0.0900002792f,-0.160612434f,-0.502384305f,-0.374513119f,-0.0122841476f,-0.155735299f,0.311285049f,-0.118229955f,0.272413909f},
			{-0.269615144f,-0.268173903f,-0.188891321f,-0.0925751925f,0.524409056f,-0.667641997f,-0.497611612f,0.0162624177f,0.109297201f,0.514572382f,0.201958731f,0.21264343f,0.38225922f,0.0858955756f,-0.0128676528f,0.227726713f},
			{0.115334235f,-0.252644509f,0.235583127f,-0.18661581f,0.211983889f,0.16736728f,-0.76146841f,-0.170825362f,-0.828812361f,0.0256513376f,0.156965658f,-0.251774818f,-0.0724834427f,-0.272125036f,0.822870731f,0.373005182f},
			{0.348713785f,-0.140592292f,0.112144165f,-0.230978072f,-0.379790097f,0.0947538018f,-0.0897617638f,-1.12414062f,-0.246206686f,-0.350302011f,-0.413784951f,-0.112221792f,-0.463871181f,0.332802117f,-0.543967903f,0.117462754f},
			{-0.265770435f,-0.509624064f,0.0754217729f,-0.206473306f,0.48301512f,-0.29914692f,0.104010068f,0.48325175f,0.168762416f,0.634904861f,0.871419191f,0.902248919f,-0.0688912868f,-0.058102496f,0.633491755f,-0.426475376f},
			{-0.448671073f,-0.264306337f,0.368972212f,-0.0295020584f,-0.180610806f,-0.131641641f,-0.0576439016f,-0.327880055f,0.696365952f,0.0868442506f,0.167076275f,-0.124342181f,-0.0459434576f,-0.0825887099f,-0.941830754f,-0.407100022f},
			{-0.411010981f,-0.550948918f,-0.255801469f,0.437942475f,-0.138365567f,0.422830969f,0.206743643f,0.137886018f,-0.320934564f,0.0797909126f,0.110018127f,-0.27893877f,0.0580352359f,0.262963325f,-0.241400689f,-0.459697902f},
			{-0.182182714f,0.0749575496f,0.125890061f,0.210888997f,-0.323412031f,0.442243338f,0.456844956f,0.149858326f,0.530117214f,-0.514332771f,0.174169973f,-0.296688199f,0.0240688715f,0.432599634f,-0.26776287f,-0.387986988f},
			{0.0899097249f,-0.360107005f,0.505419016f,0.489273727f,-0.367350221f,0.159253001f,-0.0592387207f,-0.272802532f,0.0595502742f,-0.2965509f,0.219626069f,-0.314477414f,0.14141649f,0.194248289f,0.0711143166f,-0.218701988f},
			{0.260650337f,-0.0419703014f,-0.00455798162f,0.567711651f,-0.408106387f,0.52334398f,0.764650345f,0.0148396101f,-0.217656821f,0.218038902f,-0.499137878f,-0.291464061f,-0.486552477f,0.795721471f,-0.111732006f,0.214552522f},
			{0.100080609f,-0.534793675f,-0.920206308f,0.0808409899f,0.161749423f,0.0106113944f,-0.394452691f,0.144377604f,0.714894772f,0.507066667f,0.274496555f,0.0950697809f,0.148910686f,-0.934441149f,0.118162699f,0.366603255f},
			{-0.553793728f,-0.218045563f,0.073266536f,-0.465788752f,0.237911567f,-0.753579974f,-0.131710455f,0.422755122f,0.241189361f,-0.143973574f,0.0205109883f,0.767481267f,-0.449437141f,-0.281374127f,0.0530108176f,-0.0250791721f},
			{-0.178345323f,0.046639625f,0.351382494f,0.807810605f,-0.331671804f,0.395769417f,-0.0600046888f,0.0959256142f,-0.416009396f,-0.23945637f,-0.182992727f,-0.634428442f,-0.209496155f,0.463751614f,-0.082353048f,-0.370749742f},
			{-0.0739596933f,0.122402556f,-0.781430423f,-0.448463559f,0.333951592f,-0.10135074f,-0.114585273f,0.668158114f,0.326459646f,0.365910292f,0.838805437f,0.289416432f,0.0415889025f,0.126898095f,0.21244739f,-0.0991096646f},
			{-0.205864802f,0.313527763f,-0.323138297f,-0.230812564f,0.335786819f,-0.0571657754f,-0.163222596f,0.175618812f,-0.69073987f,-0.0417160913f,0.532630026f,-0.22707063f,-0.0710209236f,-0.390600234f,-0.130947277f,-0.12816532f},
			{-0.0887151212f,0.243614301f,-0.425652057f,0.230869979f,-0.116385251f,0.110134996f,-0.265445441f,0.316461563f,0.323773205f,0.227365956f,-0.390217572f,0.199386567f,0.0816430673f,-0.384736866f,-0.0213798564f,0.0920853168f},
			{0.210634053f,0.0443153419f,0.0608559549f,0.421806276f,0.272578061f,-0.690584183f,-0.0304716341f,-0.0815165266f,-0.451309204f,0.0162362382f,0.285792559f,-0.286701947f,0.0790167749f,-0.183348298f,-0.173064843f,0.41737166f},
			{-0.253243744f,-0.0115959691f,-0.277713895f,0.608173609f,0.0598961823f,0.124481015f,0.198580369f,-0.635004699f,0.136686891f,-0.0136092035f,-0.327830255f,0.0140841613f,-0.264625698f,0.463757902f,-0.0486773476f,-0.034901455f},
			{0.611940861f,0.31903857f,0.24017933f,0.96127665f,-0.758328259f,0.588527501f,0.713148773f,-0.404155552f,0.50280118f,0.0973748267f,0.0431674868f,-0.0825536102f,-0.288863569f,0.228495747f,-0.336888552f,0.670544922f},
			{0.120809048f,-0.288957626f,0.0748921558f,0.201174349f,0.178773656f,0.216952056f,-0.0791559741f,-0.215394497f,0.104406625f,-0.124218598f,-0.00515866047f,0.0910742208f,-0.0939753875f,-1.06428099f,-0.396880388f,0.0955191106f},
			{0.122988053f,0.199162975f,-0.553162336f,0.300085723f,-0.0384662412f,0.0207873043f,0.611360431f,0.43038258f,-0.222859457f,-0.224284783f,-0.0364667736f,0.00458347378f,-0.00267426111f,-0.0101082725f,0.428566843f,-0.00753901154f},
			{1.02882063f,-0.123351343f,0.297584325f,-0.303994387f,0.653375387f,-0.51105547f,-0.614904761f,0.398946375f,0.209383324f,0.346125782f,0.0555221029f,-0.0350713059f,-0.0304552317f,-0.654953361f,-0.0928741693f,0.381861776f}
		},
		{0.0629858375f,-0.0322439484f,0.230835378f,-0.0198831577f,-0.0364791937f,-0.0290904623f,0.00657655858f,0.0105168596f,0.0549412295f,0.116166107f,0.0308209807f,0.0608769991f,0.0460445099f,0.0219922718f,-0.0881255344f,-0.119863756f},
		{-0.578333914f,-0.980429053f,-1.12444341f,-0.235618517f,0.922384024f,-0.629863858f,-0.544733763f,0.793057501f,1.04826987f,0.908093691f,0.364767194f,0.778719306f,0.130358383f,-0.867969871f,0.869406819f,-1.14743769f},
		0.0294848047f
	}
};
