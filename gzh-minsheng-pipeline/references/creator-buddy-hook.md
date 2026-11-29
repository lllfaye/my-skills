# creator-buddy 钩子补丁（会被覆盖，需重放）

## 为什么会丢

`~/.codebuddy/skills/creator-buddy/` 是 skills-manager 管理的**导入型**技能
（registry 里 `source.type = import`）。从 GitHub 重新导入时，整个目录被替换，
本地补丁全部失效。

好消息是：**丢了不影响写作**。本 skill 是独立的一级技能，用户说「写第 N 篇」
会直接触发它，不依赖 creator-buddy。钩子只是让「调用 creator-buddy 时顺带想起写作用它」。

## 重放方式

```bash
python3 scripts/install_hook.py
```

脚本是幂等的：已经有钩子就跳过，没有就插入。跑完会打印结果。

## 补丁内容（三处，共 12 行）

### 1. `SKILL.md` 的 metadata.routes 末尾

```yaml
    - ../gzh-minsheng-pipeline   # 写作流水线，见正文开头「写作类任务必读」
```

### 2. `SKILL.md` 正文开头，`# Creator Buddy 总控 Skill` 之后

```markdown
## ⚠️ 写作类任务：必须同时加载 gzh-minsheng-pipeline

只要用户要**写、改、排版公众号文章**（「写第 N 篇」「开始写 Dxx」「这篇文章改一下」「出封面」等），除了本文的检索能力，**必须同时读取并执行**：

```
../gzh-minsheng-pipeline/SKILL.md
```

那份 Skill 固化了这个账号的全部硬性要求：标题不进正文、不用表格、封面只回答标题问的那一个问题、封面自动出、全国框架+成都落地、发布前四项核对。**写作规范以它为准，不以本文为准。**

本 Skill 负责上游（找选题、看同题爆款、查赛道数据），那份负责下游（成稿、排版、封面）。两者同时在场，不要只用其中一个。
```

### 3. `LOCAL-CHANGES.md`

在文件末尾追加一节，记录本次补丁的时间与内容，方便下次对比。

---

## 判断标准

如果你只想记一条：**只要有 `gzh-minsheng-pipeline` 这个技能在，写作规矩就不会丢。**
creator-buddy 的钩子丢了，最多是「调用 creator-buddy 时没自动想起用新技能」，
下次你说「写第 8 篇」，新技能照样会自己触发。
