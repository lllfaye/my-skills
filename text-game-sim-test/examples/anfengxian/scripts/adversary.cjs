/* 对抗与边界检查（S1，直驱 game.js 公开 API，每项独立 storage 与种子）
 * 输出：qa/sim/adversary.json + qa/sim/runs/adversary.jsonl
 * 用法：node qa/sim/adversary.cjs
 */
'use strict';
const fs = require('fs');
const path = require('path');
const ROOT = path.resolve(__dirname, '..', '..');
const GAME = path.join(ROOT, 'game');
const A = require(path.join(GAME, 'data.js'));
const S = require(path.join(GAME, 'game.js'));

function memStorage() {
  const m = new Map();
  return {
    getItem(k) { return m.has(k) ? m.get(k) : null; },
    setItem(k, v) { m.set(k, String(v)); },
    removeItem(k) { m.delete(k); },
    _dump() { return Array.from(m.entries()); },
  };
}
function hash(x) {
  const crypto = require('crypto');
  return crypto.createHash('sha1').update(JSON.stringify(x === undefined ? null : x)).digest('hex').slice(0, 12);
}
function snap(st) {
  const k = ['day', 'silver', 'grain', 'minxin', 'guansheng', 'ziwu', 'ruwang', 'zhangjin', 'yun'];
  const o = {};
  k.forEach((x) => { o[x] = st[x]; });
  o.flags = (st.flags || []).slice().sort();
  o.quotaLog = JSON.stringify(st.quotaLog || []);
  o.cooldowns = JSON.stringify(st.cooldowns || {});
  return o;
}
function drain(run, max) {
  let n = 0;
  while (run.popup && n++ < (max || 20)) {
    const p = run.popup;
    if (p.type === 'auto' && !p.done) S.autoChoose(run, p.choices[0].id);
    else S.closePopup(run);
  }
  return run;
}
/** 走到第 2 日日常盘、清掉开场事件 */
function day2(seed) {
  const run = S.createRun();
  run.seed = seed >>> 0;
  run.rngState = seed >>> 0;
  S.normalizeRun(run);
  S.pickScene(run, 'R1A');
  S.advance(run);
  drain(run);
  return run;
}

const results = [];
function test(id, name, group, fn) {
  try {
    const r = fn();
    results.push(Object.assign({ id, name, group, pass: !!r.pass, detail: r.detail || '' }, r.extra || {}));
  } catch (e) {
    results.push({ id, name, group, pass: false, detail: 'EXCEPTION: ' + (e && e.message) });
  }
}
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// ---- A1 无效选项 id（场景） ----
test('A1', '无效场景选项 id 被拒绝，状态不变', 'invalid', () => {
  const run = S.createRun();
  run.seed = run.rngState = 1;
  S.normalizeRun(run);
  const h0 = hash(snap(run.state));
  S.pickScene(run, 'R1_NO_SUCH_CHOICE');
  return {
    pass: run.phase === 'scene' && hash(snap(run.state)) === h0 && !run.lastChoice,
    detail: 'phase=' + run.phase + ' lastChoice=' + run.lastChoice + ' stateHash=' + hash(snap(run.state)) + ' (before ' + h0 + ')',
  };
});

// ---- A2 无效行动 id（日盘） ----
test('A2', '无效行动 id 被拒绝，不耗点、状态不变', 'invalid', () => {
  const run = day2(1);
  const h0 = hash(snap(run.state));
  const p0 = run.points;
  S.pickDailyAction(run, 'NO_SUCH_ACTION');
  S.pickDailyAction(run, '__proto__');
  S.pickDailyAction(run, '');
  return {
    pass: run.points === p0 && hash(snap(run.state)) === h0 && run.popup === null && run.todayLog.length === 0,
    detail: 'points=' + run.points + ' popup=' + JSON.stringify(run.popup) + ' todayLog=' + run.todayLog.length + ' hash=' + hash(snap(run.state)),
  };
});

