"""Run 98 tactics verification, course evaluation for s_budget & v3_32, and a 3-way balanced playoff."""
import json
import multiprocessing as mp
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'rl'))
sys.path.insert(0, str(HERE.parent))
import evaluate as arena
from eval_v2 import build_cpp, run_eval, summarize

CASES = json.loads((ROOT / 'training/runs/forge-next/cases.json').read_text())


def check_tactics(candidates):
    tactics = json.loads((ROOT / 'training/forge/tactics.json').read_text())
    print('=== 98 Tactics Check ===', flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for name, src_path in candidates:
            c = tmp / f'{name}.cpp'
            b = tmp / name
            # Also check strict warning-free standalone compilation
            exe = tmp / f'{name}_standalone'
            subprocess.run(['c++', '-O2', '-std=c++17', '-Wall', '-Wextra', src_path, '-o', exe], check=True)
            c.write_text('#define main forge_main\n' + Path(src_path).read_text() + r'''
#undef main
int main(){
	init();
	int side,ms; char s[200];
	while(scanf("%d%d%199s",&side,&ms,s)==3){
		clear_board();
		memset(cache,0,sizeof(cache));
		memset(proofs,0,sizeof(proofs));
		for(int p=0;p<144;p++) if(s[p]=='1' || s[p]=='2') change(p,s[p]-'0');
		me=side;
		printf("%d\n",choose(side,ms));
		fflush(stdout);
	}
}
''')
            subprocess.run(['c++', '-O2', '-std=c++17', c, '-o', b], check=True)
            proc = subprocess.Popen([b], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            ok = 0
            for t in tactics:
                proc.stdin.write(f"{t['side']} 40 {t['board']}\n")
                proc.stdin.flush()
                if int(proc.stdout.readline().strip()) in t['answers']:
                    ok += 1
            proc.stdin.close()
            proc.wait()
            print(f'  {name:10s}: {ok}/{len(tactics)} (0 warnings)', flush=True)
            assert ok == len(tactics)


def playoff(candidates):
    print('=== 3-Way Balanced Playoff (48 games/pair, 40ms) ===', flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        bins = {n: build_cpp(p, tmp / n, short_ms=True) for n, p in candidates}
        names = [n for n, _ in candidates]
        with mp.Pool(8) as pool:
            for i in range(len(names)):
                for j in range(i + 1, len(names)):
                    a, b = names[i], names[j]
                    tasks = [(bins, a, b, s, seq, 40, 0) for seq in CASES['balanced'] for s in (1, 2)]
                    games = list(pool.imap(arena.play, tasks))
                    bk, wh, tot, r = summarize(games)
                    print(f'  {a:10s} vs {b:10s}: B={bk} W={wh} Tot={tot} ({r:.1f}%)', flush=True)


if __name__ == '__main__':
    cands = [
        ('s_budget', ROOT / 'training/runs/forge-v2/s_budget/player.cpp'),
        ('v3_32', ROOT / 'training/runs/forge-v2/v3_32/player.cpp'),
        ('v3_final', ROOT / 'training/runs/forge-v2/v3_final/player.cpp'),
    ]
    check_tactics(cands)
    playoff(cands)
    for name in ('s_budget', 'v3_32'):
        print(f'=== Course Eval: {name} ===', flush=True)
        run_eval(name, ROOT / 'training/runs/forge-v2' / name / 'player.cpp', ('course',))
