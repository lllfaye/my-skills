#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给 creator-buddy 重放「写作分支由 gzh-mine 独占」钩子。

creator-buddy 是导入型技能，重新导入会覆盖本地补丁。本脚本幂等：
钩子已是新版就跳过，是旧版就升级，没有就插入。任何时候跑都安全。

用法：
    python3 install_hook.py [--check]

    --check  只检查，不改文件。退出码 0 = 新版钩子齐全
"""

import os
import sys

# creator-buddy 可能存在于三处：skills-manager 主库（WorkBuddy 经软链读这里）、
# WorkBuddy 部署目录、CodeBuddy 部署目录。改主库最有效，其余顺带补。
CANDIDATES = [
    os.path.expanduser('~/.skills-manager/skills/creator-buddy'),
    os.path.expanduser('~/.workbuddy/skills/creator-buddy'),
    os.path.expanduser('~/.codebuddy/skills/creator-buddy'),
]

MARK_V1 = '写作类任务：必须同时加载 gzh-mine'
MARK_V2 = '写作分支由 gzh-mine 独占'

ROUTE = '    - ../gzh-mine   # 写作流水线，见正文开头「写作分支由 gzh-mine 独占」\n'

# 旧版钩子原文，用于原地升级
HOOK_V1 = '''## ⚠️ 写作类任务：必须同时加载 gzh-mine

只要用户要**写、改、排版公众号文章**（「写第 N 篇」「开始写 Dxx」「这篇文章改一下」「出封面」等），除了本文的检索能力，**必须同时读取并执行**：

```
../gzh-mine/SKILL.md
```

那份 Skill 固化了这个账号的全部硬性要求：标题不进正文、不用表格、封面只回答标题问的那一个问题、封面自动出、全国框架+成都落地、发布前四项核对。**写作规范以它为准，不以本文为准。**

本 Skill 负责上游（找选题、看同题爆款、查赛道数据），那份负责下游（成稿、排版、封面）。两者同时在场，不要只用其中一个。

'''

HOOK_V2 = '''## ⚠️ 写作分支由 gzh-mine 独占（本技能只做检索）

只要用户要**写、改、排版公众号文章**（「写第 N 篇」「开始写 Dxx」「这篇文章改一下」「出封面」等），**必须读取并执行**：

```
../gzh-mine/SKILL.md
```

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

'''

CHANGELOG = '''
## 9. 写作钩子升到 v2：从「同时加载」改为「写作分支独占」

`python3 ~/.skills-manager/skills/gzh-mine/scripts/install_hook.py`

v1 只说了「必须同时加载 gzh-mine」，没说本技能那四个写作分支要停用，
结果两边同时在场时模型会挑看起来更专业的那条执行。
v2 补上禁用清单与检索白名单。旧版钩子会被原地替换。
'''


def patch_one(skill_md, check_only):
    """返回 (状态字符串, 是否需要改)"""
    if not os.path.exists(skill_md):
        return None, False

    text = open(skill_md, encoding='utf-8').read()
    has_v2 = MARK_V2 in text
    has_route = '../gzh-mine' in text

    if check_only:
        return ('v2 在' if has_v2 else 'v2 缺', has_route), False

    if has_v2 and has_route:
        return ('已是 v2，跳过', True), False

    changed = []
    if not has_v2:
        if HOOK_V1 in text:
            text = text.replace(HOOK_V1, HOOK_V2, 1)
            changed.append('v1→v2 升级')
        elif '# Creator Buddy 总控 Skill\n' in text:
            anchor = '# Creator Buddy 总控 Skill\n'
            text = text.replace(anchor, anchor + '\n' + HOOK_V2, 1)
            changed.append('新插入')
        elif '再调用本仓库里的分支 Skill 或脚本完成搜索、分析和报告生成。\n' in text:
            anchor = '再调用本仓库里的分支 Skill 或脚本完成搜索、分析和报告生成。\n'
            text = text.replace(anchor, anchor + '\n' + HOOK_V2, 1)
            changed.append('新插入')
        else:
            return ('找不到锚点，需手动', False), False

    if not has_route:
        anchor = '    - gzh-Skills/baokuan-article-analysis\n'
        if anchor in text:
            text = text.replace(anchor, anchor + ROUTE, 1)
            changed.append('补 routes')
        else:
            changed.append('routes 锚点缺失（不影响写作）')

    open(skill_md, 'w', encoding='utf-8').write(text)
    return ('；'.join(changed) or '无变化', True), True


def main():
    check_only = '--check' in sys.argv
    touched = 0
    seen = set()
    missing = []

    for root in CANDIDATES:
        if not os.path.isdir(root):
            continue
        skill_md = os.path.join(root, 'SKILL.md')
        real = os.path.realpath(skill_md)
        if real in seen:          # 软链重复，同一个文件只处理一次
            continue
        seen.add(real)
        state, did_change = patch_one(skill_md, check_only)
        if state is None:
            continue
        flag = '✓' if did_change else '·'
        print(f'{flag} {root}')
        print(f'    {state[0]} / routes {"在" if state[1] else "缺"}')
        if did_change:
            touched += 1
        if check_only and not (state[0] == 'v2 在' and state[1]):
            missing.append(root)

    if check_only:
        return 0 if not missing else 1

    # 记一笔
    changes = os.path.join(CANDIDATES[0], 'LOCAL-CHANGES.md')
    if touched and os.path.exists(changes):
        log = open(changes, encoding='utf-8').read()
        if '写作钩子升到 v2' not in log:
            open(changes, 'a', encoding='utf-8').write('\n---\n' + CHANGELOG)
            print('✓ 已写入 LOCAL-CHANGES.md')

    print(f'完成，改动 {touched} 份。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
