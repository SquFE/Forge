"""DAgger Round 2: play real games with r1_fast (vs self, Forge, Rapfi) on fresh disjoint openings,
then label visited positions with 20k-node Rapfi (plus mild outcome blending).
"""
import gzip
import json
import multiprocessing as mp
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
FORGE = HERE.parent
ROOT = FORGE.parent.parent
sys.path.insert(0, str(FORGE))
from rapfi import Rapfi, INITIAL, won
from arena import starts, opening_key
from collect_v2 import forbidden_keys

OUT_DIR = ROOT / 'training/runs/forge-v2'


def build_fast_bin(src_path, out_bin, ms=20):
    src = Path(src_path).read_text()
    tmp_cpp = Path(out_bin).with_suffix('.cpp')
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
        else {{printf("%d\\n",choose({me_var},{ms})); fflush(stdout);}}
    }}
}}
''')
    subprocess.run(['c++', '-std=c++17', '-O2', tmp_cpp, '-o', out_bin], check=True)
    return str(out_bin)


class FastProc:
    def __init__(self, bin_path):
        self.proc = subprocess.Popen([bin_path], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def play_move(self, seq):
        # Fresh process per game is cleaner & keeps TT clean; here we stream moves incrementally
        pass


def play_one_game(opening, kind, cand_bin, forge_bin, rapfi_eng, rng):
    """Play one full game and return (seq_moves, winner)."""
    # kinds: 'self', 'vs_forge_b', 'vs_forge_w', 'vs_rapfi_b', 'vs_rapfi_w'
    procs = {}
    def start_proc(key, path):
        p = subprocess.Popen([path], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        for mv in opening:
            p.stdin.write(f'{mv}\n')
        p.stdin.flush()
        procs[key] = p

    if kind == 'self':
        start_proc(1, cand_bin)
        start_proc(2, cand_bin)
    elif kind == 'vs_forge_b':
        start_proc(1, cand_bin)
        start_proc(2, forge_bin)
    elif kind == 'vs_forge_w':
        start_proc(1, forge_bin)
        start_proc(2, cand_bin)
    elif kind == 'vs_rapfi_b':
        start_proc(1, cand_bin)
    elif kind == 'vs_rapfi_w':
        start_proc(2, cand_bin)

    seq = list(opening)
    winner = 0
    try:
        while len(seq) < 100:
            s = 1 + len(seq) % 2
            if s in procs:
                p = procs[s]
                p.stdin.write('-1\n')
                p.stdin.flush()
                mv = int(p.stdout.readline().strip())
            else:
                mv = rapfi_eng.move(seq, 25000)
            seq.append(mv)
            for k, p in procs.items():
                p.stdin.write(f'{mv}\n')
                p.stdin.flush()
            if won(INITIAL + seq):
                winner = s
                break
    finally:
        for p in procs.values():
            try:
                p.stdin.close()
                p.wait(timeout=5)
            except Exception:
                p.kill()
    return seq, winner


def worker(args):
    wid, tasks, cand_bin, forge_bin = args
    rapfi = Rapfi()
    rng = random.Random(20261221 + wid * 1000)
    results = []
    try:
        for idx, opening, want_bal, kind in tasks:
            if want_bal:
                rapfi.move(opening, 16000)
                t = rapfi.evaluation
                if not t or 'M' in t or abs(int(t)) > 130:
                    continue
            seq, winner = play_one_game(opening, kind, cand_bin, forge_bin, rapfi, rng)
            # Label visited positions from ply=len(opening) onward with 20k-node Rapfi
            rows = []
            start_ply = len(opening)
            end_ply = min(len(seq), 68)
            for ply in range(start_ply, end_ply):
                s = 1 + ply % 2
                # Prioritize white turns and candidate's own turns
                prob = 0.75 if s == 2 else 0.55
                if rng.random() >= prob:
                    continue
                prefix = seq[:ply]
                q = rapfi.move(prefix, 20000)
                ev = rapfi.evaluation
                if ev is None or ev == 'VAL_NONE':
                    continue
                v_rapfi = (1.0 if ev.startswith('+') else -1.0) if 'M' in ev else float(np.tanh(int(ev) / 400.0))
                z = 0.0 if winner == 0 else (1.0 if winner == s else -1.0)
                mc = z * (0.985 ** (len(seq) - 1 - ply))
                # Blend 88% strong teacher + 12% discounted real game outcome (unless forced mate)
                if 'M' in ev:
                    target = v_rapfi
                else:
                    target = round(0.88 * v_rapfi + 0.12 * mc, 5)
                rows.append([prefix, q, target])
            if rows:
                results.append(dict(valid=(idx % 12 == 0), source=f'dagger_{kind}', rows=rows))
    finally:
        rapfi.close()
    return results


def main():
    t0 = time.time()
    cand_src = sys.argv[1]
    out_name = sys.argv[2]
    seed_offset = int(sys.argv[3]) if len(sys.argv) > 3 else 771221

    forbid = forbidden_keys()
    # Also avoid Round 1 openings
    for p in (ROOT / 'training/runs/forge-next' / 'cases.json',):
        if p.exists():
            cases = json.loads(p.read_text())
            for r in cases.get('train', []):
                forbid.update(map(opening_key, r))
    pool_ops = [o for o in starts(6000, seed_offset)[1:] if opening_key(o) not in forbid]

    # Build diverse DAgger schedule:
    # Support custom scale via 4th arg (default 1 = ~375 games, 3 = ~1100 games)
    scale = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    kinds = ['self', 'self', 'vs_forge_b', 'vs_forge_w', 'vs_rapfi_b', 'vs_rapfi_w', 'vs_rapfi_w']
    n_ord = 280 * scale
    n_bal_cand = 900 * scale
    tasks = []
    for i, o in enumerate(pool_ops[:n_ord]):
        tasks.append((i, o, False, kinds[i % len(kinds)]))
    for i, o in enumerate(pool_ops[n_ord:n_ord + n_bal_cand], start=n_ord):
        tasks.append((i, o, True, kinds[i % len(kinds)]))

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cand_bin = build_fast_bin(cand_src, tmp / 'cand', ms=20)
        forge_bin = build_fast_bin(ROOT / 'submission/forge.cpp', tmp / 'forge', ms=20)
        n_workers = 8
        chunks = [(w, tasks[w::n_workers], cand_bin, forge_bin) for w in range(n_workers)]
        out_path = OUT_DIR / out_name
        total_games = 0
        total_rows = 0
        with mp.Pool(n_workers) as pool, gzip.open(out_path, 'wt') as out:
            for batch in pool.imap_unordered(worker, chunks):
                for g in batch:
                    out.write(json.dumps(g, separators=(',', ':')) + '\n')
                    total_games += 1
                    total_rows += len(g['rows'])
        print(f'DAgger done -> {out_path.name}: {total_games} games, {total_rows} rows in {time.time()-t0:.1f}s', flush=True)


if __name__ == '__main__':
    main()
