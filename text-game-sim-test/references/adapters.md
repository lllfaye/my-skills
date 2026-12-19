# 适配指南：给文字游戏接上模拟器

先判层级，再写适配器。一个项目可以混用：S2 做真实入口盲玩与手机视口，S1 做批量覆盖；`S3` 只用于没有可运行物。

## 1. 判层级

| 看到的形态 | 首选 | 备注 |
|---|---|---|
| 游戏有导出的引擎/状态机（`module.exports`、UMD、`window.X` 且可在 Node `require`），或独立命令行 | `S1` | 看模块是否暴露“创建一局 + 执行动作 + 取状态/渲染”的入口；不要求有 `document` 就能建局 |
| 只有 `index.html` 或本地服务，无导出、纯 DOM 驱动 | `S2` | 真实点击；大样本可再拆出导出的纯规则模块走 S1 |
| 只有剧本/设定文档，或规则只能人读 | `S3` | 报告必须标「静态走查，未实跑」，不写 PASS |

判定方法：读入口文件的 `return`/`export`/`module.exports`/`window.*`，找公开函数；尝试在 Node 里 `require` 或 `import()` 一个干净的局；若需要 DOM，看是否有 `document` 守卫。不要因为文件大就放弃了事，先找导出的 API。

## 2. S1 · 状态机直驱（Node）

目标：用游戏自己的状态机跑几百到几千局，每局干净、可复现、每步可记录。

步骤：

1. 在 `qa/sim/` 建 `adapter.mjs`（或 `.cjs`），`require`/`import` 游戏模块；**绝不**复制游戏的数据表或规则。Node/CommonJS 可直接把适配器接到通用运行核 [../scripts/sim_core.cjs](../scripts/sim_core.cjs)（补一个 `select(obs, ctx)` 交代此刻的候选/过场；内建 `random`/`explorer`、循环判定、轨迹写出）；也可从 [../templates/sim-skeleton.mjs](../templates/sim-skeleton.mjs) 的异步版本改起。
2. 实例化：`createRun()` / `new Game(seed)` 等，按游戏导出的工厂函数来；模块级的全局变量、缓存、单例要查清并在每局之间清掉，或每个种子起一个独立子进程（隔离最稳）。
3. 适配器把公开函数映射成 4 个动作：

```js
// 形状示意，函数名按游戏实际导出替换
reset({ seed }) { this.run = Game.createRun(); /* 如需 seed：把游戏自带的 seed/rngState 设好，或用它的 setRand */ }
observe() {
  const html = Game.render(this.run);            // 或分屏 render 函数
  return { screen: this.run.phase, day: this.run.state.day,
           text: stripHtml(html), options: currentVisibleChoices(this.run) };
}
act(id) { return playerFacingDispatch(this.run, id); }  // 只调玩家此刻能做的那个函数
snapshot() { return structuredClone(this.run.state); }
status() { return Game.isTerminal ? ... : { terminal: this.run.phase === 'ending', outcome: Game.makeEnding?.(this.run.state)?.id }; }
```

4. “玩家此刻看得到的选项”从哪来：
   - 游戏有 `availableActions(state)` / `dailyBoard(run)` / `dailyActions(run)` 这类函数，直接用它的结果；
   - 场景选项要按当前场景/子问状态过滤（`req`/`evalCond`/条件字段），别把被条件挡掉的选项也列成可选；
   - 选项 id 用游戏自己的 `c.id` / `a.id`，没有稳定 id 就生成 `screen+index` 并记录 label 以便复现。
5. 渲染文本取玩家可见部分：`render(run)` 返回 HTML 就去标签与 `display:none`/`hidden` 节点；分屏渲染就取主屏文本。不要把整份 `story.js` 当屏幕文本。
6. 随机与时间：`createRun()` 若自带 `seed/rngState` 就用它；否则把 `Date.now`/`Math.random` 固定在一个种子驱动的可控函数里（只在测试进程内替换，不改游戏源码）。若游戏支持 `rollDayEvent(run, rand)` 之类接受随机源的函数，优先注入一个 LCG。
7. 持久化：`localStorage`/存档函数用每个种子独立的临时存储（Node 里做内存 shim 或独立临时目录），不要共享前一个种子的存档。

优点：快、可跑几千局、可穷举路线。局限：不等于真实 DOM/点击/移动端；`render()` 没覆盖的界面细节（弹窗遮挡、滚动、按钮能否真点）只能 S2 补。报告里写明 S1 的结论边界。

## 3. S2 · 浏览器驱动

目标：验证真实入口、真实点击与可见文本；做盲玩基线与界面抽查。

