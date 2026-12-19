// qa/sim/harness.mjs —— 文字游戏模拟器骨架（复制到项目 qa/sim/ 后改写）
// 只依赖 Node 自带模块；不 import 任何第三方库，也不重写游戏规则。
//
// 用法：
//   1) 写 adapter.mjs，实现下面 Adapter 接口（内部调用游戏自己的公开入口）。
//   2) 写 run.mjs：加载 adapter + 选策略（choose(observation, ctx)）+ 跑 runBatch。
//   3) 轨迹写到 qa/sim/runs/<runId>.jsonl；汇总数字写 qa/sim-summary.json。
//
// Adapter 接口（async 均可）：
//   reset({ seed, runId })  -> void           全新一局，固定随机/时间/存储
//   observe()               -> { screen, day, text, options: [{ id, label, enabled? }] }
//   act(optionId)           -> { ok: boolean, error?: string }
//   snapshot()              -> object|null    仅记录/证据用，不驱动黑盒策略
//   status()                -> { terminal: boolean, outcome?: string|null, failed?: boolean, reason?: string }
//   save?() / load?() / restart?()            按游戏实际机制实现
//   errors                  -> string[]       控制台/未捕获错误
//   close?()                -> void

import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

/** 32 位种子 LCG（和常见游戏内 LCG 同型）；不要用 Math.random 做模拟策略 */
export function makeRng(seed) {
  let s = (Number(seed) >>> 0) || 1;
  return () => ((s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 4294967296);
}

/** 稳定序列化（键排序），用于状态哈希与 delta */
export function stableStringify(value) {
  if (value === null || typeof value !== 'object') return JSON.stringify(value);
  if (Array.isArray(value)) return '[' + value.map(stableStringify).join(',') + ']';
  const keys = Object.keys(value).sort();
  return '{' + keys.map(k => JSON.stringify(k) + ':' + stableStringify(value[k])).join(',') + '}';
}

export function hashText(text) {
  let h = 0x811c9dc5;
  const s = String(text ?? '');
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h.toString(16).padStart(8, '0');
}

export function stateHash(snapshot) {
  return hashText(stableStringify(snapshot ?? null));
}

/** 浅层 diff：只记变化/新增/删除的顶层键；嵌套对象整体记下 */
export function shallowDelta(before, after) {
  const delta = {};
  if (!before || !after || typeof before !== 'object' || typeof after !== 'object') return delta;
  const keys = new Set([...Object.keys(before), ...Object.keys(after)]);
  for (const k of keys) {
    if (stableStringify(before[k]) !== stableStringify(after[k])) delta[k] = after[k];
  }
  return delta;
}

const DEFAULTS = { maxSteps: 600, loopRepeat: 3, excerpt: 60, maxPreviewChars: 120 };

/**
 * 跑一局：reset → observe → choose → act → status，直到 terminal / 上限 / 循环。
 * @param {object} opts
 * @param {object} opts.adapter
 * @param {{ runId: string, seed: number|string, profile: string, layer?: string, whitebox?: boolean, tracePath?: string, saveTrace?: boolean }} opts.run
 * @param {(obs: object, ctx: { step:number, rng:()=>number, history:string[], runId:string, seed:any }) => string} opts.choose
 * @param {object} [opts.opts]
 */
export async function runEpisode({ adapter, run, choose, opts = {} }) {
  const cfg = { ...DEFAULTS, ...opts };
  const rng = makeRng(run.seed);
  const runId = run.runId || `${run.profile}-${run.seed}`;
  const startedAt = new Date().toISOString();
  const records = [];
  const errors = [];
  const history = [];
  let lastSig = null;
  let streak = 0;
  let step = 0;
  let status = 'ended';
  let outcome = null;
  let lastError = null;

  const drainErrors = () => {
    if (Array.isArray(adapter.errors) && adapter.errors.length) {
      for (const e of adapter.errors.splice(0)) errors.push(String(e));
    }
  };

  records.push({
    type: 'run', runId, profile: run.profile, seed: run.seed, layer: run.layer || 'S1',
    whitebox: !!run.whitebox, gameHash: run.gameHash || null, startedAt, maxSteps: cfg.maxSteps,
  });

  try {
    await adapter.reset({ seed: run.seed, runId });
    drainErrors();

    while (true) {
      step++;
      if (step > cfg.maxSteps) { status = 'stuck'; break; }

      const obs = await adapter.observe();
      const options = (obs?.options || []).filter(o => o && o.enabled !== false);
      const optionsSig = options.map(o => `${o.id}:${o.label}`).join('|');
      const before = await adapter.snapshot();
      const beforeHash = stateHash(before);

      // 循环判定：同一 (screen, day, 状态, 选项集) 连续出现 N 次
      const sig = `${obs?.screen ?? ''}#${obs?.day ?? ''}#${beforeHash}#${optionsSig}`;
      if (sig === lastSig) streak++;
      else { lastSig = sig; streak = 1; }
      if (streak >= cfg.loopRepeat) { status = 'loop'; break; }

      if (!options.length) {
        // 先看是不是已经终局（结局页通常没有选项）
        const st0 = await adapter.status();
        if (st0?.terminal) {
          status = 'ended';
          outcome = st0.outcome ?? null;
          records.push({
            type: 'step', step, screen: obs?.screen ?? null, day: obs?.day ?? null,
            options: [], chosen: null, stateBeforeHash: beforeHash, stateAfter: null,
            delta: {}, textChars: String(obs?.text ?? '').length,
            textExcerpt: String(obs?.text ?? '').slice(0, cfg.excerpt), error: null,
          });
          break;
        }
        status = 'deadEnd';
        records.push({
          type: 'step', step, screen: obs?.screen ?? null, day: obs?.day ?? null,
          options: [], chosen: null, stateBeforeHash: beforeHash, stateAfter: beforeHash,
          delta: {}, textChars: String(obs?.text ?? '').length,
          textExcerpt: String(obs?.text ?? '').slice(0, cfg.excerpt),
          error: 'no available option',
        });
        break;
      }

      const chosen = choose({
        ...obs,
        options: options.map(o => ({ id: o.id, label: o.label, group: o.group })),
      }, { step, rng, history, runId, seed: run.seed });
      if (!options.some(o => o.id === chosen)) {
        lastError = `policy chose unavailable option: ${chosen}`;
        status = 'error';
        break;
      }

      const actResult = await adapter.act(chosen);
      drainErrors();
      if (actResult && actResult.ok === false) {
        lastError = actResult.error || `act(${chosen}) failed`;
      }

      const after = await adapter.snapshot();
      const afterHash = stateHash(after);
      history.push(String(chosen));
      records.push({
        type: 'step', step, screen: obs?.screen ?? null, day: obs?.day ?? null,
        options: options.map(o => ({ id: o.id, label: o.label })),
        chosen, stateBeforeHash: beforeHash, stateAfter: afterHash,
        delta: shallowDelta(before, after),
        textChars: String(obs?.text ?? '').length,
        textExcerpt: String(obs?.text ?? '').slice(0, cfg.excerpt),
        error: actResult && actResult.ok === false ? lastError : null,
      });

      if (lastError) { status = 'error'; break; }

      const st = await adapter.status();
      if (st?.terminal) {
        status = 'ended';
        outcome = st.outcome ?? null;
        break;
      }
    }
  } catch (e) {
    status = 'error';
    lastError = e && e.stack ? e.stack.split('\n')[0] : String(e);
    drainErrors();
  } finally {
    try { if (adapter.close) await adapter.close(); } catch { /* ignore */ }
  }

  records.push({ type: 'end', terminal: status === 'ended', outcome, status, steps: step, errors, error: lastError, endedAt: new Date().toISOString() });

  let tracePath = run.tracePath || null;
  if (run.saveTrace !== false) {
    tracePath = tracePath || `qa/sim/runs/${runId}.jsonl`;
    fs.mkdirSync(path.dirname(tracePath), { recursive: true });
    fs.writeFileSync(tracePath, records.map(r => JSON.stringify(r)).join('\n') + '\n', 'utf8');
  }

  return {
    runId, profile: run.profile, seed: run.seed, layer: run.layer || 'S1', whitebox: !!run.whitebox,
    terminal: { ended: status === 'ended', outcome, steps: step, status },
    errors: errors.length, error: lastError, tracePath, records,
  };
}

/** 把 runId 写成固定可复现格式：<profile>-<seed>，避免带时间戳破坏复现 */
export function makeRunId(profile, seed) {
  return `${profile}-${String(seed).padStart(4, '0')}`;
}

/**
 * 批量跑：seeds 数组 × 一个策略工厂。
 * @param {object} args
 * @param {() => object} args.makeAdapter  每次返回新 adapter（或复用但 reset 干净）
 * @param {string} args.profile
 * @param {Array<number|string>} args.seeds
 * @param {(rng: ()=>number) => Function} args.makePolicy  return choose(obs, ctx)
 * @param {object} [args.runMeta]  例如 { layer:'S1', gameHash, whitebox }
 * @param {object} [args.opts]
 */
export async function runBatch({ makeAdapter, profile, seeds, makePolicy, runMeta = {}, opts = {} }) {
  const results = [];
  for (const seed of seeds) {
    const rng = makeRng(seed);
    const adapter = await makeAdapter(seed);
    const runId = makeRunId(profile, seed);
    const res = await runEpisode({
      adapter,
      run: { runId, seed, profile, ...runMeta },
      choose: makePolicy(rng),
      opts,
    });
    results.push(res);
    console.log(`${res.terminal.status.padEnd(7)} ${runId} → ${res.terminal.outcome ?? '-'} (${res.terminal.steps} 步, ${res.errors} err)`);
  }
  return summarizeBatch(results, profile);
}

/** 汇总：数字直接可填进 qa/sim-evidence.json 与报告 2.2 表 */
export function summarizeBatch(results, profile) {
  const endingCounts = {};
  let ended = 0, deadEnds = 0, errors = 0, stuck = 0, stepsSum = 0;
  for (const r of results) {
    const st = r.terminal.status;
    stepsSum += r.terminal.steps || 0;
    if (st === 'ended') {
      ended++;
      const key = r.terminal.outcome ?? 'unknown';
      endingCounts[key] = (endingCounts[key] || 0) + 1;
    } else if (st === 'deadEnd') deadEnds++;
    else if (st === 'error') errors++;
    else if (st === 'stuck' || st === 'loop') stuck++;
    if (r.errors) errors++;
  }
  return {
    id: profile, seeds: results.length, ended, deadEnds, errors, stuck,
    endingCounts,
    sampleRunIds: results.slice(0, 5).map(r => r.runId),
    avgSteps: results.length ? +(stepsSum / results.length).toFixed(1) : 0,
  };
}

/** 证据字符串：可放进 findings[].evidence[].runId 对应的轨迹 */
export function sha256File(file) {
  return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
}

// ---------------------------------------------------------------------------
// 示例策略：随机乱点。其它策略（explorer / goal / steady / gambler / adversary）
// 按 references/simulator-method.md §4 自己写；白盒策略记得在 runMeta 里标 whitebox:true。
// ---------------------------------------------------------------------------
export function randomPolicy(rng) {
  return (obs) => {
    const opts = obs.options.filter(o => o.enabled !== false);
    return opts[Math.floor(rng() * opts.length)].id;
  };
}
