#!/usr/bin/env node
/* S1 状态机适配器（《三十日知县》）
 * 只做驱动 / 观察 / 记录：render(run) 是游戏自己的界面输出，act 调用游戏导出的公开函数；
 * 不复制任何规则、不直接改 run.state（边界注入用例除外，单独标 injection）。
 */
'use strict';
const crypto = require('crypto');
const path = require('path');
const GAME_DIR = path.join(__dirname, '..', '..', 'game');

const A = require(path.join(GAME_DIR, 'data.js'));
const S = require(path.join(GAME_DIR, 'game.js'));
const E = A.engine, U = A.util;

const ACT_ATTRS = ['choice', 'r4c', 'r10c', 'auto', 'evchoice', 'beat', 'judge', 'confirm', 'place', 'place-note', 'action', 'done', 'popup', 'next', 'ending', 'restart', 'home', 'chapter-dismiss'];
const INFO_ATTRS = new Set(['stat-tip', 'save-open', 'gallery-open', 'bonds-open', 'cred-copy']);

function decode(s) {
  return String(s == null ? '' : s)
    .replace(/<br\s*\/?>/gi, '\n')
    .replace(/<\/(p|div|h\d|li|section|header)>/gi, '\n')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&nbsp;/g, ' ')
    .replace(/[ \t]+/g, ' ').replace(/\n\s*\n+/g, '\n').trim();
}

function parseButtons(html) {
  const out = [];
  const re = /<button\b([^>]*)>([\s\S]*?)<\/button>/g;
  let m;
  while ((m = re.exec(html))) {
    const attrs = m[1], inner = m[2];
    const data = {};
    const dre = /\bdata-([a-z0-9-]+)="([^"]*)"/g;
    let d;
    while ((d = dre.exec(attrs))) data[d[1]] = d[2];
    let kind = null, id = null, key = null, q = null;
    if ('choice' in data) { kind = 'choice'; id = data.choice; }
    else if ('r4c' in data) { kind = 'r4c'; id = data.r4c; q = data.r4q; }
    else if ('r10c' in data) { kind = 'r10c'; id = data.r10c; q = data.r10q; }
    else if ('auto' in data) { kind = 'auto'; id = data.auto; }
    else if ('evchoice' in data) { kind = 'evchoice'; id = data.evchoice; }
    else if ('beat' in data) { kind = 'beat'; id = data.beat; }
    else if ('judge' in data) { kind = 'judge'; id = data.judge; }
    else if ('confirm' in data) { kind = 'confirm'; id = data.confirm; }
    else if ('place' in data) { kind = 'place'; key = data.place; }
    else if ('place-note' in data) { kind = 'placeNote'; key = data['place-note']; }
    else if ('action' in data) { kind = 'action'; id = data.action; }
    else if ('done' in data) { kind = 'done'; id = data.done; }
    else if ('popup' in data) { kind = 'close'; }
    else if ('next' in data) { kind = 'next'; id = data.next; }
    else if ('ending' in data) { kind = 'ending'; id = data.ending; }
    else if ('restart' in data) { kind = 'restart'; }
    else if ('home' in data) { kind = 'home'; id = data.home; }
    else if ('chapter-dismiss' in data) { kind = 'chapter'; }
    else continue;
    const label = decode(inner).replace(/\n/g, ' ');
    out.push({ kind, id, key, q, label, disabled: /\bdisabled\b/.test(attrs) });
  }
  return out;
}

/* 行动点 / 地点卡 / 弹窗的语义由 run.phase + run.popup 决定，选项列表全部来自 render(run) */
function classifyScreen(run) {
  if (run.phase === 'ending') return 'ending';
  if (run.phase === 'night') return run.event ? 'night-event' : 'night';
  if (run.phase === 'scene') {
    if (run.sceneId === 'R4' || run.sceneId === 'R10') return 'scene-' + run.sceneId;
    return run.sceneSub ? 'scene-sub' : 'scene';
  }
  if (run.phase === 'echo') return 'echo';
  if (run.phase === 'daily') {
    if (run.popup) return 'popup-' + run.popup.type;
    return 'daily-board';
  }
  return run.phase;
}

