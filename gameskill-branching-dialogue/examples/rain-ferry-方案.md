# 雨夜渡口：完整剧情与分支方案

## 1. 目标、范围与证据

原创单场渡口对话。玩家要去对岸，也可选择调查寻人告示。船夫需要被尊重、需要帮手，也对未经核实的指控保持边界。设计意图是让态度、行动和信息共同决定能做什么，不以“好结局”代替实际条件。

没有真实用户、线上统计或引擎工程。本例只采用固定变量与选择模型；当前初值由作者假设。检查结果验证逻辑，不证明文学质量、情感感染力或选择体验。联合搜救结局只表示行动开始，**不声称失踪者已获救**。

## 2. 人设与信息边界

| ID | 显示角色 | 目标与顾虑 | 信息与口吻 |
|---|---|---|---|
| player | 旅人（选项） | 去对岸，也可决定是否介入失踪事件 | 未读日志前没有clue，不自动知道旧系船点 |
| ferryman | 船夫 | 安全开船并继续查找，不接受无证指控 | 短句、先讲规矩；有帮工与证据后愿意协作，但不会保证救援成功 |
| narrator | 旁白 | 描述可观察环境与行动后果 | 不替角色读心，不把未知调查结果当事实 |

作者知道的世界事实：有人失踪，日志提供上游方向，但下落未明。玩家通过read_log选择获得clue。船夫在搜救结局引用跳板与日志时，条件必须已经满足。dock与shed的入口描述保持重访中立，不会帮工后仍描述跳板未固定、读过后仍声称玩家没读过。

## 3. 状态与交易契约

| 变量 | 类型/范围 | 初值 | 实际变化 | 重开 |
|---|---|---|---|---|
| coins | 整数0至3 | 2 | 道歉赔灯-1；帮工+1；买票-2 | 回到2 |
| trust | 整数0至3 | 0 | 打招呼+1，或道歉+1；帮工+1 | 回到0 |
| clue | 布尔 | false | 读日志后true，不能重复领奖 | false |
| helped | 布尔 | false | 首次完成帮工后true，阻止再领钱 | false |
| ticket | 布尔 | false | 付款后true，阻止重复买票 | false |

只有选项成功转移时执行效果，入口台词没有发奖/扣钱。打招呼只在开场，不能反复回到开场刷好感。道歉需coins≥1，原子扣1并加1信任；买票需coins≥2且ticket=false，原子扣2并设ticket=true。帮助需helped=false，设标记并加1钱和1信任。没有退款、卖票、战斗或外部变量变化。

显示“普通船票两枚”只是价格说明，不代表已经扣款。出示票仅验票，ticket作为已购标记保留。买票后仍可调查或搜救，先前票款不退款；离开也不会自动返还补偿或票款。

## 4. 节点图与完整对白

```mermaid
flowchart LR
  A[到达 arrival] -->|打招呼| K[灯下 keeper]
  A -->|质问| W[争执 warning]
  A --> R[回镇 end_return]
  W -->|道歉赔钱 或不道歉| K
  W --> R
  K --> D[码头 dock]
  K --> S[旧棚 shed]
  K --> B[河岸 riverbank]
  K --> G[船边 gate]
  K --> R
  D -->|一次性帮工 或返回| K
  S -->|读日志| L[日志发现 log_read]
  L -->|返回| K
  S -->|暂不查看| K
  B --> K
  B --> R
  G -->|买票一次| G
  G -->|返回灯下| K
  G -->|线索 帮工 信任满足| J[联合搜救 end_rescue]
  G -->|已有船票| C[普通渡河 end_cross]
  G --> R
```

循环用于查看线索、帮工与准备选择；gate的买票自环只允许一次。下列条件是执行前AND条件，效果按顺序原子提交。

### arrival｜旁白

> 雨把渡口的木牌敲得作响。最后一班船还没解缆，船夫正把一只歪斜的灯挂回桩上。你想去对岸，也看见岸边贴着一张寻人告示。

| 选项ID | 完整选项文字 | 可用条件 | 效果 | 下一节点 |
|---|---|---|---|---|
| greet | 先扶住灯桩，问一声今晚还能过河吗。 | 无条件 | trust add 1 | keeper |
| accuse | 指着告示质问：有人没回来，你还照常开船？ | 无条件 | 无 | warning |
| arrival_leave | 水势太急，今晚先退回镇里。 | 无条件 | 无 | end_return |

### warning｜船夫

