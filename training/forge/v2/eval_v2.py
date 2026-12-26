"""Evaluate a Forge v2 candidate on the exact same ordinary/balanced/course suites as forge-next."""
import json
import multiprocessing as mp
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FORGE = HERE.parent
ROOT = FORGE.parent.parent
sys.path.insert(0, str(FORGE / 'rl'))
sys.path.insert(0, str(FORGE))
import evaluate as arena
from course import play as course_play

CASES = json.loads((ROOT / 'training/runs/forge-next/cases.json').read_text())
MATCH_DIR = ROOT / 'matches/forge-v2'


def build_cpp(src_path, out_bin, short_ms=True):
    src = Path(src_path).read_text()
    tmp_cpp = Path(out_bin).with_suffix('.cpp')
    if short_ms:
        start_fn = 'start_game' if 'void start_game()' in src else 'startGame'
        me_var = 'me' if ',me,' in src or ',me;' in src else 'us'
        cnt_var = 'stones' if 'int stones,' in src else 'countStones'
        put_fn = 'change' if 'void change(int p,int s)' in src else 'toggle'
        tmp_cpp.write_text('#define main forge_main\n' + src + f'''
#undef main
int main(){{
    init(); {start_fn}();
    int p;
    while(scanf("%d",&p)==1){{
        {me_var}=1+{cnt_var}%2;
        if(p>=0) {put_fn}(p,{me_var});
        else {{printf("%d\\n",choose({me_var},40)); fflush(stdout);}}
    }}
}}
''')
    else:
        tmp_cpp.write_text(src)
    subprocess.run(['c++', '-std=c++17', '-O2', tmp_cpp, '-o', out_bin], check=True)
    return out_bin


def summarize(games):
    d = {1: [0, 0, 0], 2: [0, 0, 0]}
    for g in games:
        s, w = g['side'], g['winner']
        idx = 1 if w == 0 else (0 if w == s else 2)
        d[s][idx] += 1
    tot = [d[1][i] + d[2][i] for i in range(3)]
    n = sum(tot)
    rate = (tot[0] + 0.5 * tot[1]) / n * 100 if n else 0.0
    return d[1], d[2], tot, rate


def run_eval(name, cpp_path, suites=('ordinary', 'balanced'), workers=8):
    MATCH_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cand_short = build_cpp(cpp_path, tmp / name, short_ms=True)
        forge_short = build_cpp(ROOT / 'submission/forge.cpp', tmp / 'forge', short_ms=True)
        paths_short = {'forge': forge_short, name: cand_short}

        with mp.Pool(workers) as pool:
            for kind in suites:
                if kind == 'course':
                    cand_full = build_cpp(cpp_path, tmp / (name + '_full'), short_ms=False)
                    forge_full = build_cpp(ROOT / 'submission/forge.cpp', tmp / 'forge_full', short_ms=False)
                    paths_full = {'forge': forge_full, name: cand_full}
                    out_file = MATCH_DIR / f'course-{name}.jsonl'
                    games = []
                    for opp in ('forge', 'rapfi'):
                        for s in (1, 2):
                            if opp == 'rapfi':
                                rec = course_play({'forge': cand_full}, 'rapfi', s, 1500000)
                                rec['us'] = name
                            else:
                                rec = course_play(paths_full, name, 3 - s, 0)
                                rec['forge_start_ms'] = rec.pop('start_ms')
                                rec.update(us=name, opponent='forge', side=s)
                            games.append(rec)
                    out_file.write_text(''.join(json.dumps(g, separators=(',', ':')) + '\n' for g in games))
                    for opp in ('forge', 'rapfi'):
                        sub = [g for g in games if g['opponent'] == opp]
                        b, w, tot, r = summarize(sub)
                        print(f'  course vs {opp:5s}: B={b} W={w} Tot={tot} ({r:.1f}%)', flush=True)
                    continue

                out_file = MATCH_DIR / f'{kind}-{name}.jsonl'
                tasks = [
                    (paths_short, name, opp, s, seq, 40, 60000)
                    for seq in CASES[kind]
                    for opp in ('forge', 'rapfi')
                    for s in (1, 2)
                ]
                games = list(pool.imap(arena.play, tasks))
                out_file.write_text(''.join(json.dumps(g, separators=(',', ':')) + '\n' for g in games))
                for opp in ('forge', 'rapfi'):
                    sub = [g for g in games if g['opponent'] == opp]
                    b, w, tot, r = summarize(sub)
                    print(f'  {kind:8s} vs {opp:5s}: B={b} W={w} Tot={tot} ({r:.1f}%)', flush=True)
    print(f'Eval {name} finished in {time.time()-t0:.1f}s', flush=True)


if __name__ == '__main__':
    name = sys.argv[1]
    cpp_path = sys.argv[2]
    suites = tuple(sys.argv[3].split(',')) if len(sys.argv) > 3 else ('ordinary', 'balanced')
    run_eval(name, cpp_path, suites)
