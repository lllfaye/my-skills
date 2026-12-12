# 01 剧情与对白：雾城档案室

按 `gameskill-branching-dialogue` 流程创作（SKILL.md 第 1–6 步），原创夜间档案室故事，不沿用雨夜渡口示例的角色与对白。数据文件为 `fog-archive.json`（schema：gameskill-dialogue-1），本文件与其文本、条件、效果一一对应。

## 一、需求简表（依据 templates/brief.md）

- 背景：雾夜的城市档案室，只剩一盏长明灯；玩家是前来调阅旧档案的来客。
- 冲突：登记册中一页疑似被抽换改动；玩家可只顾调档，也可协助管理员核查。
- 长度/语气：约 10–14 节点的短篇夜景对话，克制、略带公文腔。
- 结局：三结局——联合核查启动（只声明申请递交，不承诺真相确认）、普通阅档（不解决争议）、暂时离开（不自动退款）。
- 约束：变量仅用 credits/credibility/evidence/assisted/pass；无随机、无引擎、无存档；关键新信息（抽换痕迹的具体发现）在执行核对后才展示。

## 二、角色与信息边界（依据 templates/characters.md）

| 角色ID          | 身份与当下目标      | 怕失去什么    | 已知/未知事实                 | 口吻特征         | 不会说/不会做的事                    |
| ------------- | ------------ | -------- | ----------------------- | ------------ | ---------------------------- |
| keeper（档案管理员） | 守夜并处理调档、核查事务 | 档案室的公信力  | 只见纸边翘起；是否被改动、原因和责任人均未确认 | 公文式、简短、对事不对人 | 不提前说出核对才能发现的细节；不承诺核查结果；不主动退款 |
| player（来客）    | 调阅旧档案；可选协助核查 | 自己的时间和信用 | 只见到纸边翘起的表象              | 选项即玩家言行      | ——（由玩家扮演）                    |
| narrator（旁白）  | 呈现场景与动作结果    | ——       | 只描述当下可见事物               | 白描、夜间氛围      | 不剧透 findings 的内容             |

作者设定的是待核对差异，不预设“人为抽换已被证实”；具体疑点在findings节点才向玩家展示；该节点只能从 `investigate` 成功执行后到达，取证前的任何节点文本不含该信息。keeper 无故意谎言。

## 三、变量与效果契约（依据 templates/variables.md）

| 变量ID        | 类型/有效域     | 初值    | 来源                                      | 改变的选项                     | 影响的选项/结局                                   |
| ----------- | ---------- | ----- | --------------------------------------- | ------------------------- | ------------------------------------------ |
| credits     | int 0–5    | 3     | 初始携带；assist +2；apologize −1；buy_pass −3 | assist、apologize、buy_pass | buy_pass（≥3）、apologize（≥1）                 |
| credibility | int 0–4    | 0     | greet +1；apologize +1；assist +1         | greet、apologize、assist    | start_joint（≥2）                            |
| evidence    | bool false | false | investigate 成功执行                        | investigate               | start_joint（须 true）；findings 节点仅在其后可达      |
| assisted    | bool false | false | assist 成功执行                             | assist                    | assist（须 false，一次性）；start_joint（须 true）    |
| pass        | bool false | false | buy_pass 成功执行                           | buy_pass                  | start_read（须 true）；buy_pass（须 false，防重复扣费） |

- 效果只写在成功选项上；所有导航/返回选项 effects 为空，返回菜单不隐式发奖或扣款。
- 多效果为一次事务：条件先检、临时状态按序执行，越界整体回滚（检查器语义），不部分扣款。
- credits 可达峰值 5（assist 后），恰在上界；credibility 可达峰值 2（greet 与 apologize 互斥，各 +1，assist +1），远低于上界 4。
- 无重开/继承；每次运行从初值开始。

## 四、节点、对白与分支图（依据 templates/story-plan.md）

节点共 10 个（含 3 个终局节点）。全部台词保存在 `fog-archive.json` 的zh-CN文本表；本文件下方附完整对白和选项，文字来自同一数据，便于独立阅读与复核。

