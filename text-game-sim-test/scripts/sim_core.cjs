#!/usr/bin/env node
/**
 * 通用 S1 模拟运行核（适配器驱动；不读、不改游戏规则）
 * ====================================================
 * 负责：按步「观察 → 选候选 → 策略决定 → 动作 → 记录」、循环/卡死判定、JSONL 轨迹写出、
 *      random/explorer 内置策略、批量小工具、确定性复跑。
 * 不负责：任何游戏规则/数值/结算——全部在适配器里调游戏自己的公开函数。
 *
 * 用法（CommonJS）：
 *   const core = require('./sim_core.cjs');
 *   const r = core.runEpisode({ adapter, profile: 'random', seed: 1, tracePath: 'qa/sim/runs/random-0001.jsonl', gameHash });
 *
 * 适配器模块需导出：
 *   createEpisode(seed) -> episode
 *     episode.observe()  -> { screen, day, text, options: [{ kind, id?, key?, q?, label, disabled? }], popup? }
 *     episode.act(opt)   -> { ok, delta?, error? }     // 只接当前观察里的选项；失败也可 throw，核会记 error
 *     episode.status()   -> { terminal: false } | { terminal: true, outcome, outcomeName?, tag? }
 *     episode.snapshot() -> 状态深拷贝（只做记录/哈希/diff，黑盒策略不得读它）
 *     episode.run        -> 可选：游戏自己的 run 对象，传给适配器自己的 select/策略
 *     episode.errors     -> 可选：适配器内部捕获的异常数组
 *   select(obs, { episode, run, ctx, profile, popup }) -> { auto?: option, candidates?: option[] }
 *       把「此刻哪些选项算候选、哪些是过场必须点」交还适配器（因为屏/弹窗语义因游戏而异）；
 *       不给则默认全部未禁用选项都算候选、无 auto。
 *   policies? -> { <profile>: fn(candidates, ctx) -> option | { decide(candidates, ctx), whitebox? } }
 *       自定义策略；random / explorer 已内建（ctx.rng, ctx.counts, ctx.pendingGoal... 随取随用）。
 *   track?(episode, obs, ctx) -> void    每步钩子：把覆盖写进 ctx.coverage.events / ctx.coverage.scenes（Set）
 *   endingSummary?(state) -> object      终局摘要（如 { fen, quota, shipped }）；不给则返回 state 快照
 *   hash?(state) -> string               默认 sha1(JSON) 前 12 位
 *   diff?(before, after) -> object       默认逐键 { from, to }
 *   catalog?() -> { events?: [{id}], scenes?: [{id}], choices?: [{id}] }
 *
 * 轨迹格式（与 templates/sim-skeleton.mjs、examples/anfengxian 的实跑轨迹兼容）：
 *   {"type":"run", runId, profile, seed, whitebox, layer:"S1", gameHash, startedAt, maxSteps}
 *   {"type":"step", step, screen, day, popup, options:[kind:id|key|label], chosen:{kind,id,label}, via, stateBeforeHash, stateAfterHash, delta, textChars, textExcerpt, error}
 *   {"type":"end", terminal, outcome, outcomeName?, tag?, steps, status, endingExcerpt?}  或 {type:"end", terminal:false, steps, status, deadInfo|error}
 *
 * 运行状态：ended / deadEnd（没有可选项）/ stuck（到 maxSteps）/ loop（同一状态+选项连续空转）/ error。
 */
'use strict';
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