> “你可以怀疑我。”船夫把灯拧正，“但别把我没做过的事当成答案。要查就查，要过河就按规矩来。”

| 选项ID | 完整选项文字 | 可用条件 | 效果 | 下一节点 |
|---|---|---|---|---|
| apologize | 承认话说重了，赔一枚铜钱补破灯罩。 | coins gte 1 | coins add -1；trust add 1 | keeper |
| defiant | 不道歉，但愿意先听清渡口的规矩。 | 无条件 | 无 | keeper |
| warning_leave | 今晚不再争执，回镇里。 | 无条件 | 无 | end_return |

### keeper｜船夫

> “普通船票两枚铜钱。”船夫望向上游，“告示上的事我还在查，天黑后一个人顾不过来。你要做什么，先说清楚。”

| 选项ID | 完整选项文字 | 可用条件 | 效果 | 下一节点 |
|---|---|---|---|---|
| visit_dock | 去码头看看有什么能帮忙。 | 无条件 | 无 | dock |
| visit_shed | 去旧棚查看留下的东西。 | 无条件 | 无 | shed |
| visit_riverbank | 先看一眼河水和系船的位置。 | 无条件 | 无 | riverbank |
| go_gate | 回到船边，决定是否过河或提议搜救。 | 无条件 | 无 | gate |
| keeper_leave | 先回镇里，暂时结束今晚的交谈。 | 无条件 | 无 | end_return |

### dock｜船夫

> 灯下有一块通往渡船的跳板。钉桩与绳索由船夫负责，他把帮工的报酬单独装在小袋里。

| 选项ID | 完整选项文字 | 可用条件 | 效果 | 下一节点 |
|---|---|---|---|---|
| help | 帮他固定跳板，收下一枚帮工钱。 | helped eq false | helped set true；coins add 1；trust add 1 | keeper |
| dock_back | 回到灯下。 | 无条件 | 无 | keeper |

### shed｜旁白

> 旧棚的航行日志放在干燥的木箱上。棚门朝着渡口，灯光照得到返回的小路。

| 选项ID | 完整选项文字 | 可用条件 | 效果 | 下一节点 |
|---|---|---|---|---|
| read_log | 翻开日志，查看最后一页。 | clue eq false | clue set true | log_read |
| shed_back | 暂时不看，回去找船夫。 | 无条件 | 无 | keeper |

### log_read｜旁白

> 末页记着：失踪者曾往上游旧系船点走去。你现在有了可向船夫说明的具体方向；这仍只是线索，不是已经找到人。

| 选项ID | 完整选项文字 | 可用条件 | 效果 | 下一节点 |
|---|---|---|---|---|
| log_back | 带着这条线索回到灯下。 | 无条件 | 无 | keeper |

### riverbank｜旁白

> 河面比岸上看起来更急。普通渡船横向过河；若要沿岸搜寻，需要熟悉系船点的人和稳固的跳板。这里没有新的日志线索。

| 选项ID | 完整选项文字 | 可用条件 | 效果 | 下一节点 |
|---|---|---|---|---|
| bank_back | 记住水势，回到灯下。 | 无条件 | 无 | keeper |
| bank_leave | 不冒险，回镇里。 | 无条件 | 无 | end_return |

### gate｜船夫

> “买票只是普通渡河。若要一起找人，我需要能定位的线索，也需要一个肯搭把手、说话算数的人。”他把决定留给你。

| 选项ID | 完整选项文字 | 可用条件 | 效果 | 下一节点 |
|---|---|---|---|---|
| rescue | 拿出日志线索，提议和船夫一起沿岸搜救。 | clue eq true 且 helped eq true 且 trust gte 2 | 无 | end_rescue |
| buy_pass | 花两枚铜钱买一张普通船票。 | coins gte 2 且 ticket eq false | coins add -2；ticket set true | gate |
| cross | 出示已买的船票，乘船去对岸。 | ticket eq true | 无 | end_cross |
| gate_back | 还没决定，先回灯下。 | 无条件 | 无 | keeper |
| gate_leave | 暂时结束今晚的行动，回镇里。 | 无条件 | 无 | end_return |

### end_rescue｜船夫

> “跳板是你帮我固定的，日志也给了我们方向。”船夫提起灯，“联合搜救不另收费；若你已买普通船票，票款不退，也不影响这次沿岸行动。”你们带灯出发。搜救已开始，失踪者尚未找到。

终局ID：`joint_search`，到此停止。

