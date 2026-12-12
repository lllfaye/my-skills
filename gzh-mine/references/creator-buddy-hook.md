# creator-buddy 钩子补丁（当前 v2：写作分支独占）

## 这个钩子解决什么

creator-buddy 里自带四个写作分支（长文 / 爆款标题 / 封面 / 排版），
它们是为科技、AI 自媒体号写的，与本号的字数、标题纪律、封面规格、版式全部冲突。

v1 的钩子只说「必须同时加载 gzh-mine」，没说那四个分支要停用。
结果两个技能同时在场时，模型会挑看起来更专业的那条执行——也就是 creator-buddy 那条。
v2 把这件事写死：**写作分支归 gzh-mine 独占，creator-buddy 只保留检索。**

## 为什么会丢

creator-buddy 是 skills-manager 管理的**导入型**技能。从 GitHub 重新导入时，
整个目录被替换，本地补丁全部失效。

丢了也不影响写作：本 skill 是独立的一级技能，说「写第 N 篇」会直接触发它。
钩子只是保证「从 creator-buddy 那边进入时，写作不会跑偏」。

## 重放方式

```bash
python3 ~/.skills-manager/skills/gzh-mine/scripts/install_hook.py          # 重放 / 升级
python3 ~/.skills-manager/skills/gzh-mine/scripts/install_hook.py --check  # 只查，0 = 齐全
```

脚本幂等，且会**自动把 v1 原地升级为 v2**。它依次尝试三处副本，
同一份文件（软链）只处理一次：

1. `~/.skills-manager/skills/creator-buddy` ← 主库，WorkBuddy 经软链读这里，改它最有效
2. `~/.workbuddy/skills/creator-buddy`
3. `~/.codebuddy/skills/creator-buddy`

> v1 的脚本只改 `~/.codebuddy/skills/creator-buddy`。skills-manager 接管之后
> 这个路径已经不是生效副本了，改它等于白改——这是换 v2 时顺手修掉的坑。

## 补丁内容

### 1. `SKILL.md` 的 `metadata.routes` 末尾

```yaml
    - ../gzh-mine   # 写作流水线，见正文开头「写作分支由 gzh-mine 独占」
```

### 2. `SKILL.md` 正文开头，`# Creator Buddy 总控 Skill` 之后

```markdown
## ⚠️ 写作分支由 gzh-mine 独占（本技能只做检索）

只要用户要**写、改、排版公众号文章**（「写第 N 篇」「开始写 Dxx」「这篇文章改一下」「出封面」等），**必须读取并执行**：

../gzh-mine/SKILL.md

那份 Skill 固化了这个账号的全部硬性要求：字数 900–1400、标题不进正文、不用表格、单段 ≤90 字、封面只回答标题问的那一个问题、封面自动出、全国框架+成都落地、发布前四项核对、违规词自查、成稿后存草稿箱。**写作规范以它为准，不以本文为准。**

**下面四个分支，在写这个号的稿子时一律不调用：**

| 禁用分支 | 原因 |
|---|---|
| `gzh-Skills/gzh-longform-writer` | 1500–4000 字，与本号 900–1400 冲突 |
| `gzh-Skills/baokuan-title-generator` | 科技类爆款标题方法论，会把政策标题拽向违规词红线 |
| `gzh-Skills/space-gzh-cover` | AI 产品信息图风格，与本号深蓝底封面不是同一维度 |
| `gzh-Skills/space-wechat-layout` | 另有版式，与本号模板不兼容 |

**能用的是检索部分**：`xhs-hotnotes`、`global-content-search`、`gzh-explosive-content-detector`、`baokuan-article-analysis`。产出按 gzh-mine 第十二节的「选题简报」规格落盘，只给标题级事实，不给写法。

两者同时在场时：**上游查（本技能），下游写（gzh-mine）**，不要混着写。
```

### 3. `LOCAL-CHANGES.md`（可选）

有就追加一节，记下补丁时间与版本，方便下次对比。

---

## 判断标准

只记一条：**只要 `gzh-mine` 在，写作规矩就不会丢。**
钩子的作用是把「从 creator-buddy 进入」这条路径也堵上，不让那四个分支插进来。
