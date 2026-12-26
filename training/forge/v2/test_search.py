"""Search engine upgrade ablation on top of frozen r1_fast weights (zero model changes).

Tests:
1. s_budget: Reallocate budget (drop PUCT, tighten VCT 10%/5%/10% -> ~75% to PVS) + 2-way TT.
2. s_turbo:  s_budget + Aspiration Windows + Killer Moves + Tactical Ordering + Safe Futility Pruning.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
sys.path.insert(0, str(HERE))
from eval_v2 import run_eval


def make_turbo_cpp(base_src, enable_turbo=True):
    src = base_src

    # 1. Replace 1-way Entry cache with 2-way bucket (slot 0: depth-preferred, slot 1: always-replace)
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

    # 2. Replace pvs() with 2-way TT + Killer Moves + Tactical ordering + Safe Futility Pruning
    old_pvs_start = src.index('int pvs(int s,int dep,int ply,int alpha,int beta,int &best)')
    old_pvs_end = src.index('int book_move()')

    if not enable_turbo:
        new_pvs = '''int pvs(int s,int dep,int ply,int alpha,int beta,int &best)
{
	if(timeout() || stones==M) return 0;
	uint64_t k=key_for(s);
	Entry *buck=cache[k&((1<<19)-1)];
	int hint=-1,orig=alpha;
	for(int i=0; i<2; i++)
		if(buck[i].key==k && buck[i].flag)
		{
			hint=buck[i].mv;
			if(ply && buck[i].dep>=dep)
			{
				int v=buck[i].val;
				if(v>WIN-512) v-=ply;
				if(v<-WIN+512) v+=ply;
				if(buck[i].flag==1 || (buck[i].flag==2 && v>=beta) || (buck[i].flag==3 && v<=alpha)) return v;
			}
			break;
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
	Entry ne={k,(int16_t)store,(int16_t)best,(int16_t)dep,
		(int16_t)(res<=orig? 3:res>=beta? 2:1)};
	if(!buck[0].flag || buck[0].key==k || dep>=buck[0].dep) buck[0]=ne;
	else buck[1]=ne;
	return res;
}

'''
    else:
        new_pvs = '''int pvs(int s,int dep,int ply,int alpha,int beta,int &best)
{
	if(timeout() || stones==M) return 0;
	bool pv=(beta-alpha>1);
	uint64_t k=key_for(s);
	Entry *buck=cache[k&((1<<19)-1)];
	int hint=-1,orig=alpha;
	for(int i=0; i<2; i++)
		if(buck[i].key==k && buck[i].flag)
		{
			hint=buck[i].mv;
			if(ply && buck[i].dep>=dep)
			{
				int v=buck[i].val;
				if(v>WIN-512) v-=ply;
				if(v<-WIN+512) v+=ply;
				if(buck[i].flag==1 || (buck[i].flag==2 && v>=beta) || (buck[i].flag==3 && v<=alpha)) return v;
			}
			break;
		}

	Danger d(s);
	if(int res=d.outcome())
	{
		best=d.win>=0? d.win:d.blks? d.blk:d.fork;
		return res>0? WIN-ply-res:-WIN+ply-res;
	}
	bool forced=d.blks || d.efork>=0;
	if(ply>=LIMIT || (dep<=0 && !forced)) return (int)(4000*evaluate(s));

	// Reverse futility / static null move pruning at very shallow non-PV quiet nodes
	int statEv=-WIN;
	if(!pv && !forced && ply>0 && dep<=2 && abs(beta)<WIN-512)
	{
		statEv=(int)(4000*evaluate(s));
		int rfpMargin=dep==1? 950:1700;
		if(statEv-rfpMargin>=beta) return statEv;
	}

	Cells mask=defenses(s,d);
	List moves;
	int k0=killer[ply][0],k1=killer[ply][1];
	for(int p=0; p<M; p++)
		if(!board[p] && mask[p] && (ply || !ban[p]))
		{
			float ord=policy(s,p)+min(hist[s][p],512)/256.0f;
			if(p==hint) ord+=30.0f;
			else if(p==k0) ord+=2.2f;
			else if(p==k1) ord+=1.5f;
			if(!ply) ord+=bonus[p];
			moves.add(p,ord);
		}
	if(!moves.n) return -WIN+ply+4;
	moves.order(!ply? 26:forced? M:dep>=5? 14:10);

	int res=-WIN;
	best=moves.a[0].p;
	bool canFutility=!pv && !forced && ply>0 && dep<=2 && abs(alpha)<WIN-512;
	if(canFutility && statEv==-WIN) statEv=(int)(4000*evaluate(s));
	int futMargin=dep==1? 1050:1850;

	for(int i=0; i<moves.n; i++)
	{
		int p=moves.a[i].p,ch=-1;
		int tMy=at(s,p).tier,tOp=at(3-s,p).tier;
		bool quiet=!forced && !tMy && !tOp;
		if(canFutility && i>=2 && quiet && statEv+futMargin<=alpha) continue;

		int nxt=dep-(!d.blks);
		int red=quiet && i>=3 && dep>=3? 1+(int)(i>=7 && dep>=5)+(int)(!pv && i>=10 && dep>=6):0;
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
			if(!forced)
			{
				hist[s][p]=min(1024,hist[s][p]+dep*dep);
				if(quiet && p!=killer[ply][0])
				{
					killer[ply][1]=killer[ply][0];
					killer[ply][0]=p;
				}
			}
			break;
		}
	}

	int store=res;
	if(store>WIN-512) store+=ply;
	if(store<-WIN+512) store-=ply;
	Entry ne={k,(int16_t)store,(int16_t)best,(int16_t)dep,
		(int16_t)(res<=orig? 3:res>=beta? 2:1)};
	if(!buck[0].flag || buck[0].key==k || dep>=buck[0].dep) buck[0]=ne;
	else buck[1]=ne;
	return res;
}

'''
    src = src[:old_pvs_start] + new_pvs + src[old_pvs_end:]

    # 3. Replace choose() budget allocation + Aspiration Window
    old_choose_start = src.index('int choose(int s,int ms)')
    old_choose_end = src.index('void start_game()')

    if not enable_turbo:
        new_choose = '''int choose(int s,int ms)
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

	until(start+part(10));
	for(int dep:{5,9,13,17})
	{
		int atk=vct(s,dep);
		if(atk>=0) return atk;
		if(stopped) break;
	}
	until(min(end,Clock::now()+part(5)));
	int th=-1;
	for(int dep:{5,9,13,17})
	{
		th=vct(3-s,dep);
		if(th>=0 || stopped) break;
	}
	if(th>=0)
	{
		bonus[th]+=2;
		Time stop=min(end,Clock::now()+part(10));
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

'''
    else:
        new_choose = '''int choose(int s,int ms)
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
	memset(killer,-1,sizeof(killer));

	until(start+part(10));
	for(int dep:{5,9,13,17})
	{
		int atk=vct(s,dep);
		if(atk>=0) return atk;
		if(stopped) break;
	}
	until(min(end,Clock::now()+part(5)));
	int th=-1;
	for(int dep:{5,9,13,17})
	{
		th=vct(3-s,dep);
		if(th>=0 || stopped) break;
	}
	if(th>=0)
	{
		bonus[th]+=2;
		Time stop=min(end,Clock::now()+part(10));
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

	float mx=-1e9f;
	for(int i=0; i<root.n; i++)
	{
		int p=root.a[i].p;
		float val=root.a[i].sc+bonus[p];
		if(!ban[p] && val>mx) ans=p, mx=val;
	}
	if(mx==-1e9f) ban.reset();

	until(end);
	int prev=0;
	for(int dep=1; dep<=30 && !stopped; dep++)
	{
		int q=-1,v=0;
		if(dep>=4 && abs(prev)<WIN-512)
		{
			int delta=220,lo=max(-WIN,prev-delta),hi=min(WIN,prev+delta);
			while(!stopped)
			{
				q=-1;
				v=pvs(s,dep,0,lo,hi,q);
				if(stopped) break;
				if(v<=lo) lo=max(-WIN,lo-delta), delta=min(WIN,delta*3);
				else if(v>=hi) hi=min(WIN,hi+delta), delta=min(WIN,delta*3);
				else break;
			}
		}
		else v=pvs(s,dep,0,-WIN,WIN,q);
		if(stopped || q<0) break;
		ans=q; prev=v; searched=dep;
		if(v>WIN-512 || Clock::now()>=end) break;
	}
	return ans;
}

'''
    src = src[:old_choose_start] + new_choose + src[old_choose_end:]
    return src


def bench_depth(name, cpp_path):
    bench = r'''
#define main forge_main
#include "SRC_PATH"
#undef main
int main(){
	init();
	int ops[4][6]={
		{52,53,88,99,63,41},
		{54,55,79,89,64,76},
		{41,42,53,64,76,88},
		{51,63,75,87,64,53}
	};
	int tot=0;
	for(int i=0; i<4; i++)
	{
		start_game();
		for(int j=0; j<6; j++) change(ops[i][j],1+j%2);
		int mv=choose(1,40);
		printf("  %s pos%d: mv=%d depth=%d\n","NAME",i,mv,searched);
		tot+=searched;
	}
	printf("  %s avg_depth=%.2f\n","NAME",tot/4.0);
}
'''
    with tempfile.TemporaryDirectory() as tmp:
        c = Path(tmp) / 'b.cpp'
        b = Path(tmp) / 'b'
        c.write_text(bench.replace('SRC_PATH', str(Path(cpp_path).resolve())).replace('NAME', name))
        subprocess.run(['c++', '-O2', '-std=c++17', c, '-o', b], check=True)
        subprocess.run([b], check=True)


if __name__ == '__main__':
    base = (ROOT / 'submission/forgeV2.cpp').read_text()
    out_root = ROOT / 'training/runs/forge-v2'
    for name, turbo in [('s_budget', False), ('s_turbo', True)]:
        d = out_root / name
        d.mkdir(parents=True, exist_ok=True)
        cpp_path = d / 'player.cpp'
        cpp_path.write_text(make_turbo_cpp(base, enable_turbo=turbo))
        bench_depth(name, cpp_path)
        print(f'=== Evaluating {name} ===', flush=True)
        run_eval(name, cpp_path, ('ordinary', 'balanced'))