1. 起服务：优先本地静态服务（如 `python3 -m http.server 8765` 后台起，不绑 `0.0.0.0`），或按项目声明的启动方式；记录 URL、视口、时区与语言。浏览器自动化用 agent-browser（`agent-browser session id --scope worktree --prefix tgsim` 拿 session；`scripts/ab.sh obs|click|shot|eval` 是薄封装，`scripts/blind_s2.py` 是“读提示的新手”盲玩驱动，`--url`/`--root`/`--config` 可配）。
2. 每个种子/画像**全新上下文**（无痕/新 storage），避免存档串线。`S2` 每次操作之间等界面稳定，别连点跳过过渡/动画；连续点击两个不同选项是另一个专门的对抗用例，要单列。
3. 驱动循环：
   - `observe`：取当前可见屏幕文本（对 `#app` 或主容器 `innerText`，去掉隐藏元素）与当前可点选项（`button/[role=button]/[data-*]` 的可见项，记下其文本与选择器/id）。
   - `act`：对选项做真实点击（scrollIntoView 后点击）；弹窗/确认层按玩家顺序点完；被遮挡点不到就记 `ux` 发现并截图，不用 `dispatchEvent` 绕过。
   - 记录 `page.on('console')`、`pageerror`、请求失败；关键屏截图存 `qa/sim/screens/<runId>/<step>.png`（不必每步都截）。
4. 视口抽查：桌面 `1280×720` 与手机窄屏 `390×844` 至少各重走一遍标题→主界面→长文本→结局，查溢出/遮挡/字被截/弹窗关不掉/焦点丢失（借游戏盲玩的六步法）。
5. 批量限制：浏览器跑一局通常慢，真实点击 3–6 条完整局即可（1 条干净盲玩 + 不同策略/结局各 1 条 + 手机窄屏 1 条）+ 存档/读档/刷新/重开各一组；批量覆盖交给 S1 或静态对照。确实只能 S2 时，说明样本量与限制。

## 4. S3 · 静态与纸上模拟

只有剧本文本/设定文档时：

- 把“测了什么”限定为：静态可核对的规则表、选项条件、状态变化、文本一致性与模板腔扫描；每条发现标 `source: static`；
- 可以手工或脚本抽取“状态表”做纸上走查（节点/选项/条件/效果/结局对照），但不要假装跑过引擎：报告写「未实跑，未验证运行时/界面/按钮可点性」；
- 抽样 1–2 条路线用纸笔推演，明确标「纸上推演」；没有数据文件的纯小说不做“通关/死路”结论，只做文本与叙事 rubric。

## 5. 常见坑

- **在适配器里重写规则**：跑出来的“通过”只证明自己的理解和实现一致，不证明游戏对。规则一律调游戏函数；对照文档是看文档冲突，不是复刻。
- **拿 `story.js` 当屏幕文本**：会把没渲染、被隐藏、或排序不同的文本算进“玩家读到”，阅读负担与错配判断都会错。
- **跳过弹窗/中间页**：只调 `finishAdvance` 或直接改状态虽快，但会漏掉弹窗逻辑、确认框、二次领取、状态残留等真实问题；冒烟必须按玩家顺序走。
- **共享 localStorage / 模块级状态**：S1 连续跑几十局后出现“上一局的 flag 还在”，看起来像游戏 bug，其实是适配器没隔离；先同种子双跑验证。
- **只跑随机**：随机点击可能常年只命中 1–2 个结局；未触达不等于不可达，必须补目标派见证。
- **把 `render()` 成功当界面没问题**：S1 渲染字符串通过，只说明字符串有内容；按钮能不能点、窄屏会不会挡字，需 S2 抽查。
- **适配器异步没等完**：`act` 后要等界面状态落定再 `observe`（等 DOM 文本/状态变化或固定短轮询，不靠长 `sleep`）。
- **旧测试工具**：项目已有 `tools/*` 检查脚本先跑，但过期断言（旧数值）不是游戏缺陷；把“工具过期”单独记入 `docs`/`limitations`。

## 6. 适配器自检清单

- [ ] 同种子两遍：轨迹哈希一致；不同种子有差异
- [ ] 每局独立上下文：`reset` 后 `snapshot()` 等于初态
- [ ] `observe().options` 与界面/条件一致；`act` 拒绝无效 id 且状态不变
- [ ] 1 局从入口到结局无跳步；结局来自游戏判定
- [ ] `snapshot()` 在 `act` 前后可对比且无循环引用/函数
- [ ] `save/load` 与游戏真实存档机制一致（若本轮要测）
- [ ] 轨迹：`runId`、seed、版本哈希、策略、whitebox 标记齐全

样例工程（静态单文件 HTML + UMD 状态机 + 设计文档）的实测接口与注意点，见 [../examples/anfengxian-profile.md](../examples/anfengxian-profile.md)；它的全套实跑脚本（适配器、批量、见证、对抗、证据构建）与踩坑存档见 [../examples/anfengxian/README.md](../examples/anfengxian/README.md)。