```
intro ─greet(cred+1)→ keeper_menu            intro ─challenge→ dispute
intro ─intro_leave→ end_leave[暂时离开]
dispute ─apologize(需credits≥1; credits−1, cred+1)→ keeper_menu
dispute ─insist(无效果)→ keeper_menu
keeper_menu（主菜单，6 选项）
  ├─ go_shelves→ shelves   ├─ go_desk→ desk   ├─ go_counter→ counter
  ├─ start_joint(需evidence∧assisted∧cred≥2)→ end_joint[联合核查]
  ├─ start_read(需pass)→ end_archive[普通阅档]
  └─ menu_leave→ end_leave[暂时离开]
shelves ─investigate(需evidence=false; evidence=true)→ findings（具体发现只在此展示）
shelves ─shelves_back→ keeper_menu          findings ─findings_back→ keeper_menu
desk ─assist(需assisted=false; assisted=true, credits+2, cred+1)→ keeper_menu
desk ─desk_back→ keeper_menu
counter ─buy_pass(需credits≥3∧pass=false; credits−3, pass=true)→ counter（自环，留在柜台）
counter ─counter_back→ keeper_menu
```

有意循环：shelves/desk/counter 与 keeper_menu 之间可往返，供玩家反复查看状态；每层都有无条件返回，counter 处 buy_pass 被阻止时 counter_back 仍可执行，不留死路。开场节点 intro 无入边，greet 的一次性由结构保证。

## 五、结局与实际路径

| 结局                    | 意义                | 达成条件                                | 见证序列（检查器最短路径）                                                               | 终态账本                                        |
| --------------------- | ----------------- | ----------------------------------- | --------------------------------------------------------------------------- | ------------------------------------------- |
| joint_review 联合核查     | 申请递交，结果未定，不承诺真相确认 | evidence∧assisted∧cred≥2，不要求许可、不另收费 | greet, go_shelves, investigate, findings_back, go_desk, assist, start_joint | credits 5 / cred 2 / evidence·assisted true |
| ordinary_reading 普通阅档 | 完成调档，争议未解决        | pass=true（许可3枚，需credits≥3）          | greet, go_counter, buy_pass, counter_back, start_read                       | credits 0 / pass true                       |
| leave_for_now 暂时离开    | 保留疑问，不自动退款        | 无条件选项                               | intro_leave                                                                 | 保持离开时状态                                     |

对照用例（含被正确阻止的）：道歉后钱不足（credits 2 <3）、重复协助、重复购买、缺证据、可信度不足（insist 后 cred 1 <2）、买许可后转联合核查（pass 保留、credits 3−3+2=2）、买许可后离开（不退款）。完整序列与逐步状态见 `fog-archive-results.json` scenarios 与 `fog-archive-实测.md`。

## 六、模板与交接

本例使用包内全部七份模板，实际客户端读取与导出记录见fog-archive-实测.md。以下仍保留未验证边界与完整对白。

## 七、未验证范围

图与状态检查不证明：台词感染力、人设一致性在玩家眼中的观感、UI 呈现、配音、存档、翻译质量，以及任何真实引擎运行。这些需宿主运行时与真人试玩，本次均未执行。

## 八、完整对白与选项（最终JSON同源）

条件为AND，效果在成功转移时按顺序原子执行。隐藏/不满足条件的选项不可执行。

### intro｜旁白

> 雾夜的市立档案室只剩一盏长明灯。管理员在柜台后核对登记册，其中一页纸边微微翘起，像是被重新装订过。你想调阅一份旧档案，也注意到了那页纸。

| 选项ID        | 完整文字                | 条件  | 效果                | 下一节点        |
| ----------- | ------------------- | --- | ----------------- | ----------- |
| greet       | 礼貌问候，说明今夜来意。        | 无条件 | credibility add 1 | keeper_menu |
| challenge   | 直接开口质疑：那页记录是不是被人动过？ | 无条件 | 无                 | dispute     |
| intro_leave | 深更半夜，改天再来。          | 无条件 | 无                 | end_leave   |

### dispute｜档案管理员

> “疑心可以，出口要有据。”管理员把登记册合上一半，“先把话说干净，我们再谈调档的事。”

| 选项ID      | 完整文字                   | 条件            | 效果                               | 下一节点        |
| --------- | ---------------------- | ------------- | -------------------------------- | ----------- |
| apologize | 承认话说重了，赔付1枚档案币作为失礼的补偿。 | credits gte 1 | credits add -1；credibility add 1 | keeper_menu |
| insist    | 坚持质疑，但不道歉。             | 无条件           | 无                                | keeper_menu |

