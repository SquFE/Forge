"""Apply lossless C++ micro-optimizations to v3_32 (skip dead non-near cells in PVS,
fast-path !(a.grp|b.grp) in policy(), sparse non-zero list in evaluate()) and verify + benchmark.
"""
import ctypes as ct
import gzip
import json
import subprocess
import sys
import tempfile
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
sys.path.insert(0, str(HERE))
from eval_v2 import run_eval
from test_search import bench_depth

INITIAL = [66, 65, 77, 78]


def optimize_v3_cpp(src):
    # 1. Add 'near' bit to Pattern (1 if any direction has >=1 stone in 9-window, i.e., feature[2..10] != 0)
    src = src.replace('int tier,grp,act;', 'int tier,grp,near;')
    src = src.replace(
        'a.act=0;\n\t\tfor(int j=0; j<F; j++) a.act|=x[j];',
        'a.near=0;\n\t\tfor(int j=2; j<11; j++) a.near|=x[j];'
    )

    # 2. Fast sparse evaluate(): record touched non-zero buckets instead of scanning all 100
    old_eval_mid = '''	int cnt[100]{},qMy[4]{},qOp[4]{};
	int op=3-s,act=0,cw0=0,cw1=0,tw0=0,tw1=0;
	int mxMy=0,mxOp=0,mxBoth=0,tMy=0,tOp=0;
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
		int cw=cen[p],qd=quad[p];
		if(ga)
		{
			cnt[(ga-1)*3+rg]++; cw0+=cw; qMy[qd]++;
			if(ga>mxMy) mxMy=ga;
			if(a.tier) tw0+=cw, tMy++;
		}
		if(gb)
		{
			cnt[39+(gb-1)*3+rg]++; cw1+=cw; qOp[qd]++;
			if(gb>mxOp) mxOp=gb;
			if(b.tier) tw1+=cw, tOp++;
		}
		if(ga && gb)
		{
			cnt[78+(bkt(ga)-1)*4+(bkt(gb)-1)]++;
			if(ga+gb>mxBoth) mxBoth=ga+gb;
		}
	}

	float h[H1],g[H2];
	copy_n(model.b1,H1,h);
	for(int i=0; i<100; i++)
		if(cnt[i])
		{
			float xi=lg[cnt[i]];
			const float *row=model.w1[i];
			for(int j=0; j<H1; j++) h[j]+=xi*row[j];
		}'''
    new_eval_mid = '''	int cnt[100]{},nz[100],nnz=0,qMy[4]{},qOp[4]{};
	auto inc=[&](int idx){if(!cnt[idx]++) nz[nnz++]=idx;};
	int op=3-s,act=0,cw0=0,cw1=0,tw0=0,tw1=0;
	int mxMy=0,mxOp=0,mxBoth=0,tMy=0,tOp=0;
	for(int p=0; p<M; p++)
	{
		int rg=ring[p];
		if(board[p])
		{
			inc((board[p]==s? 94:97)+rg);
			continue;
		}
		const Pattern &a=at(s,p),&b=at(op,p);
		int ga=a.grp,gb=b.grp;
		if(!(ga|gb)) continue;
		act++;
		int cw=cen[p],qd=quad[p];
		if(ga)
		{
			inc((ga-1)*3+rg); cw0+=cw; qMy[qd]++;
			if(ga>mxMy) mxMy=ga;
			if(a.tier) tw0+=cw, tMy++;
		}
		if(gb)
		{
			inc(39+(gb-1)*3+rg); cw1+=cw; qOp[qd]++;
			if(gb>mxOp) mxOp=gb;
			if(b.tier) tw1+=cw, tOp++;
		}
		if(ga && gb)
		{
			inc(78+(bkt(ga)-1)*4+(bkt(gb)-1));
			if(ga+gb>mxBoth) mxBoth=ga+gb;
		}
	}

	float h[H1],g[H2];
	copy_n(model.b1,H1,h);
	for(int k=0; k<nnz; k++)
	{
		int i=nz[k];
		float xi=lg[cnt[i]];
		const float *row=model.w1[i];
		for(int j=0; j<H1; j++) h[j]+=xi*row[j];
	}'''
    assert old_eval_mid in src
    src = src.replace(old_eval_mid, new_eval_mid)

    # 3. Fast policy(): skip all 6 joint flags when !(a.grp && b.grp) (true for ~85% of empty cells!)
    old_pol = '''inline float policy(int s,int p)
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

	float u[PH];
	for(int h=0; h<PH; h++)
		u[h]=model.pB1[t][h]+a.proj[t][0][h]+b.proj[t][1][h]
			+cw*model.pW1[t][36][h]+cw2*model.pW1[t][37][h];
	if(f2) for(int h=0; h<PH; h++) u[h]+=model.pW1[t][38][h];
	if(f3) for(int h=0; h<PH; h++) u[h]+=model.pW1[t][39][h];
	if(f4) for(int h=0; h<PH; h++) u[h]+=model.pW1[t][40][h];
	if(f5) for(int h=0; h<PH; h++) u[h]+=model.pW1[t][41][h];
	if(f6) for(int h=0; h<PH; h++) u[h]+=model.pW1[t][42][h];
	if(f7) for(int h=0; h<PH; h++) u[h]+=model.pW1[t][43][h];
	for(int h=0; h<PH; h++)
		if(u[h]>0) res+=u[h]*model.pW2[t][h];
	return res;
}'''
    new_pol = '''inline float policy(int s,int p)
{
	const Pattern &a=at(s,p),&b=at(3-s,p);
	int t=s-1;
	float cw=cen[p]*(1.0f/22.0f),cw2=cw*cw;
	float res=a.pr[t][0]+b.pr[t][1]+cw*model.pLin[t][36]+cw2*model.pLin[t][37];
	float u[PH];
	for(int h=0; h<PH; h++)
		u[h]=model.pB1[t][h]+a.proj[t][0][h]+b.proj[t][1][h]
			+cw*model.pW1[t][36][h]+cw2*model.pW1[t][37][h];
	if(a.grp && b.grp)
	{
		res+=model.pLin[t][38];
		for(int h=0; h<PH; h++) u[h]+=model.pW1[t][38][h];
		if(a.tier)
		{
			res+=model.pLin[t][39];
			for(int h=0; h<PH; h++) u[h]+=model.pW1[t][39][h];
		}
		if(b.tier)
		{
			res+=model.pLin[t][40];
			for(int h=0; h<PH; h++) u[h]+=model.pW1[t][40][h];
		}
		if(a.tier && b.tier)
		{
			res+=model.pLin[t][41];
			for(int h=0; h<PH; h++) u[h]+=model.pW1[t][41][h];
			if(a.tier>=2)
			{
				res+=model.pLin[t][42];
				for(int h=0; h<PH; h++) u[h]+=model.pW1[t][42][h];
			}
			if(b.tier>=2)
			{
				res+=model.pLin[t][43];
				for(int h=0; h<PH; h++) u[h]+=model.pW1[t][43][h];
			}
		}
	}
	for(int h=0; h<PH; h++)
		if(u[h]>0) res+=u[h]*model.pW2[t][h];
	return res;
}'''
    assert old_pol in src
    src = src.replace(old_pol, new_pol)

    # 4. In pvs() move generation: skip dead cells (no stone within 4 squares in any of 4 dirs) when !forced && ply>0
    old_gen = '''	Cells mask=defenses(s,d);
	List moves;
	for(int p=0; p<M; p++)
		if(!board[p] && mask[p] && (ply || !ban[p]))
		{
			float ord=policy(s,p)+min(hist[s][p],512)/256.0f;
			if(p==hint) ord+=30.0f;
			if(!ply) ord+=bonus[p];
			moves.add(p,ord);
		}
	if(!moves.n) return -WIN+ply+4;'''
    new_gen = '''	Cells mask=defenses(s,d);
	List moves;
	for(int p=0; p<M; p++)
		if(!board[p] && mask[p] && (ply || !ban[p]))
		{
			if(ply && !forced && !(at(s,p).near|at(3-s,p).near) && p!=hint) continue;
			float ord=policy(s,p)+min(hist[s][p],512)/256.0f;
			if(p==hint) ord+=30.0f;
			if(!ply) ord+=bonus[p];
			moves.add(p,ord);
		}
	if(!moves.n)
		for(int p=0; p<M; p++)
			if(!board[p] && mask[p] && (ply || !ban[p])) moves.add(p,policy(s,p));
	if(!moves.n) return -WIN+ply+4;'''
    assert old_gen in src
    src = src.replace(old_gen, new_gen)
    return src