// ---- A3 未开地点/未解锁地点 ----
test('A3', '未解锁地点打不开（day2 点义庄），有效地点正常开', 'invalid', () => {
  const run = day2(1);
  const h0 = hash(snap(run.state));
  S.openPlace(run, 'yizhuang');
  const blockedOk = run.popup === null && hash(snap(run.state)) === h0;
  S.openPlace(run, 'village');
  const openOk = run.popup && run.popup.type === 'place' && run.popup.place === 'village';
  return {
    pass: blockedOk && !!openOk,
    detail: 'yizhuang->popup=' + JSON.stringify(run.popup && run.popup.place) + ' village->' + (run.popup && run.popup.type + ':' + run.popup.place),
  };
});

// ---- A4 短弹窗确认错 id / 重复确认不二次扣款 ----
test('A4', 'confirmAction 传错/重复 id 不结算；正常 id 只结算一次', 'repeat', () => {
  const run = day2(1);
  S.pickDailyAction(run, 'report');
  const briefOpen = run.popup && run.popup.type === 'brief' && run.popup.actionId === 'report';
  const h1 = hash(snap(run.state));
  S.confirmAction(run, 'judge');
  const wrongNoop = hash(snap(run.state)) === h1 && run.points === 3 && run.popup.type === 'brief';
  S.confirmAction(run, 'report');
  const afterFirst = { pts: run.points, qLog: (run.state.quotaLog || []).length, popup: run.popup && run.popup.type };
  const h2 = hash(snap(run.state));
  S.confirmAction(run, 'report');
  S.confirmAction(run, 'report');
  const noDouble = hash(snap(run.state)) === h2 && run.points === afterFirst.pts && (run.state.quotaLog || []).length === 1;
  return {
    pass: briefOpen && wrongNoop && afterFirst.pts === 2 && afterFirst.popup === 'result' && noDouble,
    detail: 'brief=' + briefOpen + ' wrongIdNoop=' + wrongNoop + ' afterFirst=' + JSON.stringify(afterFirst) + ' doubleNoCharge=' + noDouble,
  };
});

// ---- A5 行动点用尽后不再接单 ----
test('A5', '三点用尽后再点行动不生效；同一天报灾第二次点不开', 'bounds', () => {
  const run = day2(1);
  // 1) 报灾
  S.pickDailyAction(run, 'report');
  S.confirmAction(run, 'report');
  drain(run);
  const p1 = run.points;
  // 同日第二次报灾：不应再弹短窗（日限一次）
  S.pickDailyAction(run, 'report');
  const reportTwiceBlocked = run.popup === null && run.points === p1 && (run.state.quotaLog || []).length === 1;
  // 2) 县仓赈济（地点弹窗里直接结算）
  S.openPlace(run, 'granary');
  S.pickDailyAction(run, 'relief');
  drain(run);
  // 3) 收状纸（衙内短弹窗）
  S.pickDailyAction(run, 'petition');
  S.confirmAction(run, 'petition');
  const p3 = run.points;
  const h3 = hash(snap(run.state));
  drain(run);
  S.pickDailyAction(run, 'idle');
  S.pickDailyAction(run, 'levy');
  S.openPlace(run, 'village');
  const noMore = run.points === 0 && hash(snap(run.state)) === h3;
  return {
    pass: reportTwiceBlocked && p1 === 2 && p3 === 0 && noMore && run.phase !== 'daily',
    detail: 'reportTwiceBlocked=' + reportTwiceBlocked + ' pointsAfter3=' + p3 + ' noMoreAfterZero=' + noMore + ' phase=' + run.phase + ' popup=' + JSON.stringify(run.popup && run.popup.type),
  };
});

