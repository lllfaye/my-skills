# JSON分支检查器：模型与格式

Python3标准库，入口scripts/check_dialogue.py。输入schema为gameskill-dialogue-1。templates/dialogue.json是最小有效输入，examples/rain-ferry.json为完整案例。不是Ink/Yarn或引擎对话运行时。

## 数据约定

- start：已有节点ID。nodes为2至64个节点，每个有唯一id、speaker角色ID、line文本ID。
- characters：非空对象，角色ID映射到显示名。
- default_locale必须存在于locales。locales为语言到文本表的映射，每条引用在每个提供的语言表里都必须有非空文本；不会隐式回退或假装已翻译。检查器只核对引用，不评估语言质量。
- variables：最多8个变量，只支持bool和有界int。int必须有min/max/initial，范围位于[-1000,1000]且max-min≤20；bool必须有布尔initial。布尔不当整数用。可无变量。
- 非终局节点有1至12个choices，不能有next或节点入口effects。终局节点有唯一非空ending，不能同时有choices。
- choice含全图唯一id、text文本ID、to目标节点ID、conditions列表和effects列表。空条件列表表示无条件；不存在的选择或目标引用会拒绝。
- conditions是AND列表；每项var/op/value。支持eq/ne/gt/gte/lt/lte，布尔仅eq/ne且比较布尔，整数仅比较整数。无OR、嵌套表达式、字符串变量、脚本函数或eval。
- effects按顺序计算，每项var/op/value；set设置同类型且在域内的值，add仅支持整数增量。效果写在成功选择上，节点重访本身不执行效果。
- scenarios是非空对象，名称映射到全局选项ID序列，允许空序列，最多1000步。每一步仍须属于当前节点且条件满足，不能因ID存在就跨节点选它。
- 其他额外字段（如title）不参与逻辑；添加自定义字段不能自动实现新机制。

## 指定路径

从声明初值与start开始。先检查当前节点、选择所属和条件，再在临时状态按顺序执行全部效果。任何效果越界则effect_error，原状态完全保留，不部分扣款；不静默夹紧到边界。成功后一次提交并跳转。被禁选择返回blocked且状态不变；序列耗尽但未到结局返回incomplete。到达结局后ended，若序列还有后续步骤则停止并报告unused_choices，不解释成继续游戏。

新调用总是新开局，不实现存档、跨会话好感、外部任务、随机或UI。重访效果是否一次性必须用显式变量条件保证。

## 状态遍历

按(当前节点,所有声明变量值)广度优先遍历，逐条件与效果建立实际状态边，保留结局的一个最短选择见证。默认最多20000状态；--max-states可设1至20000。到上限返回search_limit，all_states_have_some_ending=null，不能称为完整覆盖。

遍历完成后输出可达/不可达结局、节点和从未满足条件的选项；报告没有可用选项的dead_end_states、可达的effect_errors。再从结局状态反向标记：all_states_have_some_ending表示“每个可达状态至少有某条路通向结局”。它不表示每个选项都可执行，不表示没有循环，也不证明任意选择序列必然结束。无选项死路与有选项却困在封闭循环的状态区域分别报告，后者反映在states_without_ending_count中。

变量是有限域，达到complete时可按模型解释为此初始状态下遍历完成，不包括任意修改初值的存档或外部状态。逻辑校验仍不证明对白、交易提示或人设正确，文字要独立审查。

## 命令与文件

在技能根目录：
`python3 scripts/check_dialogue.py examples/rain-ferry.json`
`python3 scripts/check_dialogue.py --self-test`
`python3 scripts/check_dialogue.py examples/rain-ferry.json --out ./result.json`

--out默认拒绝覆盖；明确更新输出时用--overwrite。输入与输出不得为同一路径，即使显式覆盖也拒绝，以免破坏输入。出错返回非零。不联网、不安装依赖。宿主工作目录可能漂移，实际执行前从安装位置解析脚本与输入路径。