function stateHash(state) {
  return crypto.createHash('sha1').update(JSON.stringify(state)).digest('hex').slice(0, 12);
}

function snapshot(state) { return JSON.parse(JSON.stringify(state)); }

function stateDelta(before, after) {
  const keys = ['day', 'silver', 'grain', 'minxin', 'guansheng', 'ziwu', 'ruwang', 'zhangjin', 'yun'];
  const d = {};
  keys.forEach(k => { if ((before[k] || 0) !== (after[k] || 0)) d[k] = (after[k] || 0) - (before[k] || 0); });
  const bf = new Set(before.flags || []), af = new Set(after.flags || []);
  const added = [...af].filter(x => !bf.has(x));
  const removed = [...bf].filter(x => !af.has(x));
  if (added.length) d.flagsAdded = added;
  if (removed.length) d.flagsRemoved = removed;
  return d;
}

/** 用 ep 对象封装一局；seed 注入 run.seed / run.rngState，所有随机都由它推出 */
function createEpisode(seed) {
  const run = S.createRun();
  run.seed = (seed >>> 0);
  run.rngState = (seed >>> 0);
  S.normalizeRun(run);
  const errors = [];
  return {
    run,
    seed: (seed >>> 0),
    reset(s) { /* 一局一实例，无需重置 */ },
    observe() {
      const html = S.render(run);
      const options = parseButtons(html);
      const text = decode(html);
      return { screen: classifyScreen(run), day: run.state.day, text, options, popup: run.popup ? run.popup.type : null, html };
    },
    act(opt) {
      const before = snapshot(run.state);
      try {
        switch (opt.kind) {
          case 'choice': S.pickScene(run, opt.id); break;
          case 'r4c': S.pickR4(run, opt.q, opt.id); break;
          case 'r10c': S.pickR10(run, opt.q, opt.id); break;
          case 'auto': S.autoChoose(run, opt.id); break;
          case 'evchoice': S.nightChoose(run, opt.id); break;
          case 'beat': S.chooseBeat(run, opt.id); break;
          case 'judge': S.judgeChoose(run, opt.id); break;
          case 'confirm': S.confirmAction(run, opt.id); break;
          case 'place': S.openPlace(run, opt.key); break;
          case 'placeNote': S.openPlaceNote(run, opt.key); break;
          case 'action': S.pickDailyAction(run, opt.id); break;
          case 'done': S.openRoutineNote(run, opt.id); break;
          case 'close': S.closePopup(run); break;
          case 'next': if (opt.id === 'advance') S.advance(run); else if (opt.id === 'nightDone') S.nightDone(run); else throw new Error('unknown next ' + opt.id); break;
          case 'ending': S.setEndingPage(run, opt.id); break;
          case 'restart': { const home = S.restartToHome(); return { ok: true, home: true }; }
          default: throw new Error('unknown kind ' + opt.kind);
        }
        return { ok: true, delta: stateDelta(before, run.state), beforeHash: stateHash(before), afterHash: stateHash(run.state) };
      } catch (e) {
        errors.push(String(e && e.stack || e));
        return { ok: false, error: String(e && e.message || e) };
      }
    },
    snapshot() { return snapshot(run.state); },
    status() {
      if (run.phase === 'ending') {
        const e = run.ending || S.makeEnding(run.state);
        return { terminal: true, outcome: String(e.id), outcomeName: e.name || '', tag: e.tag || '', index: e.index || '' };
      }
      return { terminal: false };
    },
    errors,
  };
}

/** 给一局生成可复现的决策随机（不碰游戏自己的随机源） */
function mulberry32(a) {
  return function () {
    let t = (a = (a + 0x6D2B79F5) >>> 0);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

module.exports = { createEpisode, parseButtons, classifyScreen, stateHash, stateDelta, snapshot, mulberry32, A, S, E, U };