// ---- A6 升堂：无效判法忽略、退堂不耗点不改状态、重复选判法只结算一次 ----
test('A6', '升堂无效判法被拒；退堂不耗点；重复 judgeChoose 不二次结算', 'repeat', () => {
  const run = day2(1);
  S.pickDailyAction(run, 'judge');
  const popupOk = run.popup && run.popup.type === 'judge' && run.points === 3;
  const caseId = run.popup.caseId;
  const h0 = hash(snap(run.state));
  S.judgeChoose(run, 'NO_SUCH_VERDICT');
  const badNoop = run.popup.type === 'judge' && run.points === 3 && hash(snap(run.state)) === h0;
  // 退堂
  S.closePopup(run);
  const waiveOk = run.popup === null && run.points === 3 && hash(snap(run.state)) === h0;
  // 再开一堂，选合法判法
  S.pickDailyAction(run, 'judge');
  const jc = A.JUDGE_CASES.find((c) => c.id === run.popup.caseId);
  S.judgeChoose(run, jc.choices[0].id);
  const settled = { pts: run.points, popup: run.popup && run.popup.type, log: run.todayLog.length };
  const h1 = hash(snap(run.state));
  S.judgeChoose(run, jc.choices[1] ? jc.choices[1].id : jc.choices[0].id);
  const noDouble = run.points === settled.pts && hash(snap(run.state)) === h1 && run.todayLog.length === settled.log;
  return {
    pass: popupOk && badNoop && waiveOk && settled.pts === 2 && settled.popup === 'result' && noDouble,
    detail: 'case=' + caseId + ' popupOk=' + popupOk + ' badNoop=' + badNoop + ' waiveOk=' + waiveOk + ' settled=' + JSON.stringify(settled) + ' noDouble=' + noDouble,
  };
});

// ---- A7 存档读档往返 ----
test('A7', 'saveRun → loadRun 往返恢复状态/阶段/行动点', 'save', () => {
  const st = memStorage();
  const run = day2(1);
  S.pickDailyAction(run, 'report');
  S.confirmAction(run, 'report');
  drain(run);
  const saved = S.saveRun(run, st, true);
  const loaded = S.loadRun(st, 'auto:2');
  const ok = saved && loaded && eq(snap(loaded.state), snap(run.state)) && loaded.phase === run.phase && loaded.points === run.points && loaded.state.day === run.state.day && loaded.popup === null;
  return {
    pass: !!ok,
    detail: 'saved=' + saved + ' loadedDay=' + (loaded && loaded.day) + ' phase=' + (loaded && loaded.phase) + ' points=' + (loaded && loaded.points) + ' stateEqual=' + (loaded && eq(snap(loaded.state), snap(run.state))),
  };
});

// ---- A8 同日自动档保留清晨 ----
test('A8', '同日再次 saveRun 不覆盖清晨自动档', 'save', () => {
  const st = memStorage();
  const run = day2(1);
  S.saveRun(run, st, true); // 清晨档：3 点、未行动
  S.pickDailyAction(run, 'report');
  S.confirmAction(run, 'report');
  drain(run);
  S.saveRun(run, st); // 非强制：应保留清晨
  const loaded = S.loadRun(st, 'auto:2');
  const slots = S.listSaves(st);
  return {
    pass: loaded.points === 3 && (loaded.state.quotaLog || []).length === 0 && slots.length === 1,
    detail: 'loaded.points=' + loaded.points + ' quotaLog=' + JSON.stringify(loaded.state.quotaLog) + ' slots=' + slots.length,
  };
});

// ---- A9 坏档容错 ----
test('A9', '坏 JSON 存档不崩：listSaves 空、loadRun null、重新存档可恢复', 'save', () => {
  const st = memStorage();
  st.setItem(S.SAVE_KEY, '{not valid json');
  const listBad = S.listSaves(st);
  const loadBad = S.loadRun(st);
  const run = day2(1);
  const saved = S.saveRun(run, st, true);
  const listAfter = S.listSaves(st);
  return {
    pass: listBad.length === 0 && loadBad === null && saved === true && listAfter.length === 1,
    detail: 'listBad=' + listBad.length + ' loadBad=' + loadBad + ' reSave=' + saved + ' listAfter=' + listAfter.length,
  };
});

// ---- A10 旧版单档迁移 ----
test('A10', '旧键 anle-slice-save-v1 自动迁移为自动档并清理旧键', 'save', () => {
  const st0 = memStorage();
  const run = day2(1);
  S.saveRun(run, st0, true);
  const oldRun = JSON.parse(st0.getItem(S.SAVE_KEY)).slots[0].run;
  const st = memStorage();
  st.setItem('anle-slice-save-v1', JSON.stringify(oldRun));
  const list = S.listSaves(st);
  const migrated = list.length === 1 && list[0].id === 'auto:2' && list[0].auto !== false && st.getItem('anle-slice-save-v1') === null && !!st.getItem(S.SAVE_KEY);
  return {
    pass: migrated,
    detail: 'list=' + list.length + ' id=' + (list[0] && list[0].id) + ' oldKeyLeft=' + (st.getItem('anle-slice-save-v1') !== null) + ' day=' + (list[0] && list[0].day),
  };
});

