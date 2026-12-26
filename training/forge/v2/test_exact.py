"""Run lossless search upgrade ablations (s_exact and s_exact_vct6)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_v2 import run_eval
from test_search import bench_depth

ROOT = Path(__file__).resolve().parents[3]


def make_exact(base_src, v1=10, v2=5, v3=10, w_root=24, w_hi=14, w_lo=10):
    src = base_src
    old_tt = '''struct Entry
{
	uint64_t key;
	int16_t val,mv,dep,flag;
}cache[1<<20];'''
    new_tt = '''struct Entry
{
	uint64_t key;
	int16_t val,mv,dep,flag;
}cache[1<<19][2];
int killer[LIMIT+4][2];'''
    assert old_tt in src
    src = src.replace(old_tt, new_tt)

    pvs_s = src.index('int pvs(int s,int dep,int ply,int alpha,int beta,int &best)')
    pvs_e = src.index('int book_move()')
    new_pvs = f'''int pvs(int s,int dep,int ply,int alpha,int beta,int &best)
{{
	if(timeout() || stones==M) return 0;
	uint64_t k=key_for(s);
	Entry *buck=cache[k&((1<<19)-1)];
	int hint=-1,orig=alpha;
	for(int i=0; i<2; i++)
		if(buck[i].key==k && buck[i].flag)
		{{
			hint=buck[i].mv;
			if(ply && buck[i].dep>=dep)
			{{
				int v=buck[i].val;
				if(v>WIN-512) v-=ply;
				if(v<-WIN+512) v+=ply;
				if(buck[i].flag==1 || (buck[i].flag==2 && v>=beta) || (buck[i].flag==3 && v<=alpha)) return v;
			}}
			break;
		}}

	Danger d(s);
	if(int res=d.outcome())
	{{
		best=d.win>=0? d.win:d.blks? d.blk:d.fork;
		return res>0? WIN-ply-res:-WIN+ply-res;
	}}
	bool forced=d.blks || d.efork>=0;
	if(ply>=LIMIT || (dep<=0 && !forced)) return (int)(4000*evaluate(s));

	Cells mask=defenses(s,d);
	List moves;
	int k0=killer[ply][0],k1=killer[ply][1];
	for(int p=0; p<M; p++)
		if(!board[p] && mask[p] && (ply || !ban[p]))
		{{
			float ord=policy(s,p)+min(hist[s][p],512)/256.0f;
			if(p==hint) ord+=30.0f;
			else if(p==k0) ord+=2.0f;
			else if(p==k1) ord+=1.2f;
			if(!ply) ord+=bonus[p];
			moves.add(p,ord);
		}}
	if(!moves.n) return -WIN+ply+4;
	moves.order(!ply? {w_root}:forced? M:dep>=5? {w_hi}:{w_lo});

	int res=-WIN;
	best=moves.a[0].p;
	for(int i=0; i<moves.n; i++)
	{{
		int p=moves.a[i].p,ch=-1;
		int nxt=dep-(!d.blks);
		bool quiet=!forced && !at(s,p).tier && !at(3-s,p).tier;
		int red=quiet && i>=4 && dep>=3? 1+(int)(i>=9 && dep>=5):0;
		Play mv(p,s);
		int v;
		if(i==0) v=-pvs(3-s,nxt,ply+1,-beta,-alpha,ch);
		else
		{{
			v=-pvs(3-s,nxt-red,ply+1,-alpha-1,-alpha,ch);
			if(!stopped && v>alpha && (red || v<beta))
				v=-pvs(3-s,nxt,ply+1,-beta,-alpha,ch);
		}}
		if(stopped) return 0;
		if(v>res) res=v, best=p;
		alpha=max(alpha,v);
		if(alpha>=beta)
		{{
			if(!forced)
			{{
				hist[s][p]=min(1024,hist[s][p]+dep*dep);
				if(quiet && p!=killer[ply][0])
				{{
					killer[ply][1]=killer[ply][0];
					killer[ply][0]=p;
				}}
			}}
			break;
		}}
	}}

	int store=res;
	if(store>WIN-512) store+=ply;
	if(store<-WIN+512) store-=ply;
	Entry ne={{k,(int16_t)store,(int16_t)best,(int16_t)dep,
		(int16_t)(res<=orig? 3:res>=beta? 2:1)}};
	if(!buck[0].flag || buck[0].key==k || dep>=buck[0].dep) buck[0]=ne;
	else buck[1]=ne;
	return res;
}}

'''
    src = src[:pvs_s] + new_pvs + src[pvs_e:]

    ch_s = src.index('int choose(int s,int ms)')
    ch_e = src.index('void start_game()')
    new_ch = f'''int choose(int s,int ms)
{{
	Time start=Clock::now(),end=start+chrono::milliseconds(ms);
	auto part=[&](int pct){{return chrono::microseconds(10LL*ms*pct);}};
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
	memset(killer,-1,sizeof(killer));

	until(start+part({v1}));
	for(int dep:{{5,9,13,17}})
	{{
		int atk=vct(s,dep);
		if(atk>=0) return atk;
		if(stopped) break;
	}}
	until(min(end,Clock::now()+part({v2})));
	int th=-1;
	for(int dep:{{5,9,13,17}})
	{{
		th=vct(3-s,dep);
		if(th>=0 || stopped) break;
	}}
	if(th>=0)
	{{
		bonus[th]+=2;
		Time stop=min(end,Clock::now()+part({v3}));
		for(int i=0; i<min(root.n,24) && Clock::now()<stop; i++)
		{{
			int p=root.a[i].p;
			Play mv(p,s);
			until(min(stop,Clock::now()+part(2)));
			for(int dep:{{5,9,13,17}})
			{{
				if(vct(3-s,dep)>=0){{ban.set(p); break;}}
				if(stopped) break;
			}}
		}}
	}}

	float mx=-1e9f;
	for(int i=0; i<root.n; i++)
	{{
		int p=root.a[i].p;
		float val=root.a[i].sc+bonus[p];
		if(!ban[p] && val>mx) ans=p, mx=val;
	}}
	if(mx==-1e9f) ban.reset();

	until(end);
	int prev=0;
	for(int dep=1; dep<=30 && !stopped; dep++)
	{{
		int q=-1,v=0;
		if(dep>=4 && abs(prev)<WIN-512)
		{{
			int delta=220,lo=max(-WIN,prev-delta),hi=min(WIN,prev+delta);
			while(!stopped)
			{{
				q=-1;
				v=pvs(s,dep,0,lo,hi,q);
				if(stopped) break;
				if(v<=lo) lo=max(-WIN,lo-delta), delta=min(WIN,delta*3);
				else if(v>=hi) hi=min(WIN,hi+delta), delta=min(WIN,delta*3);
				else break;
			}}
		}}
		else v=pvs(s,dep,0,-WIN,WIN,q);
		if(stopped || q<0) break;
		ans=q; prev=v; searched=dep;
		if(v>WIN-512 || Clock::now()>=end) break;
	}}
	return ans;
}}

'''
    return src[:ch_s] + new_ch + src[ch_e:]


if __name__ == '__main__':
    base = (ROOT / 'submission/forgeV2.cpp').read_text()
    for name, cfg in [('s_exact', (10, 5, 10, 24, 14, 10)), ('s_exact_vct6', (6, 4, 8, 24, 14, 10))]:
        d = ROOT / 'training/runs/forge-v2' / name
        d.mkdir(parents=True, exist_ok=True)
        p = d / 'player.cpp'
        p.write_text(make_exact(base, *cfg))
        bench_depth(name, p)
        print(f'=== Evaluating {name} ===', flush=True)
        run_eval(name, p, ('ordinary', 'balanced'))