function mulberry32(a) {
  return function () {
    let t = (a = (a + 0x6D2B79F5) >>> 0);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function sha1(x) {
  return crypto.createHash('sha1').update(typeof x === 'string' ? x : JSON.stringify(x)).digest('hex').slice(0, 12);
}

function defaultDiff(before, after) {
  const out = {};
  const b = before || {}, a = after || {};
  const keys = new Set([...Object.keys(b), ...Object.keys(a)]);
  for (const k of keys) {
    if (JSON.stringify(b[k]) !== JSON.stringify(a[k])) out[k] = { from: b[k], to: a[k] };
  }
  return out;
}

/** 内建策略：随机 / 探索（都只用观察到的选项，不看状态） */
const BUILTIN_POLICIES = {
  random: {
    whitebox: false,
    decide(candidates, ctx) {
      return candidates[Math.floor(ctx.rng() * candidates.length) % candidates.length];
    },
  },
  explorer: {
    whitebox: false,
    decide(candidates, ctx) {
      const rnd = () => candidates[Math.floor(ctx.rng() * candidates.length) % candidates.length];
      if (ctx.rng() < 0.12) return rnd();
      let best = [], bc = Infinity;
      for (const o of candidates) {
        const k = o.kind + ':' + (o.id || o.key || o.label);
        const c = ctx.counts[k] || 0;
        if (c < bc) { bc = c; best = [o]; } else if (c === bc) best.push(o);
      }
      return best[Math.floor(ctx.rng() * best.length) % best.length];
    },
  },
};

function makeRunId(profile, seed) {
  return `${profile}-${String(seed).padStart(4, '0')}`;
}

function optKey(o) { return o.kind + ':' + (o.id || o.key || o.label); }

function optionsSig(obs) {
  return obs.screen + '|' + obs.day + '|' +
    (obs.options || []).filter(o => !o.disabled).map(optKey).join(',');
}

/**
 * 跑一局。
 * @param {object} o
 * @param {object} [o.adapter]       适配器模块（或给 adapterPath）
 * @param {string} [o.profile]       'random' | 'explorer' | 适配器自定义策略名
 * @param {number} o.seed
 * @param {string} [o.runId]
 * @param {number} [o.maxSteps]      默认 900
 * @param {string} [o.tracePath]     给了才写轨迹；父目录自动建
 * @param {string} [o.gameHash]      版本指纹，写进 run 行
 * @param {boolean} [o.whitebox]     不传则取策略声明（或 profile === 'goal'）
 * @param {object} [o.script]        传给白盒策略的脚本对象（原样进 ctx.script）
 * @param {number} [o.loopRepeat]    连续空转阈值，默认 6
 */
function runEpisode(o) {
  const adapter = o.adapter || require(o.adapterPath);
  const profile = o.profile || 'random';
  const seed = (o.seed >>> 0) || 1;
  const runId = o.runId || makeRunId(profile, seed);
  const maxSteps = o.maxSteps || 900;
  const loopRepeat = o.loopRepeat || 6;
  const hash = adapter.hash || sha1;
  const diff = adapter.diff || defaultDiff;

  const ep = adapter.createEpisode(seed, o);
  const declared = (adapter.policies && adapter.policies[profile]) || null;
  const policy = (typeof declared === 'function' ? { decide: declared } : declared) ||
    (o.policy ? (typeof o.policy === 'function' ? { decide: o.policy } : o.policy) : null) ||
    BUILTIN_POLICIES[profile];
  if (!policy || typeof policy.decide !== 'function') {
    throw new Error(`unknown profile "${profile}"：内建只有 random / explorer，其余需在适配器 policies 里提供`);
  }
  const whitebox = o.whitebox !== undefined ? !!o.whitebox : (!!policy.whitebox || profile === 'goal');

  const rng = mulberry32((seed ^ 0x9e3779b9) >>> 0);
  const ctx = {
    run: ep.run, episode: ep, seed, profile, rng, counts: {}, script: o.script || null,
    coverage: { events: new Set(), scenes: new Set() }, extras: {},
  };
  const steps = [];
  const lines = [];
  const startedAt = new Date().toISOString();
  let status = 'stuck', outcome = null, outcomeName = '', tag = '', errMsg = null, deadInfo = null;
  let endWritten = false, lastSig = null, sigRun = 0;

  const writeEnd = (line) => {
    if (endWritten) return;
    endWritten = true;
    if (o.tracePath) lines.push(Object.assign({ type: 'end' }, line));
  };

  if (o.tracePath) {
    lines.push({ type: 'run', runId, profile, seed, whitebox, layer: 'S1',
      gameHash: o.gameHash || '', startedAt, maxSteps });
  }

  try {
    let step = 0;
    for (; step <= maxSteps; step++) {
      const st = ep.status();
      if (st && st.terminal) {
        status = 'ended';
        outcome = st.outcome; outcomeName = st.outcomeName || ''; tag = st.tag || '';
        let endingText = '';
        try { endingText = (ep.observe().text || '').slice(0, 200); } catch (e) { /* 终局观察失败不影响判定 */ }
        writeEnd({ terminal: true, outcome, outcomeName, tag, steps: step, status, endingExcerpt: endingText });
        break;
      }
      const obs = ep.observe();
      if (adapter.track) {
        try { adapter.track(ep, obs, ctx); } catch (e) { /* 覆盖统计失败不打断对局 */ }
      }
      const opts = (obs.options || []).filter(x => !x.disabled);
      const popup = obs.popup !== undefined ? obs.popup : (ep.run && ep.run.popup ? ep.run.popup.type : null);

      let auto = null, candidates = null;
      if (adapter.select) {
        const sel = adapter.select(obs, { episode: ep, run: ep.run, ctx, profile, popup }) || {};
        auto = sel.auto || null;
        candidates = sel.candidates || null;
      } else {
        candidates = opts;
      }

      let chosen = null, via = 'decide';
      if (auto) { chosen = auto; via = 'auto'; }
      else if (candidates && candidates.length) chosen = policy.decide(candidates, ctx);

      if (!chosen) {
        status = 'deadEnd';
        deadInfo = { step, screen: obs.screen, popup, options: opts.map(optKey) };
        writeEnd({ terminal: false, steps: step, status, deadInfo });
        break;
      }

      const before = ep.snapshot();
      const beforeHash = hash(before);
      const textExcerpt = String(obs.text || '').replace(/\s+/g, ' ').slice(0, 80);
      let res;
      try { res = ep.act(chosen) || {}; } catch (e) { res = { ok: false, error: String(e && e.message || e) }; }
      const after = ep.snapshot();
      const afterHash = hash(after);
      const delta = res.ok ? (res.delta !== undefined ? res.delta : diff(before, after)) : null;

      const ck = optKey(chosen);
      ctx.counts[ck] = (ctx.counts[ck] || 0) + 1;
      if (o.tracePath) {
        lines.push({
          type: 'step', step, screen: obs.screen, day: obs.day, popup,
          options: (candidates || opts).slice(0, 30).map(optKey),
          chosen: { kind: chosen.kind, id: chosen.id || chosen.key || null, label: chosen.label },
          via, stateBeforeHash: beforeHash, stateAfterHash: afterHash, delta,
          textChars: String(obs.text || '').length, textExcerpt, error: res.ok ? null : (res.error || 'act failed'),
        });
      }
      steps.push({ step, screen: obs.screen, day: obs.day, choice: ck, label: chosen.label, delta,
        textChars: String(obs.text || '').length, ok: !!res.ok });
      if (!res.ok) {
        status = 'error'; errMsg = res.error || 'act failed';
        writeEnd({ terminal: false, status, error: errMsg, steps: step });
        break;
      }

      // 循环：同一 (屏/日/可选项) 且状态哈希不变，连续 loopRepeat 次
      const sig = optionsSig(obs) + '|' + afterHash;
      if (afterHash === beforeHash) {
        if (sig === lastSig) sigRun++; else { lastSig = sig; sigRun = 1; }
        if (sigRun >= loopRepeat) {
          status = 'loop';
          writeEnd({ terminal: false, status, steps: step });
          break;
        }
      } else { lastSig = null; sigRun = 0; }

      if (step === maxSteps) {
        status = 'stuck';
        writeEnd({ terminal: false, status, steps: step });
      }
    }
  } catch (e) {
    status = 'error';
    errMsg = String((e && e.stack) || e);
    writeEnd({ terminal: false, status: 'error', error: errMsg, steps: steps.length });
  }

  if (o.tracePath) {
    fs.mkdirSync(path.dirname(o.tracePath), { recursive: true });
    fs.writeFileSync(o.tracePath, lines.map(x => JSON.stringify(x)).join('\n') + '\n', 'utf8');
  }

  let endingState = null;
  if (status === 'ended') {
    const lastState = ep.snapshot();
    endingState = adapter.endingSummary ? adapter.endingSummary(lastState) : lastState;
  }
  const meanChars = steps.length ? Math.round(steps.reduce((m, s) => m + s.textChars, 0) / steps.length) : 0;
  return {
    runId, profile, seed, whitebox, layer: 'S1', tracePath: o.tracePath || null,
    terminal: { ended: status === 'ended', outcome, outcomeName, tag, steps: steps.length, status },
    errors: ((ep.errors && ep.errors.length) || 0) + (status === 'error' ? 1 : 0),
    endingState, deadInfo, errMsg,
    eventsSeen: [...ctx.coverage.events],
    scenesSeen: [...ctx.coverage.scenes],
    stepsMeta: {
      total: steps.length,
      maxTextChars: steps.reduce((m, s) => Math.max(m, s.textChars), 0),
      meanTextChars: meanChars,
      forced: steps.filter(s => s.choice.startsWith('next:') || s.choice.startsWith('close:')).length,
    },
    _steps: steps, ctx,
  };
}

/** 同种子复跑，比较步骤序列哈希（确定性自检）；不给 tracePath 不落盘 */
function determinismCheck(adapter, cases, opts = {}) {
  return (cases || [{ profile: 'random', seed: 7 }]).map(({ profile, seed }) => {
    const a = runEpisode(Object.assign({ adapter, profile, seed, runId: 'det-a' }, opts));
    const b = runEpisode(Object.assign({ adapter, profile, seed, runId: 'det-b' }, opts));
    const ha = sha1(a._steps), hb = sha1(b._steps);
    return {
      profile, seed, steps: a._steps.length,
      outcomeA: a.terminal.outcome, outcomeB: b.terminal.outcome,
      hashA: ha, hashB: hb, identical: ha === hb && a.terminal.status === b.terminal.status,
    };
  });
}

/** 一批种子跑完的轻量汇总（不含落盘策略；批量保留/覆盖统计见 examples/anfengxian/scripts/run_batch.cjs） */
function summarizeRuns(results, profile) {
  const endingCounts = {}, statusCounts = {};
  const stepList = [], fenList = [];
  let ended = 0, deadEnds = 0, errors = 0, stuck = 0, loops = 0;
  for (const r of results) {
    const st = r.terminal.status;
    statusCounts[st] = (statusCounts[st] || 0) + 1;
    if (st === 'ended') { ended++; endingCounts[r.terminal.outcome] = (endingCounts[r.terminal.outcome] || 0) + 1; stepList.push(r.terminal.steps); }
    else if (st === 'deadEnd') deadEnds++;
    else if (st === 'error') errors++;
    else if (st === 'loop') loops++;
    else if (st === 'stuck') stuck++;
    if (r.errors) errors++;
    if (r.endingState && typeof r.endingState.fen === 'number') fenList.push(r.endingState.fen);
  }
  const med = (a) => { if (!a.length) return 0; const b = a.slice().sort((x, y) => x - y); const m = b.length >> 1; return b.length % 2 ? b[m] : (b[m - 1] + b[m]) / 2; };
  return {
    profile, seeds: results.length, ended, deadEnds, errors, stuck, loops,
    endingCounts, statusCounts, steps: { median: med(stepList) },
    fen: { median: med(fenList) },
    sampleRunIds: results.slice(0, 5).map(r => r.runId),
  };
}

module.exports = {
  runEpisode, determinismCheck, summarizeRuns, makeRunId, mulberry32, sha1, defaultDiff,
  BUILTIN_POLICIES,
};
