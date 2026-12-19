# 样例适配笔记：《三十日知县》（安丰县）

> 用途：演示如何给一个静态 HTML 文字模拟器接上本技能。**本文件透露实现细节，盲玩基线完成前不要读。**
> 记录时间：2026-12-19；接口以当时读到的源码为准，测试前仍要对照当前版本核一遍。

## 1. 工程形状

示例工程根目录：`/Users/ljl/WorkBuddy/2026-12-13-22-35-44/`

| 路径 | 是什么 |
|---|---|
| `game/index.html` | **被测入口**。自包含单文件（约 442 KB），《三十日知县 · 古代当官模拟器》，单屏 + 弹窗 |
| `game/index.html.bak` | 旧备份，不要当被测版本 |
| `game/index.tpl.html` + `data.js` + `story.js` + `game.js` | 源工程（模板 + 规则数据/引擎 + 剧情文本 + 界面状态机/渲染）；`node tools/build-slice.js` 重新拼成 `index.html` |
| `game/tools/check.js` | 既有分支检查器 + 通关模拟器：`node tools/check.js [--playouts 3000] [--json]` |
| `game/tools/reach.js` | 既有路线可达性探针，导出 `runRoute`、`ROUTES`（升迁/同流/破衙/取而代之等） |
| `game/tools/test-slice.js` | 既有断言测试（`node tools/test-slice.js`） |
| `game/tools/check-report.json` | 2026-12-17 的旧检查输出，未必对应当前版本 |
| `design/GAME_DESIGN.md`、`DATA-NOTES.md`、`EVENTS.md`、`OPEN-QUESTIONS.md`、`design/script/*.md` | 规则/数值/事件/文案设计文档；`story.js` 是进屏幕的正文 |
| `worldbuilding/` | 世界观设定资料 |

注意：`story.js` 头注释写「九结局 + 43 事」；`design/GAME_DESIGN.md` 标题层级里又有「八条结局」「9.0 黑化/兵变」等扩展。**目标结局/事件数以当前 `data.js` 的 `ENDINGS`/`EVENTS` 与最新设计文档为准，先在 `TEST_CONTRACT.md` 锁口径**，不要直接抄注释。

## 2. 可用接口（S1 素材）

三个文件都是 UMD：浏览器挂 `window.*`，Node 下 `module.exports`。

- **`data.js`** → `window.Anle` / `module.exports`
  - 规则数据：`CONFIG, SCENES, EVENTS, ENDINGS, GIRLS, ANCHORS, ACTIONS, ACTIONS_SIEGE, JUDGE_CASES`
  - `util`：`initState, clone, evalCond, resolveLabel` 等
  - `engine`：`availableActions, doAction, applyChoice, applyEvent, endOfDay, settlePending, checkEnding, pickEvent, pickJudgeCase, …`（以实际导出为准）
  - 初值见 `CONFIG.init`：`day, silver, grain, minxin, guansheng, ziwu, ruwang, zhangjin, yun, flags…`
