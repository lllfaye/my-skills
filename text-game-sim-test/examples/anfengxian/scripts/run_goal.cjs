#!/usr/bin/env node
/* 目标派（白盒）：为 9 个结局各找一条完整通关见证，写轨迹到 qa/sim/runs/goal-*.jsonl
 * 用法：node qa/sim/run_goal.cjs
 * 输出：qa/sim/goal-witnesses.json
 */
'use strict';
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const L = require('./sim_lib.cjs');
const AD = require('./adapter.cjs');

const ROOT = path.join(__dirname, '..', '..');
const GAME = path.join(ROOT, 'game');
const GAME_HASH = crypto.createHash('sha256').update(fs.readFileSync(path.join(GAME, 'index.html'))).digest('hex');

/* 每个结局的目标路线；革职流放(7) 直接用 random 的稳定见证即可，也给一个 goal 兜底扫描 */
const TARGETS = [
  { ending: '0', route: 'poya', label: '破衙（中途死）' },
  { ending: '1', route: 'usurper', label: '改元' },
  { ending: '11', route: 'siegeFail', label: '困守' },
  { ending: '2', route: 'replace', label: '取而代之' },
  { ending: '3', route: 'sameflow', label: '同流' },
  { ending: '4', route: 'promotion', label: '升迁调任' },
  { ending: '5', route: 'riot', label: '民变身死' },
  { ending: '6', route: 'stay', label: '留任察看' },
];
const MAX_SCAN = 60;

const out = { generatedAt: new Date().toISOString(), gameHash: GAME_HASH, witnesses: [] };

for (const t of TARGETS) {
  const script = L.makeGoalScript(t.route);
  let found = null;
  for (let seed = 1; seed <= MAX_SCAN && !found; seed++) {
    const probe = L.runEpisode({ profile: 'goal', seed, runId: `probe-${t.route}-${seed}`, script });
    if (probe.terminal.ended && String(probe.terminal.outcome) === String(t.ending)) {
      const runId = `goal-${t.route}-${String(seed).padStart(4, '0')}`;
      const tracePath = path.join(__dirname, 'runs', runId + '.jsonl');
      const r = L.runEpisode({ profile: 'goal', seed, runId, script, tracePath, gameHash: GAME_HASH });
      const ev = new Set(probe.eventsSeen || []);
      found = {
        ending: t.ending, route: t.route, label: t.label, expect: String(script.expect),
        runId, seed, status: r.terminal.status, outcome: r.terminal.outcome, outcomeName: r.terminal.outcomeName, tag: r.terminal.tag,
        steps: r.terminal.steps, tracePath: `qa/sim/runs/${runId}.jsonl`,
        endingState: r.endingState,
        scenePref: script.pref,
        reachEstimate: script.res,
        eventsSeen: r.eventsSeen, scenesSeen: r.scenesSeen,
      };
      console.error(`witness ${t.label}: seed=${seed} steps=${r.terminal.steps} okay=${String(r.terminal.outcome) === String(t.ending)}`);
    }
  }
  if (!found) console.error(`NO WITNESS for ${t.label} (${t.route}) in ${MAX_SCAN} seeds`);
  out.witnesses.push(found || { ending: t.ending, route: t.route, label: t.label, failed: true });
}

/* 结局 7（革职流放）：用 random 种子找见证，保证由无目标策略也能到达 */
{
  let found = null;
  for (let seed = 1; seed <= 60 && !found; seed++) {
    const r = L.runEpisode({ profile: 'random', seed, runId: `random-${String(seed).padStart(4, '0')}`, tracePath: path.join(__dirname, 'runs', `random-${String(seed).padStart(4, '0')}.jsonl`), gameHash: GAME_HASH });
    if (r.terminal.ended && String(r.terminal.outcome) === '7') {
      found = { ending: '7', route: 'random', label: '革职流放', expect: '7', runId: `random-${String(seed).padStart(4, '0')}`, seed, status: r.terminal.status, outcome: r.terminal.outcome, outcomeName: r.terminal.outcomeName, tag: r.terminal.tag, steps: r.terminal.steps, tracePath: `qa/sim/runs/random-${String(seed).padStart(4, '0')}.jsonl`, endingState: r.endingState, eventsSeen: r.eventsSeen, scenesSeen: r.scenesSeen };
    }
  }
  out.witnesses.push(found || { ending: '7', route: 'random', label: '革职流放', failed: true });
}

fs.writeFileSync(path.join(__dirname, 'goal-witnesses.json'), JSON.stringify(out, null, 2), 'utf8');
console.log(JSON.stringify(out.witnesses.map(w => ({ ending: w.ending, label: w.label, route: w.route, seed: w.seed, runId: w.runId, outcome: w.outcome, name: w.outcomeName, steps: w.steps, fen: w.endingState && w.endingState.fen })), null, 1));