### end_cross｜旁白

> 船夫收看你的船票，撑船驶向对岸。你完成了普通渡河；告示上的失踪事件没有因此解决。

终局ID：`ordinary_crossing`，到此停止。

### end_return｜旁白

> 你退回镇里，把未完成的事留待天亮。已付的灯罩补偿或船票钱不自动退还；这不是调查成功的结局。

终局ID：`return_to_town`，到此停止。

## 5. 结局条件、路径与状态账本

- joint_search（联合搜救）：clue=true、helped=true且trust≥2；不要求有票，也不额外收费。仅代表开始搜寻，不是保证找到失踪者。
- ordinary_crossing（普通渡河）：ticket=true；失踪事件未解决。
- return_to_town（暂退回镇）：各退出选项可达，无额外条件；已付钱不自动退还。

可执行见证路径与12个对照均从相同初值运行，详见JSON。关键三条如下：

| 结局 | 选项序列 | 最终coins/trust/clue/helped/ticket |
|---|---|---|
| joint_search | greet → visit_dock → help → visit_shed → read_log → log_back → go_gate → rescue | 3/2/true/true/false |
| ordinary_crossing | greet → go_gate → buy_pass → cross | 0/1/false/false/true |
| return_to_town | arrival_leave | 2/0/false/false/false |

联合搜救账本：初始2钱/0信任；greet后2/1；help后3/2并helped=true；read_log仅设clue=true；rescue不扣钱，最终3/2，ticket=false。

普通渡河账本：初始2钱，greet不改钱，buy_pass扣2并ticket=true，cross不再扣费，最终0钱/1信任。说重话后道歉会先赔1，剩1无法直接买2钱船票；此时仍可返回帮工获得1，不能把“当前买不了”误称整局死路。

## 6. 指定路径核对

| 场景 | 状态 | 结局/阻挡点 | 最终钱/信任 | 关键标记 |
|---|---|---|---|---|
| joint_search | ended | joint_search | 3/2 | clue=true, helped=true, ticket=false |
| ordinary_crossing | ended | ordinary_crossing | 0/1 | clue=false, helped=false, ticket=true |
| return_immediately | ended | return_to_town | 2/0 | clue=false, helped=false, ticket=false |
| rude_but_paid | ended | ordinary_crossing | 1/1 | clue=false, helped=true, ticket=true |
| insufficient_coins | blocked | buy_pass | 1/1 | clue=false, helped=false, ticket=false |
| repeat_help | blocked | help | 3/2 | clue=false, helped=true, ticket=false |
| repeat_purchase | blocked | buy_pass | 0/1 | clue=false, helped=false, ticket=true |
| missing_clue | blocked | rescue | 3/2 | clue=false, helped=true, ticket=false |
| missing_trust | blocked | rescue | 3/1 | clue=true, helped=true, ticket=false |
| leave_after_purchase | ended | return_to_town | 0/1 | clue=false, helped=false, ticket=true |
| menu_return | ended | return_to_town | 2/1 | clue=false, helped=false, ticket=false |
| search_after_purchase | ended | joint_search | 1/2 | clue=true, helped=true, ticket=true |

重复帮工与重复购票是**该指定序列被阻止**，并不表示对话锁死：dock仍可返回，gate仍可出示已买票或离开。blocked不执行效果，金钱不变。缺线索/信任时rescue不可执行，但仍有调查、买票或离开的路径。

信任阈值作用：礼貌招呼+帮助=2可搜救；质问后坚持不道歉+帮助=1，即使有线索也不能搜救，但能普通渡河。道歉不是免费抹平后果：它赔1钱，改变后续是否需要先帮工才能买票。

## 7. 遍历结论与交接

本例在初值和固定模型下完成159个状态遍历，3结局全部可达，无不可达节点、从未可用的选项、意外无选项状态或可达效果越界；每个可达状态至少有某条路径到结局。菜单存在可无限返回的合法选择，因此**不保证任意选择序列都自动终止**。

所有对白/选项集中在本JSON的zh-CN文本表，稳定文本ID可用于后续翻译。当前没有其他语言、不宣称已翻译。引擎中需另实现选项过滤、点击期间禁止重复提交、原子状态更新、文本显示、存档与重开；本包没有做这些实际运行时集成。

首次生成仍须检查人设、取证顺序、重复节点台词和费用提示。逻辑检查无法评价文学质量。验收范围见rain-ferry-验收.md。
