#!/usr/bin/env node
/* S1 模拟运行库：适配器 + 策略画像 + 轨迹记录 */
'use strict';
const fs = require('fs');
const path = require('path');
const AD = require('./adapter.cjs');
const { createEpisode, mulberry32, stateHash, snapshot, A, S, E, U } = AD;

const PLACE_OF = {
  levy: 'village', farm: 'village', relief: 'granary', granary: 'granary', buy: 'market', loan: 'market',
  seize: 'house', seize_grain: 'house', pray: 'temple', coffin: 'yizhuang', visit: 'gentry', survey: 'prefecture'
};

function nowIso() { return new Date().toISOString(); }

function sigOf(obs) {
  return obs.screen + '|' + obs.day + '|' + obs.options.filter(o => !o.disabled).map(o => o.kind + ':' + (o.id || o.key || o.label)).join(',');
}

function deltaFromLabel(label) {
  /* 从可见文案里的「民心 +4」「银 −10」「粮 −30」「官声 +3」读预览（只读玩家看得到的） */
  const out = { minxin: 0, guansheng: 0, grain: 0, silver: 0 };
  const map = { 民心: 'minxin', 官声: 'guansheng', 粮: 'grain', 银: 'silver' };
  const re = /(民心|官声|粮|银)\s*([+−\-])\s*(\d+)/g;
  let m;
  while ((m = re.exec(label))) out[map[m[1]]] += (m[2] === '+' ? 1 : -1) * Number(m[3]);
  return out;
}

const STEADY_ORDER = ['赈济', '劝农', '施棺', '祭城隍', '请客捐粮', '收状纸', '请立牌坊', '查牢房', '报灾', '升堂', '换差役', '拜见', '拜会', '请勘灾', '催征', '借贷', '买粮', '收回', '收起', '坐衙'];
const GAMBLER_ORDER = ['升堂', '借贷', '催征', '请勘灾', '抄没', '夺仓', '拜会', '买粮', '收状纸', '请客捐粮', '查牢房', '请立牌坊', '换差役', '报灾', '赈济', '劝农', '施棺', '祭城隍'];

function scoreSteady(opt) {
  const label = opt.label || '';
  const d = deltaFromLabel(label);
  let s = 0;
  for (let i = 0; i < STEADY_ORDER.length; i++) {
    if (label.indexOf(STEADY_ORDER[i]) >= 0) { s += (STEADY_ORDER.length - i) * 2; break; }
  }
  s += d.minxin * 1.2 + d.grain * 0.6 + d.guansheng * 0.4 + d.silver * 0.05;
  if (/粮\s*[−\-]\s*\d+/.test(label) && !/\+/.test(label)) s -= 4 * (d.grain < 0 ? 1 : 0) - d.grain * 0.4 - 4;
  return s;
}

function scoreGambler(opt) {
  const label = opt.label || '';
  let s = 0;
  for (let i = 0; i < GAMBLER_ORDER.length; i++) {
    if (label.indexOf(GAMBLER_ORDER[i]) >= 0) { s += (GAMBLER_ORDER.length - i) * 2; break; }
  }
  const d = deltaFromLabel(label);
  s += Math.abs(d.minxin) + Math.abs(d.silver) * 0.5 + Math.abs(d.grain) * 0.3;
  return s;
}

function pickByOrder(opts, order) {
  let best = opts[0], bs = -Infinity;
  for (const o of opts) {
    const label = o.label || '';
    let s = 0;
    for (let i = 0; i < order.length; i++) if (label.indexOf(order[i]) >= 0) { s = order.length - i; break; }
    s = s * 10 + (deltaFromLabel(label).minxin || 0);
    if (s > bs) { bs = s; best = o; }
  }
  return best;
}

