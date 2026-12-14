"""Select a second, less one-sided suite before playing matches."""
import json
from pathlib import Path
from arena import starts
from rapfi import Rapfi

if __name__ == '__main__':
    cases = []
    engine = Rapfi()
    try:
        for seq in starts(2000, 15423)[1:]:
            engine.move(seq, 24000)
            score = engine.evaluation
            if score and 'M' not in score and abs(int(score)) <= 90:
                cases.append(seq)
                if len(cases)==24:
                    break
    finally:
        engine.close()
    if len(cases)!=24:
        raise RuntimeError('Not enough positions')
    Path(__file__).with_name('balanced.json').write_text(json.dumps(cases)+'\n')