### keeper_menu｜档案管理员

> “普通阅档许可3枚档案币。联合核查还需要可追查的疑点和协助记录；已经整理或核对过，就不用重复做。”管理员放下笔，“你打算做什么？”

| 选项ID        | 完整文字             | 条件                                                      | 效果 | 下一节点        |
| ----------- | ---------------- | ------------------------------------------------------- | -- | ----------- |
| go_shelves  | 去查证架，核对登记页与存根编号。 | 无条件                                                     | 无  | shelves     |
| go_desk     | 去整理桌，帮忙归置散乱的案卷。  | 无条件                                                     | 无  | desk        |
| go_counter  | 到柜台前，处理阅档许可。     | 无条件                                                     | 无  | counter     |
| start_joint | 与管理员联名提交核查申请。    | evidence eq true 且 assisted eq true 且 credibility gte 2 | 无  | end_joint   |
| start_read  | 出示已购的许可，开始普通阅档。  | pass eq true                                            | 无  | end_archive |
| menu_leave  | 今晚到此为止，离开档案室。    | 无条件                                                     | 无  | end_leave   |

### shelves｜旁白

> 查证架立在档案室深处，登记册的存根联锁在抽屉里。灯光够亮，回管理员面前的路也清楚。

| 选项ID         | 完整文字             | 条件                | 效果                | 下一节点        |
| ------------ | ---------------- | ----------------- | ----------------- | ----------- |
| investigate  | 抽出存根联，逐项核对登记页编号。 | evidence eq false | evidence set true | findings    |
| shelves_back | 回到管理员面前。         | 无条件               | 无                 | keeper_menu |

### findings｜旁白

> 你发现存根联与登记页的编号存在差异，页角还有新旧墨迹重叠。它们值得进一步核查，但是否源于重装、补记或其他改动，以及由谁造成，目前都未确认。

| 选项ID          | 完整文字          | 条件  | 效果 | 下一节点        |
| ------------- | ------------- | --- | -- | ----------- |
| findings_back | 记下疑点，回到管理员面前。 | 无条件 | 无  | keeper_menu |

### desk｜旁白

> 整理桌边贴着案卷编号与归架规范。管理员将本次协助记录和帮工酬劳单列在册，是否已完成以记录为准。

| 选项ID      | 完整文字                  | 条件                | 效果                                                | 下一节点        |
| --------- | --------------------- | ----------------- | ------------------------------------------------- | ----------- |
| assist    | 帮着把案卷按编号归位，收下2枚档案币酬劳。 | assisted eq false | assisted set true；credits add 2；credibility add 1 | keeper_menu |
| desk_back | 回到管理员面前。              | 无条件               | 无                                                 | keeper_menu |

### counter｜档案管理员

> “普通阅档许可3枚档案币，只管调档，不管查案。”管理员指着许可簿，“买了就登记在你名下，不退不转。”

| 选项ID         | 完整文字            | 条件                            | 效果                           | 下一节点        |
| ------------ | --------------- | ----------------------------- | ---------------------------- | ----------- |
| buy_pass     | 支付3枚档案币，购入阅档许可。 | credits gte 3 且 pass eq false | credits add -3；pass set true | counter     |
| counter_back | 回到管理员面前。        | 无条件                           | 无                            | keeper_menu |

### end_joint｜档案管理员

> “疑点有了记录，整理工作你也帮过了。”管理员取出联名申请表，与你并排签下名字，“先提交联合核查，是否真的发生改动、原因是什么，都还要查。这里不另收费；若已购普通阅档许可，票款不退，许可仍有效。”

终局：`joint_review`。

### end_archive｜旁白

> 管理员递给你要调的旧档案。你完成了普通阅档。登记页是否有改动的疑问并未因此得到解决；若想调查，仍需另行核查。

终局：`ordinary_reading`。

### end_leave｜旁白

> 你推开档案室的门，雾气涌了进来。今晚的疑问留在灯下。已支付的补偿或许可费用不会自动退还；这件事，明天还能再来问。

终局：`leave_for_now`。