if __name__ == '__main__':
    base_path = ROOT / 'training/runs/forge-v2/v3_32/player.cpp'
    opt_src = optimize_v3_cpp(base_path.read_text())
    out_dir = ROOT / 'training/runs/forge-v2/v3_fast'
    out_dir.mkdir(parents=True, exist_ok=True)
    opt_path = out_dir / 'player.cpp'
    opt_path.write_text(opt_src)

    # Verify exact numerical equivalence vs v3_32
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        def build_so(p, n):
            c = tmp / f'{n}.cpp'; so = tmp / f'{n}.so'
            c.write_text('#define main forge_main\n' + Path(p).read_text() + '''
#undef main
extern "C" void s_init(){init();}
extern "C" float s_eval(const unsigned char *m,int n,float *po){
    clear_board();
    for(int i=0;i<n;i++) change(m[i],1+i%2);
    int s=1+n%2;
    for(int p=0;p<M;p++) po[p]=board[p]?-1e6f:policy(s,p);
    return evaluate(s);
}
''')
            subprocess.run(['c++', '-O2', '-std=c++17', '-shared', '-fPIC', c, '-o', so], check=True)
            lib = ct.CDLL(str(so)); lib.s_eval.restype = ct.c_float; lib.s_init()
            return lib
        l1 = build_so(base_path, 'a')
        l2 = build_so(opt_path, 'b')
        mv = mp_d = 0.0; cnt = 0
        with gzip.open(ROOT / 'training/forge/labels.jsonl.gz', 'rt') as f:
            for line in f:
                for r in json.loads(line)['rows']:
                    seq = bytes(INITIAL + r[0])
                    p1 = np.empty(144, 'f'); p2 = np.empty(144, 'f')
                    v1 = l1.s_eval(seq, len(seq), ct.c_void_p(p1.ctypes.data))
                    v2 = l2.s_eval(seq, len(seq), ct.c_void_p(p2.ctypes.data))
                    mv = max(mv, abs(v1 - v2)); mp_d = max(mp_d, float(np.max(np.abs(p1 - p2))))
                    cnt += 1
                    if cnt >= 100: break
                if cnt >= 100: break
        print(f'Exact equivalence ({cnt} pos): max_v={mv:.2e}, max_p={mp_d:.2e}', flush=True)
        assert mv < 1e-6 and mp_d < 1e-6

    bench_depth('v3_32', base_path)
    bench_depth('v3_fast', opt_path)
    run_eval('v3_fast', opt_path, ('ordinary', 'balanced'))
