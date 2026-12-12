# creator-buddy 钩子补丁（当前 v3：能力层 / 覆盖层分工）

## 先说清楚：钩子是可选的

gzh-mine 是独立的一级技能，说「写第 N 篇」会直接触发它，**不依赖这个钩子**。

钩子只解决一种情况：用户先说「用 creator-buddy 查一下爆款」，creator-buddy 先进了上下文，
而 gzh-mine 还没进。这时没有任何机制会让 creator-buddy 自己想起「这个号有覆盖规则」——
它的字面里根本没提这件事。钩子就是把这一句补进去。

**但优先级不靠钩子成立。** 真正的机制在 gzh-mine 自己的「零、开工前必读」：
声明式优先级 + 具体性优势 + 写稿前自检。钩子只是把「从 L0 侧进入」这条路径也覆盖上。

## 三个版本的演进，以及为什么 v2 是错的

| 版本 | 钩子说什么 | 问题 |
|---|---|---|
| v1 | 「必须同时加载 gzh-mine」 | 没说清两边冲突时听谁的，模型会挑更花哨的那条 |
| v2 | 「四个写作分支一律禁用」 | **过度了**。等于让 gzh-mine 重写一套方法论，与「不重复造轮子」冲突 |
| v3 | 「本文出能力，gzh-mine 出标准和数值」 | 保留工艺借用，只覆盖参数与目标函数 |

v2 的错误值得记下来：为了「干净」而禁用整条分支，结果是 gzh-mine 得自己重新实现
字数控制、结构、去 AI 腔、排版转换、出图——那才是真的重复造轮子。
正确的做法是**覆盖参数，不是禁用分支**。

## 为什么会被覆盖

creator-buddy 是 skills-manager 管理的**导入型**技能。从 GitHub 重新导入时，
整个目录被替换，本地补丁全部失效。

## 重放方式

```bash
python3 ~/.skills-manager/skills/gzh-mine/scripts/install_hook.py          # 重放 / 升级
python3 ~/.skills-manager/skills/gzh-mine/scripts/install_hook.py --check  # 只查，0 = 当前版本
```

脚本幂等，且能把**任意旧版本**（v1 / v2）整块替换成 v3——它用正则匹配
「以 `## ⚠️ … gzh-mine …` 开头、到下一个二级标题之前」的整段，不依赖旧文本逐字一致。

它依次尝试三处副本，同一份文件（软链）只处理一次：

1. `~/.skills-manager/skills/creator-buddy` ← 主库，WorkBuddy 经软链读这里，改它最有效
2. `~/.workbuddy/skills/creator-buddy`
3. `~/.codebuddy/skills/creator-buddy`

> v1 的脚本只改 `~/.codebuddy/skills/creator-buddy`。skills-manager 接管之后
> 这个路径已经不是生效副本了，改它等于白改——这是换 v2 时顺手修掉的坑。

## 补丁内容

### 1. `metadata.routes` 末尾

```yaml
    - ../gzh-mine   # 账号覆盖层，见正文开头「以 gzh-mine 为准」
```

### 2. `SKILL.md` 正文开头，`# Creator Buddy 总控 Skill` 之后

```markdown
## ⚠️ 给「办事说明白」写稿：以 gzh-mine 为准（本技能只做能力层）

本文提供的是**通用能力与工艺**，不是这个号的写法。只要用户要给「办事说明白」写、改、排版公众号文章（「写第 N 篇」「开始写 Dxx」「这篇改一下」「出封面」等），必须先读取并执行：

../gzh-mine/SKILL.md

那份 Skill 是**账号级覆盖层**，逐项覆盖本文的通用默认值：字数 900–1400、单段 ≤90 字、标题「先准确，再扎心」、封面深蓝底 + 2–4 字、排版固定模板、发布前四项核对、违规词自查、成稿存草稿箱。**冲突时以它为准，不以本文为准。**

本文在这个流程里的分工：

| 本文提供 | 本文不做 |
|---|---|
| 检索分支：`xhs-hotnotes`、`global-content-search`、`gzh-explosive-content-detector`、`baokuan-article-analysis` | 替这个号定标题 |
| 正文结构、去 AI 腔手法（`gzh-longform-writer`） | 定字数与章节厚度 |
| Markdown→内联 HTML 的转换手法（`space-wechat-layout`） | 定视觉风格与模板 |
| 出图调用、2.35:1 安全区算法（`space-gzh-cover`） | 定封面文案与维度 |

一句话：**本文出能力，gzh-mine 出标准和数值。**
```

### 3. `LOCAL-CHANGES.md`（可选）

有就追加一节，记下补丁时间与版本，方便下次对比。

---

## 判断标准

只记一条：**只要 `gzh-mine` 在，写作规矩就不会丢。**
钩子的作用是让「从 creator-buddy 进入」也读到覆盖规则，而不是把那边封掉。
