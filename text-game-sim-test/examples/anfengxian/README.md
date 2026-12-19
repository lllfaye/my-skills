# 完整实跑样例：《三十日知县 · 安丰县》的 qa/sim 脚本存档

这里的文件是 2026-12-19 用本 skill 实跑样例工程时，写在 `<示例工程>/qa/sim/` 的全部脚本（原样存档，**未改路径**：它们假设自己位于 `<项目根>/qa/sim/`，游戏在 `../../game/`）。
换个游戏直接抄会跑不起来——先看 [scripts/](../../scripts/) 里的通用版，再拿这里的文件当「每一步长什么样」的参考实现。

适配笔记见 [../anfengxian-profile.md](../anfengxian-profile.md)；实跑产物（报告 / 证据 / 轨迹）在示例工程 `qa/` 下。

## 文件对照

| 文件 | 做什么 | 通用还是专用 |
|---|---|---|
| `adapter.cjs` | S1 适配器：`render(run)` 取屏文与按钮，按 `data-*` 属性解析选项 kind/id/key，`act` 调 `game.js` 公开函数，`status` 取游戏自己的结局判定 | 专用；**结构**可照抄，`parseButtons/classifyScreen/stateDelta/createEpisode` 的写法是通用的 |
| `sim_lib.cjs` | 运行库：`select` 规则（哪些屏的哪些按钮算候选/过场）、策略 `random/explorer/steady/gambler/goal`、`runEpisode`、循环/卡死判定、轨迹写出 | 运行核已抽成通用版 [scripts/sim_core.cjs](../../scripts/sim_core.cjs)（已用 random-0001/0002、explorer-0001 对拍：步数、选项、增量、状态哈希逐项一致）；本文件保留游戏的 `select` + 中文数值预览打分 + `goal` 白盒策略 |
| `run_batch.cjs` | 1900 局批量（random 1000 / explorer 300 / steady 300 / gambler 300）+ 保留轨迹 + `sim-summary.json`、`batch-index.json` | 专用；保留策略/汇总字段可照抄 |
| `run_goal.cjs` | 目标派见证：借用游戏自己的 `tools/reach.js` 8 条路线各扫 1 条见证，结局 7 用 random 稳定档 | 专用；模式通用 |
| `build_meta.cjs` | 确定性复跑、事件/场景/关键选项的 `runId` 见证映射 → `coverage-witness.json` | 专用；模式通用 |
| `adversary.cjs` | 12 项对抗/边界用例（无效 id、重复确认、退堂、冷却、存读档、坏档、旧档迁移、10 档上限…） | 专用；用例清单通用 |
| `build_evidence.py` | 汇总 `sim-summary.json` / `goal-witnesses.json` / 轨迹摘录 → `qa/sim-evidence.json`（rubric 16 维 + findings） | 专用；只此一份，新的游戏重写 |

S2 部分没有存档在这里：通用版在 [scripts/ab.sh](../../scripts/ab.sh)（agent-browser 助手）与 [scripts/blind_s2.py](../../scripts/blind_s2.py)（「读提示的新手」盲玩驱动，UI 词表可用 `--config` 换）。

## 这套实跑的关键数字（对照用）

- S2 盲玩：Chromium 1280×720，从首页「新开一局」到第 30 日结局九（革职流放，6.42 分，seed 1124661707），288 步真实点击，控制台零报错；窄屏 390×844 抽 4 屏。
- S1 批量：1900 局全 `ended`，死路/卡死/循环/报错 0；保留 48 条轨迹。
- 覆盖：结局 9/9（含隐藏「取而代之」、困守）、重场景 10/10、事件 47/47、场景选项 9/9 关键项。
- 对抗 12/12；同种子双跑哈希全等。
- 自检：`python3 scripts/verify_evidence.py qa/sim-evidence.json --root <项目根>` → `RESULT PASS`（CONCERNS：P2×1、P3×2）。

## 踩过的坑（写适配器前先看）

- **候选项要按弹窗分层给**：`brief` 弹窗必须点 `data-confirm`（不是 `data-popup` 收起）；`place` 卡里非 random 策略只给行动钮，不给收起；`result/note/intro`、`echo`、`auto(done)` 是过场，直接点关闭/下一屏。把「过场」误当候选，就会在同一个屏上无限点「收起/知道了」。
- **循环判定只认「连续」同签名空转**：随机/稳健策略会正常地反复开/关地点卡，按全局累计计数会误报 `loop`；改成连续 6 次同屏同状态同选项才判。
- **章节小结弹窗会叠在别的弹窗上**：盲玩驱动里「知道了，接着办」和其他选项同屏时让位给别的选项，否则一直关章节小结。
- **跳过非行动控件**：`坐衙/故人/义庄/收起` 以及顶部银/粮/民心/官声统计块都是界面外壳，不能当选项点。
- **盲玩驱动到结局页要停**：结局页有「复制本局凭据」「看彩蛋」，「回到首页」藏在彩蛋页里；不识别结局特征就会一直点复制凭据到步数上限（还顺手把这条报成了 P2 发现）。
- **盲玩驱动别改一版跑一版全量**：一次完整局 ~300 步、每步 2~3 次 agent-browser CLI 调用，整局 2–6 分钟；调试分支用 `--max-steps 12` 冒烟，只在定稿后跑全量。这次实跑驱动来回改并重跑 6 次，光盲玩就耗了约 32 分钟——大部分时间花在这里，不是游戏慢。
- **旧工具的红灯先分诊**：`tools/test-slice.js`、`tools/check.js` 的失败是断言绑了旧规格（47 事件、R10 五问、同流 9 分、报灾递减、自动档 `auto:<day>` 3 格），记 `docs` 不记游戏缺陷。
- **规则标准以数据/引擎为准**：样例工程没有 `design/` 文档；结局表、事件表、`E.quota/fen/shipped`、`judgeChoose` 等都在 `game/data.js` 的 `engine` 里，适配器只调它们，不复写。
