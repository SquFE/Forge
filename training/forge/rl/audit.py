from advance import DEST, MATCH, LAST, OUT, opening_key, json
from check import train_check, read, replay


def verify_models():
    cases=json.loads((DEST/'cases.json').read_text())
    old=sum(json.loads((OUT/'train.json').read_text()),[])
    all_cases=old+sum(cases['train'],[])+cases['ordinary']+cases['balanced']
    assert len(set(map(opening_key,all_cases)))==len(all_cases)
    for n,last in LAST.items():
        train_check(n,DEST,4,last)


def verify_games():
    cases=json.loads((DEST/'cases.json').read_text())
    total=0
    for group in ('ordinary','balanced','course','line'):
        for n in [*LAST,'forge']+(['v3'] if group in cases else []):
            games=read(MATCH/f'{group}-{n}.jsonl')
            for g in games:
                assert g['us']==n
                replay(g)
                if group=='course':
                    if 'forge_start_ms' in g:
                        assert g['forge_start_ms']<1000
                        assert g['forge_start_ms']+sum(g['times'][2-g['side']])<90000
                    for side,ts in enumerate(g['times'],1):
                        if side!=g['side'] and g['opponent']=='rapfi':
                            # External reference is node-limited. Report wall-time overruns.
                            if max(ts)>=2000: print(n,'vs Rapfi, reference peak ms',max(ts))
                            continue
                        assert max(ts)<2000 and sum(ts)<90000
            for o in (['rapfi'] if n=='forge' else ['forge','rapfi']):
                part=[g for g in games if g['opponent']==o]
                if group=='line':
                    nodes=[30000,120000,600000] if o=='rapfi' else [0]
                    assert [(g['opening'][-1],g.get('nodes') or 0) for g in part]==[
                        (q,k) for q in (41,64,76) for k in nodes]
                    assert all(g['side']==2 and g['opening'][:5]==[52,53,88,99,63] for g in part)
                else:
                    for s in (1,2):
                        assert [g['opening'] for g in part if g['side']==s]==cases.get(group,[[]])
            total+=len(games)
    print(total,'games verified')


if __name__=='__main__':
    verify_models()
    verify_games()
