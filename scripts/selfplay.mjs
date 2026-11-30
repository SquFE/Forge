import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync, mkdirSync, renameSync, mkdtempSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { AB_PROFILES, EVAL_CONFIG } from '../teacher/build/ai-config.mjs';
import { searchAb } from '../teacher/build/search.mjs';
import { checkWin } from '../teacher/build/board.mjs';
import { createLeafEvaluator } from '../teacher/build/leaf/evaluator.mjs';
import { decodeLeafModel } from '../teacher/build/leaf/net.mjs';
import { LINE_COUNT, LINE_STARTS, WINDOW_COUNT } from '../teacher/build/lines.mjs';
import { N_CELLS } from '../teacher/build/types.mjs';

const [output, count = '128', seedArg = '20261128'] = process.argv.slice(2);
const games = Number(count), seed = Number(seedArg);
if (!output || !Number.isSafeInteger(games) || games < 1 ||
    !Number.isSafeInteger(seed) || seed < 1 || seed + games > 0xffffffff) {
  throw Error('Usage: node scripts/selfplay.mjs NEW_BATCH_DIR [games] [positive_seed]');
}
const destination = resolve(output);
const weights = readFileSync(new URL('../teacher/upstream/leaf-v1.bin', import.meta.url));
const sha = createHash('sha256').update(weights).digest('hex');
assert.equal('sha256:' + sha, EVAL_CONFIG.hash);
assert.deepEqual([N_CELLS, LINE_COUNT, LINE_STARTS.length - 1, WINDOW_COUNT], [144, 54, 54, 320]);
const net = decodeLeafModel(weights);
const leafFactory = cache => createLeafEvaluator(cache, net, EVAL_CONFIG);
const profile = AB_PROFILES.easy;
const opening = [[5,6,1],[6,5,1],[5,5,2],[6,6,2]];
function makeRandom(state) {
  return () => {
    state ^= state << 13;
    state ^= state >>> 17;
    state ^= state << 5;
    return (state >>> 0) / 4294967296;
  };
}
function play(gameSeed) {
  // Hash consecutive seeds so neighboring games explore different early lines.
  const random = makeRandom(createHash('sha256').update(String(gameSeed)).digest().readUInt32LE() || 1);
  const board = new Uint8Array(N_CELLS);
  for (const [r,c,p] of opening) board[r*12+c] = p;
  const moves = [];
  let winner = 0;
  for (let ply = 0; ply < 140; ply++) {
    const side = 1 + ply % 2;
    const move = searchAb(board, side, { ...profile, noise: ply < 8 ? 700 : 100,
      random, leafFactory }).move;
    assert(Number.isInteger(move) && move >= 0 && move < N_CELLS && board[move] === 0);
    board[move] = side;
    moves.push(move);
    if (checkWin(board, move)) { winner = side; break; }
  }
  return { id: String(gameSeed), moves, winner };
}
mkdirSync(dirname(destination), { recursive: true });
const staging = mkdtempSync(join(dirname(destination), '.selfplay-'));
const records = [];
for (let i = 0; i < games; i++) {
  records.push(JSON.stringify(play(seed + i)));
  if ((i+1) % 16 === 0) console.log('Completed', i+1, '/', games);
}
writeFileSync(join(staging, 'games.jsonl'), records.join('\n')+'\n');
writeFileSync(join(staging, 'source.json'), JSON.stringify({ schema: 1, games, seed, opening,
  size: 12, rule: 'freestyle >=5', firstPlayer: 1, engine: 'dayanzaiHappy/DaFeiYuGomo',
  commit: 'c83382c9a395540c24a3b09fce301ba853d50cd0', leafSha256: sha,
  profile, earlyNoise: 700, earlyPlies: 8, lateNoise: 100, rootPolicy: null }, null, 2)+'\n');
renameSync(staging, destination);