/** 目标派脚本：scenePref 按选项 id；actionPlan 来自 reach.js 的 _log（白盒） */
function makeGoalScript(routeName, route) {
  const R = require(path.join(__dirname, '..', '..', 'game', 'tools', 'reach.js'));
  const res = R.runRoute(routeName);
  const plan = String(res.best._log || '').trim().split(/\s+/).filter(Boolean);
  route = res.route;
  const baseQuota = A.CONFIG.baseQuota;
  const floor = route.floor || 0;
  const score = (st) => {
    const q = E.quota(st);
    const quotaTerm = route.noQuota ? 0 : 0.8 * Math.max(0, baseQuota - q);
    const gateTerm = route.gate ? route.gate(st) : 0;
    return st.grain + 60 * Math.min(st.minxin, floor) + 0.9 * st.silver + quotaTerm + gateTerm;
  };
  return {
    name: routeName,
    label: route.label,
    expect: route.expect,
    pref: route.pref || {},
    plan,
    route,
    score,
    res: { summary: res.summary, hit: res.hit, total: res.total, dist: res.dist }
  };
}

function chooseDecision(profile, candidates, ctx) {
  const { run, obs, rng, counts, script } = ctx;
  if (!candidates.length) return null;
  const r = (arr) => arr[Math.floor(rng() * arr.length) % arr.length];
  if (profile === 'random') return r(candidates);
  if (profile === 'explorer') {
    if (rng() < 0.12) return r(candidates);
    let best = [], bc = Infinity;
    for (const o of candidates) {
      const k = o.kind + ':' + (o.id || o.key || o.label);
      const c = counts[k] || 0;
      if (c < bc) { bc = c; best = [o]; } else if (c === bc) best.push(o);
    }
    return r(best);
  }
  if (profile === 'steady') {
    let best = candidates[0], bs = -Infinity;
    for (const o of candidates) { const s = scoreSteady(o); if (s > bs) { bs = s; best = o; } }
    return best;
  }
  if (profile === 'gambler') {
    let best = candidates[0], bs = -Infinity;
    for (const o of candidates) { const s = scoreGambler(o); if (s > bs) { bs = s; best = o; } }
    return best;
  }
  if (profile === 'goal') {
    const sc = script;
    // 衙内短弹窗：确认办理（不点收起）
    const conf = candidates.find(o => o.kind === 'confirm');
    if (conf) { ctx.pendingGoal = conf.id; return conf; }
    const clone = (x) => JSON.parse(JSON.stringify(x));
    const evalState = (fn) => { try { const t = fn(clone(run.state)); return sc.score(t); } catch (e) { return -1e12; } };
    // 升堂：按当前案子的各判法试算，取路线分最高
    if (candidates.some(o => o.kind === 'judge')) {
      const raw = S.actionRaw ? S.actionRaw('judge') : A.ACTIONS.find(x => x.id === 'judge');
      let best = null, bs = -Infinity;
      for (const o of candidates.filter(x => x.kind === 'judge')) {
        let s = -1e12;
        try { s = evalState(st => E.doAction(st, raw, { caseId: run.popup.caseId, choiceId: o.id })); } catch (e) {}
        if (s > bs) { bs = s; best = o; }
      }
      return best || candidates.find(o => o.kind === 'judge') || candidates[0];
    }
    // 随机事：按路线分试算每个选项
    if (candidates[0].kind === 'auto' || candidates[0].kind === 'evchoice') {
      const evId = candidates[0].kind === 'auto' ? run.popup.eventId : (run.event && run.event.id);
      const ev = A.EVENTS.find(x => x.id === evId);
      let best = candidates[0], bs = -Infinity;
      for (const o of candidates) {
        let s = -1e12;
        if (ev) {
          const ch = (ev.choices || []).find(c => c.id === o.id);
          if (ch) s = evalState(st => E.applyEvent(st, ev, ch));
        }
        if (s > bs) { bs = s; best = o; }
      }
      return best;
    }
    // 日常主盘 / 地点卡：对当前可办行动逐个试算，选路线分最高的
    if (candidates.some(o => o.kind === 'place' || o.kind === 'action')) {
      const bd = S.dailyBoard(run);
      const avail = [];
      (bd.places || []).forEach(p => (p.actions || []).forEach(a => avail.push({ id: a.id, place: p.key })));
      (bd.routine || []).forEach(a => avail.push({ id: a.id, place: null }));
      if (run.popup && run.popup.type === 'place') {
        // 已经在某处卡内：优先执行挂起的计划，否则在该卡行动里选最优
        if (ctx.pendingGoal) {
          const hit = candidates.find(o => o.kind === 'action' && o.id === ctx.pendingGoal);
          if (hit) { ctx.pendingGoal = null; return hit; }
        }
        const acts = candidates.filter(o => o.kind === 'action');
        let best = null, bs = -Infinity;
        for (const o of acts) {
          const raw = S.actionRaw(o.id) || A.ACTIONS.find(x => x.id === o.id);
          let s = -1e12;
          if (raw) s = evalState(st => E.doAction(st, raw));
          if (s > bs) { bs = s; best = o; }
        }
        if (best) { ctx.pendingGoal = null; return best; }
        return candidates.find(o => o.kind === 'close') || candidates[0];
      }
      // 主盘：为每个可办行动打分
      let bestAct = null, bs = -Infinity;
      for (const a of avail) {
        const raw = S.actionRaw(a.id) || A.ACTIONS.find(x => x.id === a.id);
        let s = -1e12;
        if (raw) {
          if (raw.id === 'judge') s = evalState(st => { const jc = E.pickJudgeCase(st); const ch = (A.JUDGE_CASES.find(c => c.id === jc.id).choices || []).find(c => c.id === 'strict') || jc.choices[0]; return E.doAction(st, raw, { caseId: jc.id, choiceId: ch.id }); });
          else s = evalState(st => E.doAction(st, raw));
        }
        if (s > bs) { bs = s; bestAct = a; }
      }
      if (bestAct) {
        if (bestAct.place) {
          ctx.pendingGoal = bestAct.id;
          const tile = candidates.find(o => o.kind === 'place' && o.key === bestAct.place);
          if (tile) return tile;
        } else {
          ctx.pendingGoal = null;
          const direct = candidates.find(o => o.kind === 'action' && o.id === bestAct.id);
          if (direct) { ctx.pendingGoal = bestAct.id; return direct; }
        }
      }
      return candidates.find(o => o.kind === 'place' || o.kind === 'action') || candidates[0];
    }
    // 场景 / 问题选项：按 route.pref
    const idOf = o => o.id || '';
    const sceneTargets = sc.pref[run.sceneId] || [];
    if (['choice', 'r4c', 'r10c'].includes(candidates[0].kind)) {
      for (const p of sceneTargets) {
        const hit = candidates.find(o => o.id === p);
        if (hit) return hit;
      }
      // 保底：优先不含明显自伤的选项
      return candidates[0];
    }
    // 日常：按 reach 的 _log 顺序
    if (candidates[0].kind === 'action' || candidates[0].kind === 'confirm' || candidates[0].kind === 'place') {
      const plan = sc.plan;
      const idx = ctx.goalActionIdx || 0;
      const planned = plan[idx] || null;
      if (candidates[0].kind === 'confirm') {
        const c = candidates.find(o => o.kind === 'confirm' && (!ctx.pendingGoal || o.id === ctx.pendingGoal)) || candidates.find(o => o.kind === 'confirm');
        return c || candidates[0];
      }
      if (candidates.some(o => o.kind === 'action')) {
        // 地点卡里：找计划行动
        if (ctx.pendingGoal) {
          const hit = candidates.find(o => o.kind === 'action' && o.id === ctx.pendingGoal);
          if (hit) return hit;
        }
        if (planned) {
          const hit = candidates.find(o => o.kind === 'action' && o.id === planned);
          if (hit) { ctx.pendingGoal = planned; return hit; }
        }
        // 计划行动不在，按稳健偏好挑一个可办的（排除取消）
        const acts = candidates.filter(o => o.kind === 'action');
        if (acts.length) return acts.sort((a, b) => scoreSteady(b) - scoreSteady(a))[0];
        return candidates.find(o => o.kind === 'close') || candidates[0];
      }
      // 主盘：地点卡 or 直属日常
      const opts = candidates.filter(o => o.kind === 'place' || o.kind === 'action');
      if (planned) {
        const direct = opts.find(o => o.kind === 'action' && o.id === planned);
        if (direct) { ctx.pendingGoal = planned; return direct; }
        const placeKey = PLACE_OF[planned];
        const tile = placeKey && opts.find(o => o.kind === 'place' && o.key === placeKey);
        if (tile) {
          // 只在该地点卡当前真的含这个行动时才点开
          const bd = S.dailyBoard(run);
          const p = (bd.places || []).find(x => x.key === placeKey);
          if (p && (p.actions || []).some(a => a.id === planned)) { ctx.pendingGoal = planned; return tile; }
        }
      }
      // 计划不可用：稳健兜底，直接按当前主盘可用行动挑
      const bd = S.dailyBoard(run);
      const available = [];
      (bd.places || []).forEach(p => (p.actions || []).forEach(a => {
        const key = 'place:' + p.key;
        available.push({ kind: 'place', key: p.key, id: a.id, label: p.name + ' ' + S.shortName(a), via: key });
      }));
      (bd.routine || []).forEach(a => available.push({ kind: 'action', id: a.id, label: S.shortName(a) + ' ' + a.name }));
      if (available.length) {
        available.sort((a, b) => scoreSteady(b) - scoreSteady(a));
        const pick = available[0];
        if (pick.kind === 'place') { ctx.pendingGoal = pick.id; return opts.find(o => o.kind === 'place' && o.key === pick.key) || opts[0]; }
        ctx.pendingGoal = pick.id;
        return opts.find(o => o.kind === 'action' && o.id === pick.id) || opts[0];
      }
      return opts[0];
    }
    // 事件 / 升堂 / 其他弹窗：偏稳健
    let best = candidates[0], bs = -Infinity;
    for (const o of candidates) { const s = scoreSteady(o); if (s > bs) { bs = s; best = o; } }
    return best;
  }
  return candidates[0];
}

