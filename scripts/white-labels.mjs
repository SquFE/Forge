import { readFileSync, writeFileSync } from 'node:fs';
import { gzipSync } from 'node:zlib';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';
import { AB_PROFILES, EVAL_CONFIG } from '../teacher/build/ai-config.mjs';
import { decodeLeafModel } from '../teacher/build/leaf/net.mjs';
import { createLeafEvaluator } from '../teacher/build/leaf/evaluator.mjs';
import { searchAb } from '../teacher/build/search.mjs';
import { toWinRate } from '../teacher/build/eval.mjs';
import { checkWin } from '../teacher/build/board.mjs';

const [output, ...sources] = process.argv.slice(2);
assert(sources.length);
const bytes = readFileSync('teacher/upstream/leaf-v1.bin');
assert.equal('sha256:'+createHash('sha256').update(bytes).digest('hex'), EVAL_CONFIG.hash);
const model = decodeLeafModel(bytes);
const tier = process.env.LABEL_TIER || 'hard';
assert(['hard','hint'].includes(tier));
const options = {...AB_PROFILES[tier], noise:0, leafFactory:c=>createLeafEvaluator(c,model,EVAL_CONFIG)};
const rows = [], searched = new Set();
for (const source of sources) {
  for (const line of readFileSync(source,'utf8').trim().split('\n')) {
    const game = JSON.parse(line);
    if (game.baseline !== 2 || game.tier !== 'hard') continue;
    const board = new Uint8Array(144);
    board[66]=board[77]=1;
    board[65]=board[78]=2;
    for (const [ply,move] of game.moves.entries()) {
      const side = 1 + ply%2;
      const key = board.join('');
      if (ply >= 4 && (ply-4)%3===0 && !searched.has(key)) {
        searched.add(key);
        const result = searchAb(board,side,options);
        if (result.depth || !result.aborted) {
          rows.push([game.seed,key,side,2*result.value-1]);
          // Both teacher profiles use full-window root scores.
          for (const candidate of result.top) {
            board[candidate.move]=side;
            if (!checkWin(board,candidate.move) && ply<139)
              rows.push([game.seed,board.join(''),3-side,1-2*toWinRate(candidate.score)]);
            board[candidate.move]=0;
          }
        }
      }
      board[move]=side;
    }
    if (searched.size % 100 < 7) console.log(tier, 'roots searched:', searched.size);
  }
}
writeFileSync(output,gzipSync(rows.map(r=>JSON.stringify(r)).join('\n')+'\n'));
console.log('Analyzed roots:',searched.size,'supervised rows:',rows.length);
