import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { appendFileSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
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

async function game(tier, seed, baseline, opening = []) {
  let state = createHash('sha256').update(String(seed)).digest().readUInt32LE() || 1;
  const random = () => {
    state ^= state << 13;
    state ^= state >>> 17;
    state ^= state << 5;
    return (state >>> 0) / 4294967296;
  };
  const version = process.env.MATCH_VERSION || 'baselineV2';
  const playerArgs = ['training/play.py','--version',version];
  const checkpoint = process.env.MATCH_RL_CHECKPOINT;
  if (checkpoint) playerArgs.push('--rl-checkpoint', checkpoint);
  if (opening.length) playerArgs.push('--opening', ...opening.map(String));
  const width = Number(process.env.MATCH_WIDTH || 8);
  const depth = Number(process.env.MATCH_DEPTH || 4);
  playerArgs.push('--depth', String(depth), '--width', String(width));
  if (cacheDir) playerArgs.push('--match-cache', join(cacheDir, 'moves.sqlite'));
  const native = process.env.MATCH_RL_NATIVE;
  if (native) assert(checkpoint && process.env.MATCH_RL_WEIGHTS && !cacheDir && opening.length===4 && width===8);
  const args = native ? [process.env.MATCH_RL_WEIGHTS,'.99',String(depth),'--match',...opening.map(String)] : playerArgs;
  const bot = spawn(native || python, args, {stdio: ['pipe','pipe','inherit']});
  const closed = new Promise((resolve, reject) => {
    bot.once('error', reject);
    bot.once('close', resolve);
  });
  const replies = createInterface({input:bot.stdout})[Symbol.asyncIterator]();
  const send = line => bot.stdin.write(line + '\n');
  const board = new Uint8Array(144);
  board[66] = board[77] = 1;
  board[65] = board[78] = 2;
  const moves = [...opening];
  for (const [ply, move] of opening.entries()) {
    assert.equal(board[move], 0);
    board[move] = 1 + ply%2;
    assert(!checkWin(board, move));
  }
  const turnMs = [];
  let winner = 0;
  try {
    send('START ' + baseline);
    assert.equal((await replies.next()).value, 'OK');
    for (let ply = moves.length; ply < 140; ply++) {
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
  return {id: tier+'-'+seed+'-'+baseline, tier, seed, baseline, version: checkpoint || version, depth, opening,
          width, winner, moves, turnMs};
}

const records = [];
const requested = process.argv.slice(4);
const tiers = requested.length ? requested : ['easy', 'normal'];
writeFileSync(output, '', {flag:'wx'});
// Exactly the four square symmetries that preserve both colors of the course start.
function canonical(moves, positionOnly = false) {
  const variants = [];
  for (const transpose of [false,true]) for (const rotate of [false,true]) {
    const seq = moves.map(i => {
      const cell = transpose ? i%12*12 + Math.floor(i/12) : i;
      return rotate ? 143-cell : cell;
    });
    const key = positionOnly ? [0,1].map(c => seq.filter((_,i) => i%2===c).sort((a,b)=>a-b)) : seq;
    variants.push(JSON.stringify(key));
  }
  return variants.sort()[0];
}

function bookOpening(seed) {
  const occupied = new Set([65,66,77,78]);
  const prefix = [];
  for (let ply=0; ply<4; ply++) {
    const candidates = Array.from({length:144}, (_,i)=>i).filter(i =>
      !occupied.has(i) && [...occupied].some(j =>
        Math.abs(i%12-j%12)<=1 && Math.abs(Math.floor(i/12)-Math.floor(j/12))<=1));
    const n = createHash('sha256').update('book:'+seed+':'+ply).digest().readUInt32LE();
    const move = candidates[n % candidates.length];
    occupied.add(move);
    prefix.push(move);
  }
  return prefix;
}

for (const tier of tiers) {
  assert(Object.hasOwn(AB_PROFILES, tier), 'Unknown teacher tier: ' + tier);
  if (process.env.MATCH_BOOK) {
    const book = JSON.parse(readFileSync(process.env.MATCH_BOOK, 'utf8'));
    const whiteOnly = process.env.MATCH_WHITE_TEST === '1';
    const blackOnly = process.env.MATCH_BLACK_TEST === '1';
    assert(!(whiteOnly && blackOnly));
    const colors = whiteOnly ? [2] : blackOnly ? [1] : [1, 2];
    for (const {seed, opening} of book) for (const color of colors) {
      const record = await game(tier, seed, color, opening);
      appendFileSync(output, JSON.stringify(record)+'\n');
    }
    continue;
  }
  if (process.env.MATCH_WHITE_TEST === '1' || process.env.MATCH_BLACK_TEST === '1') {
    assert(!(process.env.MATCH_WHITE_TEST === '1' && process.env.MATCH_BLACK_TEST === '1'));
    const color = process.env.MATCH_BLACK_TEST === '1' ? 1 : 2;
    const used = new Set();
    for (const source of ['data/pilot-v1/games.jsonl','matches/baselineV2-depth4-width8-hard-100-unique.jsonl','matches/v2-depth4-hard-100-unique.jsonl']) {
      for (const line of readFileSync(source,'utf8').trim().split('\n')) {
        used.add(canonical(JSON.parse(line).moves.slice(0,4), true));
      }
    }
    for (let seed=901000;records.length<50;seed++) {
      const opening = bookOpening(seed);
      const key = canonical(opening,true);
      if (used.has(key)) continue;
      used.add(key);
      const record = await game(tier,seed,color,opening);
      records.push(record);
      appendFileSync(output, JSON.stringify(record)+'\n');
      if (records.length%10===0) console.log(records.length+'/50');
    }
    continue;
  }
  if (process.env.MATCH_UNIQUE === '1') {
    const seen = new Set();
    for (const name of readdirSync('matches').filter(name => name.endsWith('.jsonl'))) {
      for (const line of readFileSync(join('matches',name),'utf8').split('\n').filter(Boolean)) {
        seen.add(canonical(JSON.parse(line).moves));
      }
    }
    const openings = new Set();
    let accepted = 0, duplicates = 0;
    for (let seed=20261201; accepted<50; seed++) {
      const book = bookOpening(seed);
      const key = canonical(book,true);
      if (openings.has(key)) continue;
      openings.add(key);
      const pair = [];
      for (const color of [1,2]) pair.push(await game(tier,seed,color,book));
      const keys = pair.map(r=>canonical(r.moves));
      if (keys[0]===keys[1] || keys.some(k=>seen.has(k))) { duplicates++; continue; }
      for (const k of keys) seen.add(k);
      for (const r of pair) appendFileSync(output,JSON.stringify(r)+'\n');
      accepted++;
      if (accepted%10===0) console.log({accepted,duplicates});
    }
    continue;
  }
  for (let pair = 0; pair < 25; pair++) {
    for (const side of [1,2]) {
      const record = await game(tier, 20261130+pair, side);
      records.push(record);
      appendFileSync(output, JSON.stringify(record) + '\n');
    }
    if ((pair+1)%5 === 0) console.log(records.length + '/' + (50 * tiers.length));
  }
}