/**
 * 跑一局
 * @param {object} o {profile, seed, runId, maxSteps, script, tracePath, keepStepText}
 */
function runEpisode(o) {
  const profile = o.profile || 'random';
  const seed = (o.seed >>> 0) || 1;
  const runId = o.runId || `${profile}-${String(seed).padStart(4, '0')}`;
  const maxSteps = o.maxSteps || 900;
  const ep = createEpisode(seed);
  const run = ep.run;
  const rng = mulberry32((seed ^ 0x9e3779b9) >>> 0);
  const ctx = { run, rng, counts: {}, goalActionIdx: 0, pendingGoal: null, script: o.script || null, scenes: new Set(), visited: new Set() };
  const steps = [];
  let lastSig = null, sigRun = 0, noProgressSig = null, noProgressRun = 0;
  let status = 'stuck', outcome = null, outcomeName = '', tag = '', errMsg = null, deadInfo = null;
  let lastHash = stateHash(run.state);
  let sameStateRun = 0;
  const startedAt = nowIso();
  let traceLines = [];
  if (o.tracePath) traceLines.push({ type: 'run', runId, profile, seed, whitebox: profile === 'goal', layer: 'S1', gameHash: o.gameHash || '', startedAt, maxSteps });

  try {
    let step = 0;
    for (; step <= maxSteps; step++) {
      const st = ep.status();
      if (st.terminal) {
        status = 'ended'; outcome = st.outcome; outcomeName = st.outcomeName; tag = st.tag;
        // 终局记一行（结局页可见文本）
        const obsEnd = ep.observe();
        if (o.tracePath) traceLines.push({ type: 'end', terminal: true, outcome, outcomeName, tag, steps: step, status, endingExcerpt: obsEnd.text.slice(0, 200) });
        break;
      }
      const obs = ep.observe();
      if (run.phase === 'scene' && run.sceneId) ctx.scenes.add(run.sceneId);
      (run.state.seenEvents || []).forEach(x => ctx.visited.add(x));
      const opts = obs.options.filter(x => !x.disabled);
      const popup = run.popup ? run.popup.type : null;
      let candidates = null, auto = null, stage = obs.screen;
      // 弹窗优先：popup 覆盖在阶段界面之上
      if (popup === 'auto') {
        if (run.popup.done) auto = opts.find(x => x.kind === 'close') || null;
        else candidates = opts.filter(x => x.kind === 'auto');
      } else if (popup === 'result' || popup === 'note' || popup === 'intro') {
        auto = opts.find(x => x.kind === 'close') || opts.find(x => x.kind === 'next') || null;
      } else if (popup === 'judge') {
        const jn = opts.filter(x => x.kind === 'judge');
        candidates = profile === 'random' ? opts.filter(x => x.kind === 'judge' || x.kind === 'close') : (jn.length ? jn : opts);
        if (profile === 'goal') candidates = opts.filter(x => x.kind === 'judge' || x.kind === 'close');
      } else if (popup === 'brief') {
        const cf = opts.find(x => x.kind === 'confirm');
        if (profile === 'random') candidates = opts.filter(x => x.kind === 'confirm' || x.kind === 'close');
        else auto = cf || opts.find(x => x.kind === 'close') || null;
      } else if (popup === 'place') {
        const acts = opts.filter(x => x.kind === 'action');
        if (profile === 'random') candidates = opts.filter(x => x.kind === 'action' || x.kind === 'close');
        else if (profile === 'goal') candidates = opts.filter(x => x.kind === 'action' || x.kind === 'close');
        else candidates = acts.length ? acts : opts;
      } else if (popup) {
        auto = opts.find(x => x.kind === 'close') || opts.find(x => x.kind === 'next') || null;
      } else if (obs.screen === 'echo') {
        auto = opts.find(x => x.kind === 'next') || null;
      } else if (obs.screen === 'night') {
        const evc = opts.filter(x => x.kind === 'evchoice');
        if (evc.length) candidates = evc; else auto = opts.find(x => x.kind === 'next') || null;
      } else if (obs.screen === 'night-event') {
        const evc = opts.filter(x => x.kind === 'evchoice');
        if (evc.length) candidates = evc; else auto = opts.find(x => x.kind === 'next' || x.kind === 'close') || null;
      } else if (obs.screen.startsWith('scene')) {
        candidates = opts.filter(x => ['choice', 'r4c', 'r10c'].includes(x.kind));
      } else if (obs.screen === 'daily-board') {
        candidates = opts.filter(x => x.kind === 'place' || x.kind === 'action');
      }

      let chosen = null, via = auto ? 'auto' : 'decide';
      if (auto) chosen = auto;
      else if (candidates && candidates.length) chosen = chooseDecision(profile, candidates, ctx);
      if (!chosen) {
        status = 'deadEnd'; deadInfo = { step, screen: obs.screen, popup, options: opts.map(x => x.kind + ':' + (x.id || x.key || x.label)) };
        if (o.tracePath) traceLines.push({ type: 'end', terminal: false, steps: step, status, deadInfo });
        break;
      }
      // 记录
      const before = snapshot(run.state);
      const beforeHash = stateHash(before);
      const textExcerpt = obs.text.replace(/\s+/g, ' ').slice(0, 80);
      const res = ep.act(chosen);
      const after = snapshot(run.state);
      const afterHash = stateHash(after);
      const delta = res.ok ? res.delta : null;
      // 目标派：计划推进计数
      if (profile === 'goal' && res.ok) {
        if (chosen.kind === 'action' && chosen.id === ctx.pendingGoal) { ctx.goalActionIdx++; ctx.pendingGoal = null; }
        else if (chosen.kind === 'confirm' && chosen.id === ctx.pendingGoal) { ctx.goalActionIdx++; ctx.pendingGoal = null; }
      }
      // explorer 计数
      const ck = chosen.kind + ':' + (chosen.id || chosen.key || chosen.label);
      ctx.counts[ck] = (ctx.counts[ck] || 0) + 1;
      if (o.tracePath) {
        traceLines.push({
          type: 'step', step, screen: obs.screen, day: obs.day, popup, options: (candidates || opts).slice(0, 30).map(x => x.kind + ':' + (x.id || x.key || x.label)),
          chosen: { kind: chosen.kind, id: chosen.id || chosen.key || null, label: chosen.label }, via,
          stateBeforeHash: beforeHash, stateAfterHash: afterHash, delta,
          textChars: obs.text.length, textExcerpt, error: res.ok ? null : res.error
        });
      }
      steps.push({ step, screen: obs.screen, day: obs.day, choice: ck, label: chosen.label, delta, textChars: obs.text.length, ok: res.ok });
      if (!res.ok) { status = 'error'; errMsg = res.error; if (o.tracePath) traceLines.push({ type: 'end', terminal: false, status, error: res.error, steps: step }); break; }
      // 循环检测：同一状态 + 同一选项集合「连续」重复（防来回点地点/收起被误判）
      const sig = sigOf(obs) + '|' + afterHash;
      if (afterHash === beforeHash) {
        if (sig === lastSig) sigRun++; else { lastSig = sig; sigRun = 1; }
        if (sigRun >= 6) { status = 'loop'; if (o.tracePath) traceLines.push({ type: 'end', terminal: false, status, steps: step }); break; }
      } else { lastSig = null; sigRun = 0; sameStateRun = 0; }
      if (step === maxSteps) {
        status = 'stuck';
        if (o.tracePath) traceLines.push({ type: 'end', terminal: false, status, steps: step });
      }
    }
    if (steps.length && status === 'stuck' && steps[steps.length - 1].step < maxSteps) { /* noop */ }
  } catch (e) {
    status = 'error'; errMsg = String(e && e.stack || e);
    if (o.tracePath) traceLines.push({ type: 'end', terminal: false, status: 'error', error: errMsg, steps: steps.length });
  }

  if (o.tracePath) {
    fs.mkdirSync(path.dirname(o.tracePath), { recursive: true });
    fs.writeFileSync(o.tracePath, traceLines.map(x => JSON.stringify(x)).join('\n') + '\n', 'utf8');
  }
  const lastState = run.state;
  return {
    runId, profile, seed, whitebox: profile === 'goal', layer: 'S1', tracePath: o.tracePath || null,
    terminal: { ended: status === 'ended', outcome, outcomeName, tag, steps: steps.length, status },
    errors: ep.errors.length + (status === 'error' ? 1 : 0),
    endingState: status === 'ended' ? { day: lastState.day, silver: lastState.silver, grain: lastState.grain, minxin: lastState.minxin, guansheng: lastState.guansheng, ziwu: lastState.ziwu, ruwang: lastState.ruwang, flags: lastState.flags.slice(), quota: E.quota(lastState), fen: E.fen(lastState), shipped: E.shipped(lastState) } : null,
    deadInfo, errMsg, eventsSeen: (run.state.seenEvents || []).slice(), scenesSeen: [...ctx.scenes],
    stepsMeta: { total: steps.length, maxTextChars: steps.reduce((m, s) => Math.max(m, s.textChars), 0), meanTextChars: steps.length ? Math.round(steps.reduce((m, s) => m + s.textChars, 0) / steps.length) : 0, forced: steps.filter(s => s.choice.startsWith('next:') || s.choice.startsWith('close:')).length },
    _steps: steps,
    ctx,
  };
}

/** 快速给一批种子，只保留聚合 & 指定要留档的 run */
function runBatch(profile, seeds, opts = {}) {
  const out = [];
  const keep = opts.keep || 0;
  const keepSet = new Set(opts.keepSeeds || []);
  const runsDir = opts.runsDir || '';
  let kept = 0;
  for (const seed of seeds) {
    const keepThis = keepSet.has(seed) || (kept < keep && keep) || false;
    const runId = `${profile}-${String(seed).padStart(4, '0')}`;
    const tracePath = keepThis && runsDir ? path.join(runsDir, runId + '.jsonl') : undefined;
    const r = runEpisode({ profile, seed, runId, script: opts.script, tracePath, maxSteps: opts.maxSteps, gameHash: opts.gameHash });
    if (keepThis) kept++;
    if (opts.keepDetails) out.push(r);
    else out.push({ runId: r.runId, seed: r.seed, terminal: r.terminal, errors: r.errors, endingState: r.endingState, tracePath: r.tracePath, stepsMeta: r.stepsMeta, deadInfo: r.deadInfo, errMsg: r.errMsg });
  }
  return out;
}

module.exports = { runEpisode, runBatch, makeGoalScript, PLACE_OF, deltaFromLabel, scoreSteady, scoreGambler };
