/* 生成 meta 证据：确定性复跑 + 事件/场景/关键选项见证映射
 * 用法：node qa/sim/build_meta.cjs
 * 输出：qa/sim/coverage-witness.json
 */
'use strict';
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const ROOT = path.resolve(__dirname, '..', '..');
const L = require('./sim_lib.cjs');
const A = require(path.join(ROOT, 'game', 'data.js'));
const sha = (x) => crypto.createHash('sha1').update(typeof x === 'string' ? x : JSON.stringify(x)).digest('hex').slice(0, 12);

// 1) 确定性：同种子两遍
const det = [];
for (const [profile, seed] of [['random', 7], ['random', 12345], ['steady', 3], ['gambler', 2]]) {
  const a = L.runEpisode({ profile, seed, runId: 'det-a', keepStepText: true });
  const b = L.runEpisode({ profile, seed, runId: 'det-b', keepStepText: true });
  det.push({
    profile, seed,
    steps: a._steps.length,
    outcomeA: a.terminal.outcome, outcomeB: b.terminal.outcome,
    hashA: sha(a._steps), hashB: sha(b._steps),
    identical: sha(a._steps) === sha(b._steps),
  });
}

// 2) 事件/场景见证：重跑已保留的批量 run，读取 eventsSeen/scenesSeen
const idx = JSON.parse(fs.readFileSync(path.join(__dirname, 'batch-index.json'), 'utf8'));
const gw = JSON.parse(fs.readFileSync(path.join(__dirname, 'goal-witnesses.json'), 'utf8'));
const kept = idx.runs.map((r) => Object.assign({}, r, { witness: true }));
const evWitness = {}, scWitness = {};
let mismatch = 0;
const perRun = [];
for (const r of kept) {
  const res = L.runEpisode({ profile: r.profile, seed: r.seed, runId: r.runId });
  if (String(res.terminal.outcome) !== String(r.outcome)) mismatch++;
  perRun.push({ runId: r.runId, outcome: res.terminal.outcome, events: (res.eventsSeen || []).length, scenes: (res.scenesSeen || []).length });
  (res.eventsSeen || []).forEach((e) => { if (!evWitness[e]) evWitness[e] = r.runId; });
  (res.scenesSeen || []).forEach((s) => { if (!scWitness[s]) scWitness[s] = r.runId; });
}
(gw.witnesses || []).forEach((w) => {
  (w.eventsSeen || []).forEach((e) => { if (!evWitness[e]) evWitness[e] = w.runId; });
  (w.scenesSeen || []).forEach((s) => { if (!scWitness[s]) scWitness[s] = w.runId; });
});

// 3) 关键选项见证：从轨迹里收集 chosen.kind in choice/r4c/r10c 的 id → runId
const traceRuns = kept.map((r) => r.runId).concat((gw.witnesses || []).map((w) => w.runId), ['blind-s2']);
const choiceWitness = {};
for (const rid of traceRuns) {
  const p = path.join(__dirname, 'runs', rid + '.jsonl');
  if (!fs.existsSync(p)) continue;
  for (const line of fs.readFileSync(p, 'utf8').split('\n')) {
    if (!line.trim()) continue;
    let o; try { o = JSON.parse(line); } catch (e) { continue; }
    if (o.type === 'run' && rid === 'blind-s2' && o.steps) continue;
    if (rid === 'blind-s2') {
      // 盲玩轨迹格式：{step, day, text, buttons, chosen}；chosen 为标签字符串，跳过（不计入选项 id 见证）
      continue;
    }
    const ch = o.chosen;
    if (o.type === 'step' && ch && ['choice', 'r4c', 'r10c'].indexOf(ch.kind) >= 0 && ch.id) {
      if (!choiceWitness[ch.id]) choiceWitness[ch.id] = rid;
    }
  }
}

// 场景选项全集（用于报告口径）
const sceneChoiceIds = [];
(A.SCENES || []).forEach((sc) => (sc.choices || []).forEach((c) => {
  sceneChoiceIds.push(c.id);
  (c.sub || []).forEach((s) => sceneChoiceIds.push(s.id));
}));

const out = {
  generatedAt: new Date().toISOString(),
  determinism: det,
  keptRuns: kept.length,
  outcomeMismatchOnRerun: mismatch,
  events: { total: (A.EVENTS || []).length, witnessed: Object.keys(evWitness).length, byId: evWitness, missing: (A.EVENTS || []).map((e) => e.id).filter((id) => !evWitness[id]) },
  scenes: { total: (A.SCENES || []).length, witnessed: Object.keys(scWitness).length, byId: scWitness },
  keyChoices: {
    sceneChoiceDefs: sceneChoiceIds.length,
    filter: 'chosen.kind in (choice, r4c, r10c)，来自 37 条保留批量轨迹 + 8 条 goal 见证轨迹',
    witnessed: Object.keys(choiceWitness).length,
    byId: choiceWitness,
    missingFromSceneDefs: sceneChoiceIds.filter((id) => !choiceWitness[id]),
  },
};
fs.writeFileSync(path.join(__dirname, 'coverage-witness.json'), JSON.stringify(out, null, 2));
console.log(JSON.stringify({
  det, keptRuns: out.keptRuns, mismatch,
  events: out.events.witnessed + '/' + out.events.total, missing: out.events.missing,
  scenes: out.scenes.witnessed + '/' + out.scenes.total,
  keyChoices: out.keyChoices.witnessed + '/' + out.keyChoices.sceneChoiceDefs,
  choiceMissing: out.keyChoices.missingFromSceneDefs,
}, null, 2));