// ---- A11 手动档上限与独立性 ----
test('A11', '手动另存独立于当前局；上限 10 份，满了拒绝，删一份可再存', 'save', () => {
  const st = memStorage();
  const run = day2(1);
  S.saveRun(run, st, true);
  const morning = hash(snap(run.state));
  const first = S.snapshotSave(run, st);
  S.pickDailyAction(run, 'report');
  S.confirmAction(run, 'report');
  drain(run);
  const manualLoad = S.loadRun(st, first.id);
  const independent = first.ok && manualLoad && hash(snap(manualLoad.state)) === morning && (manualLoad.state.quotaLog || []).length === 0;
  let okCount = 1;
  let last = null;
  for (let i = 0; i < 12; i++) {
    last = S.snapshotSave(run, st);
    if (last.ok) okCount++;
  }
  const fullRejected = last && last.ok === false && last.reason === 'full';
  const manualCount = S.listSaves(st).filter((s) => s.auto === false).length;
  S.deleteSave(first.id, st);
  const afterDelete = S.snapshotSave(run, st);
  return {
    pass: independent && okCount === 10 && fullRejected && manualCount === 10 && afterDelete.ok === true,
    detail: 'independent=' + independent + ' okManual=' + okCount + ' fullRejected=' + fullRejected + ' manualCount=' + manualCount + ' afterDelete=' + afterDelete.ok,
  };
});

// ---- A12 回到首页 / 新开一局 ----
test('A12', 'restartToHome 回首页不动存档；startNewGame 回到初始状态并覆盖自动档', 'restart', () => {
  const st = memStorage();
  const run = day2(1);
  S.saveRun(run, st, true);
  S.snapshotSave(run, st);
  const before = S.listSaves(st).length;
  const home = S.restartToHome();
  const homeOk = home && home.phase === 'home' && S.listSaves(st).length === before;
  const fresh = S.startNewGame(st);
  const init = A.util.initState();
  const freshOk = fresh.phase === 'scene' && fresh.sceneId === 'R1' && fresh.state.day === 1 && eq(snap(fresh.state), snap(init));
  const list = S.listSaves(st);
  const autos = list.filter((s) => s.auto !== false).map((s) => s.id);
  const manualLeft = list.filter((s) => s.auto === false).length;
  const storageOk = autos.indexOf('auto:1') >= 0 && autos.length <= 3 && manualLeft === 1 && S.loadRun(st, 'auto:1').state.day === 1;
  return {
    pass: !!homeOk && !!freshOk && storageOk,
    detail: 'homeOk=' + homeOk + ' freshOk=' + freshOk + ' autos=' + JSON.stringify(autos) + ' manualLeft=' + manualLeft + ' freshState=' + JSON.stringify({ day: fresh.state.day, silver: fresh.state.silver, grain: fresh.state.grain, minxin: fresh.state.minxin, guansheng: fresh.state.guansheng }),
  };
});

const out = {
  generatedAt: new Date().toISOString(),
  layer: 'S1',
  gameHash: require('crypto').createHash('sha256').update(fs.readFileSync(path.join(ROOT, 'game', 'index.html'))).digest('hex'),
  total: results.length,
  passed: results.filter((r) => r.pass).length,
  checks: results,
};
fs.writeFileSync(path.join(__dirname, 'adversary.json'), JSON.stringify(out, null, 2));
const trace = path.join(__dirname, 'runs', 'adversary.jsonl');
fs.writeFileSync(trace, results.map((r, i) => JSON.stringify({ type: 'check', step: i + 1, id: r.id, group: r.group, pass: r.pass, detail: r.detail })).join('\n') + '\n');
console.log(JSON.stringify(out, null, 2));
