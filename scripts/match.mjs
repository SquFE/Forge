import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { appendFileSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createInterface } from 'node:readline';
import { AB_PROFILES, EVAL_CONFIG } from '../teacher/build/ai-config.mjs';
import { checkWin } from '../teacher/build/board.mjs';
import { createLeafEvaluator } from '../teacher/build/leaf/evaluator.mjs';
import { decodeLeafModel } from '../teacher/build/leaf/net.mjs';
import { searchAb } from '../teacher/build/search.mjs';

// Run from the project root after building the 12x12 teacher.
const [python, output] = process.argv.slice(2);
const cacheDir = process.env.MATCH_TIMING === '1' ? mkdtempSync(join(tmpdir(), 'gomoku-series-')) : null;
if (cacheDir) process.on('exit', () => rmSync(cacheDir, {recursive: true, force: true}));
const bytes = readFileSync('teacher/upstream/leaf-v1.bin');
assert.equal('sha256:' + createHash('sha256').update(bytes).digest('hex'), EVAL_CONFIG.hash);
const net = decodeLeafModel(bytes);
const leafFactory = cache => createLeafEvaluator(cache, net, EVAL_CONFIG);

async function game(tier, seed, baseline) {
  let state = createHash('sha256').update(String(seed)).digest().readUInt32LE() || 1;
  const random = () => {
    state ^= state << 13;
    state ^= state >>> 17;
    state ^= state << 5;
    return (state >>> 0) / 4294967296;
  };
  const playerArgs = ['training/play.py'];
  if (process.env.MATCH_WIDTH) playerArgs.push('--width', process.env.MATCH_WIDTH);
  const depth = Number(process.env.MATCH_DEPTH || 2);
  playerArgs.push('--depth', String(depth));
  if (cacheDir) playerArgs.push('--match-cache', join(cacheDir, 'moves.sqlite'));
  const bot = spawn(python, playerArgs, {stdio: ['pipe','pipe','inherit']});
  const closed = new Promise((resolve, reject) => {
    bot.once('error', reject);
    bot.once('close', resolve);
  });
  const replies = createInterface({input:bot.stdout})[Symbol.asyncIterator]();
  const send = line => bot.stdin.write(line + '\n');
  const board = new Uint8Array(144);
  board[66] = board[77] = 1;
  board[65] = board[78] = 2;
  const moves = [];
  const turnMs = [];
  let winner = 0;
  try {
    send('START ' + baseline);
    assert.equal((await replies.next()).value, 'OK');
    for (let ply = 0; ply < 140; ply++) {
      const side = 1 + ply % 2;
      let move;
      if (side === baseline) {
        send('TURN');
        const reply = (await replies.next()).value;
        assert.match(reply, /^\d+ \d+$/);
        const [r,c] = reply.split(' ').map(Number);
        assert(r < 12 && c < 12);
        move = 12*r+c;
        if (cacheDir) {
          const stats = JSON.parse((await replies.next()).value);
          turnMs.push(stats.ms);
        }
      } else {
        move = searchAb(board, side, {...AB_PROFILES[tier], random, leafFactory}).move;
        send('PLACE ' + Math.floor(move/12) + ' ' + move%12);
      }
      assert(Number.isInteger(move) && board[move] === 0);
      moves.push(move);
      board[move] = side;
      if (checkWin(board, move)) { winner = side; break; }
    }
    bot.stdin.end('END ' + (winner === 0 ? 0 : winner === baseline ? 1 : 2) + '\n');
    assert.equal(await closed, 0);
  } finally {
    if (bot.exitCode === null) bot.kill();
  }
  return {id: tier+'-'+seed+'-'+baseline, tier, seed, baseline, depth,
          width: Number(process.env.MATCH_WIDTH || 16), winner, moves, turnMs};
}

const records = [];
const requested = process.argv.slice(4);
const tiers = requested.length ? requested : ['easy', 'normal'];
writeFileSync(output, '', {flag:'wx'});
for (const tier of tiers) {
  assert(Object.hasOwn(AB_PROFILES, tier), 'Unknown teacher tier: ' + tier);
  for (let pair = 0; pair < 25; pair++) {
    for (const side of [1,2]) {
      const record = await game(tier, 20261130+pair, side);
      records.push(record);
      appendFileSync(output, JSON.stringify(record) + '\n');
    }
    if ((pair+1)%5 === 0) console.log(records.length + '/' + (50 * tiers.length));
  }
}
