#!/usr/bin/env node
/* 批量随机模拟：random / explorer / steady / gambler
 * 用法：node qa/sim/run_batch.cjs
 * 输出：qa/sim-summary.json、qa/sim/batch-index.json、保留的 qa/sim/runs/<runId>.jsonl
 */
'use strict';
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const L = require('./sim_lib.cjs');
const AD = require('./adapter.cjs');

const ROOT = path.join(__dirname, '..', '..');
const RUNS_DIR = path.join(__dirname, 'runs');
const GAME = path.join(ROOT, 'game');
const GAME_HASH = crypto.createHash('sha256').update(fs.readFileSync(path.join(GAME, 'index.html'))).digest('hex');

const PLAN = { random: 1000, explorer: 300, steady: 300, gambler: 300 };
const KEEP_MIN = 3;            // 每个画像保底留 1..3 号种子
const KEEP_PER_OUTCOME = 2;    // 每种结局再留 2 条
const KEEP_PER_ABNORMAL = 5;

function median(a) { if (!a.length) return 0; const b = a.slice().sort((x, y) => x - y); const m = b.length >> 1; return b.length % 2 ? b[m] : Math.round((b[m - 1] + b[m]) / 2); }
function mean(a) { return a.length ? a.reduce((s, x) => s + x, 0) / a.length : 0; }
function round(x, d = 2) { const p = Math.pow(10, d); return Math.round(x * p) / p; }

const summary = { generatedAt: new Date().toISOString(), gameHash: GAME_HASH, profiles: {}, coverage: { events: {}, scenes: {} }, totals: {} };
const batchIndex = { generatedAt: summary.generatedAt, runs: [] };
const eventCounts = {}, sceneCounts = {};

const allDiscovered = new Set();

for (const [profile, n] of Object.entries(PLAN)) {
  fs.mkdirSync(RUNS_DIR, { recursive: true });
  const endingCounts = {}, statusCounts = {};
  const steps = [], fens = [];
  let ended = 0, deadEnds = 0, errors = 0, stuck = 0, loops = 0;
  const keep = new Map(); // outcome -> count
  const keptRuns = [];
  const stepChars = [];
  const t0 = Date.now();
  for (let seed = 1; seed <= n; seed++) {
    const runId = `${profile}-${String(seed).padStart(4, '0')}`;
    // 先跑一遍不留档（便宜），决定是否留档后再写？为省时间：估算保留条件先跑不留档不划算，这里直接根据结果写文件一次
    // 用临时路径运行，保留才挪到正式名
    const tmpPath = path.join('/tmp', `tgsim-${runId}.jsonl`);
    const r = L.runEpisode({ profile, seed, runId, tracePath: tmpPath, gameHash: GAME_HASH });
    const st = r.terminal.status;
    statusCounts[st] = (statusCounts[st] || 0) + 1;
    if (st === 'ended') { ended++; endingCounts[r.terminal.outcome] = (endingCounts[r.terminal.outcome] || 0) + 1; } else if (st === 'deadEnd') deadEnds++; else if (st === 'error') errors++; else if (st === 'stuck') stuck++; else if (st === 'loop') loops++;
    stepChars.push(r.stepsMeta.meanTextChars);
    if (r.endingState) { steps.push(r.terminal.steps); fens.push(r.endingState.fen); }
    r.eventsSeen.forEach(e => { eventCounts[e] = (eventCounts[e] || 0) + 1; });
    r.scenesSeen.forEach(s => { sceneCounts[s] = (sceneCounts[s] || 0) + 1; });
    // 保留条件
    const oc = r.terminal.outcome || st;
    const cnt = keep.get(oc) || 0;
    let keepThis = false;
    if (seed <= KEEP_MIN) keepThis = true;
    else if (st === 'ended' && r.terminal.outcome !== '7' && cnt < KEEP_PER_OUTCOME) keepThis = true;
    else if (st !== 'ended' && cnt < KEEP_PER_ABNORMAL) keepThis = true;
    if (keepThis && cnt < KEEP_MIN + KEEP_PER_OUTCOME + KEEP_PER_ABNORMAL) {
      keep.set(oc, cnt + 1);
      const finalPath = path.join(RUNS_DIR, runId + '.jsonl');
      fs.renameSync(tmpPath, finalPath);
      keptRuns.push({ runId, seed, outcome: r.terminal.outcome, status: st, steps: r.terminal.steps, tracePath: `qa/sim/runs/${runId}.jsonl`, fen: r.endingState && r.endingState.fen });
    } else {
      try { fs.unlinkSync(tmpPath); } catch (e) {}
    }
    if (seed % 200 === 0) console.error(`${profile}: ${seed}/${n} (${((Date.now() - t0) / 1000).toFixed(1)}s)`);
  }
  summary.profiles[profile] = {
    seedRange: [1, n],
    seeds: n,
    ended, deadEnds, errors, stuck, loops,
    endingCounts,
    statusCounts,
    steps: { min: steps.length ? Math.min(...steps) : 0, median: median(steps), mean: round(mean(steps), 1), max: steps.length ? Math.max(...steps) : 0 },
    fen: { median: round(median(fens), 2), mean: round(mean(fens), 2), max: fens.length ? round(Math.max(...fens), 2) : 0, min: fens.length ? round(Math.min(...fens), 2) : 0 },
    meanTextChars: Math.round(mean(stepChars)),
    keptRunIds: keptRuns.map(x => x.runId),
  };
  keptRuns.forEach(x => { batchIndex.runs.push({ ...x, profile, layer: 'S1', whitebox: false, tracePath: x.tracePath }); });
  console.error(`done ${profile} in ${((Date.now() - t0) / 1000).toFixed(1)}s`);
}

const A = AD.A;
summary.coverage.events = {
  total: A.EVENTS.length,
  covered: Object.keys(eventCounts).length,
  counts: Object.fromEntries(A.EVENTS.map(e => [e.id, eventCounts[e.id] || 0])),
  missing: A.EVENTS.map(e => e.id).filter(id => !eventCounts[id]),
};
summary.coverage.scenes = {
  total: A.SCENES.length,
  covered: Object.keys(sceneCounts).length,
  counts: Object.fromEntries(A.SCENES.map(s => [s.id, sceneCounts[s.id] || 0])),
  missing: A.SCENES.map(s => s.id).filter(id => !sceneCounts[id]),
};
summary.totals = {
  runs: Object.values(PLAN).reduce((s, x) => s + x, 0),
  runsKeptWithTrace: batchIndex.runs.length,
};
fs.writeFileSync(path.join(__dirname, '..', 'sim-summary.json'), JSON.stringify(summary, null, 2), 'utf8');
fs.writeFileSync(path.join(__dirname, 'batch-index.json'), JSON.stringify(batchIndex, null, 2), 'utf8');
console.log(JSON.stringify({ profiles: Object.fromEntries(Object.entries(summary.profiles).map(([k, v]) => [k, { ended: v.ended, endingCounts: v.endingCounts, statusCounts: v.statusCounts, steps: v.steps, fen: v.fen }])), coverage: { events: summary.coverage.events.covered + '/' + summary.coverage.events.total, scenes: summary.coverage.scenes.covered + '/' + summary.coverage.scenes.total, missingEvents: summary.coverage.events.missing }, kept: batchIndex.runs.length }, null, 2));