- **`story.js`** → `window.AnleStory` / `module.exports`：剧情文本表（`scenes`、`choiceEcho`、`ending7`、`events`、`judgeCases` 等），是文本来源，不等于屏幕文本。
- **`game.js`** → `window.AnleSlice` / `module.exports`（Node 里 require 不会自动 `boot()`，因为 UMD 包装检查了 `document`）
  - 状态函数（Node 可用）：`createRun, normalizeRun, pickScene, r4Questions, pickR4, r10Questions, pickR10, advance, finishAdvance, dailyActions, dailyBoard, pickDailyAction, confirmAction, judgeChoose, openPlace, openPlaceNote, openRoutineNote, closePopup, openNight, nightChoose, nightDone, maybeAutoEvent, maybeIntro, autoChoose, rollDayEvent, setEventRand, setEndingPage, makeEnding, endingBeat, chooseBeat, endingCopy, …`
  - 渲染函数：`render(run)` 返回当前状态的 HTML 字符串（取玩家可见文本时去标签/隐藏节点）；`boot`、`renderHome`、`renderSaveModal`、`openGalleryModal` 等需要 DOM。
  - `createRun()` 返回的 run：`{ state, phase:'scene', sceneId:'R1', points:3, popup, event, ending, seed, rngState, decisions, … }`；`state` 来自 `util.initState()`。
  - 随机：`createRun()` 用 `Date.now() ^ Math.random()` 生成 `seed`，run 带 `seed/rngState`；事件另有 `rollDayEvent(run, rand)` 与 `setEventRand`。批量前先固定随机与时间，或注入自己的 `rand`。
  - 存档：`SAVE_KEY = 'anle-slice-saves-v2'`（`localStorage`），`GALLERY_KEY`、`SEEN_KEY`、`TIP_KEY` 分开存；`saveRun/loadRun/listSaves/deleteSave` 等接 storage；`AUTO_SLOT_ID='auto'`，`MAX_SLOTS=10`。Node 里需要 localStorage shim（每局隔离）。
  - 示例已有 `makeEnding(state)` 与 `ENDINGS` 可用于 `status().outcome`。

## 3. 建议分层

| 目的 | 层级 | 做法 |
|---|---|---|
| 盲玩基线、真实入口、窄屏、存档/刷新/重开 | `S2` | 浏览器打开 `game/index.html`（静态服务或 file://），桌面 `1280×720` + 手机 `390×844` 各走一遍；读可见文本，记录点击、控制台报错与截图 |
| 批量结局/事件/边界覆盖 | `S1` | Node `require('./game/data.js')` 与 `require('./game/game.js')`，按 `createRun → observe(render/choices) → act(对应公开函数) → status(makeEnding/phase)` 包适配器；`story.js` 只用于对文本，不当屏幕观察 |
| 旧工具交叉验证 | — | 先跑 `tools/check.js`、`tools/reach.js`、`tools/test-slice.js`，但把「工具断言过期」和「游戏缺陷」分开记 |

经验提醒（来自该项目 2026-12-18 的项目日志，使用前自行复核）：项目改版后 `tools/check.js` 剩 2 项、`tools/test-slice.js` 剩 10 项与旧规格绑定的断言失效——这类红灯先记 `docs`/工具过期，不要当游戏 bug；同样，旧工具绿灯也不能替代本技能的模拟轨迹与见证。

## 4. 这套样例里“好查”的东西

- 结局判定顺序与账单：`makeEnding` / `endingCopy` / 结局页（对账：结局文案里的数字要与 `state` 一致）。
- 行动/条件：`dailyActions`、`availableActions`、`evalCond`、`req`；适合做边界与一次性奖励/多效果测试。
- 事件：`EVENTS`（含 `at/win` 定时事件）、`rollDayEvent`、`RECORDS`——适合做事件覆盖与时间窗。
- 文本：`story.js` 的场景开场、选项回响、判案反馈、女性角色台词——适合错配/剧透/复读/AI 味扫描。
- 现有路线：`tools/reach.js` 的 `ROUTES` 可作为 `goal` 策略的起点（白盒，记得标 `whitebox: true`）。

## 5. 产物落点

建议在示例工程根目录新建 `qa/`：

```
qa/TEST_CONTRACT.md
qa/sim-test-report.md
qa/sim-evidence.json
qa/sim/adapter.mjs  qa/sim/run.mjs  qa/sim/runs/*.jsonl  qa/sim/screens/…
```

不改 `game/` 下任何文件；如用户要求修复，另起任务并记入报告第 5 节待拍板事项。

本次实跑用到的全部脚本（适配器、批量、目标见证、对抗、证据构建）原样存档在 [anfengxian/scripts/](anfengxian/README.md)，踩坑清单也在那份 README；通用运行核/S2 驱动在 [../scripts/](../scripts/)。
