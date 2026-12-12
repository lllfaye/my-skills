#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给 creator-buddy 重放「以 gzh-mine 为准」钩子（可选，不是生效前提）。

creator-buddy 是导入型技能，重新导入会覆盖本地补丁。本脚本幂等：
钩子是当前版本就跳过，是旧版本就整块替换，没有就插入。任何时候跑都安全。

**这个钩子只是加强手段。** gzh-mine 本身是独立技能，说「写第 N 篇」
会直接触发它；钩子的作用只是保证从 creator-buddy 那边进来时，
也能读到 gzh-mine 的覆盖规则。

用法：
    python3 install_hook.py [--check]

    --check  只检查，不改文件。退出码 0 = 当前版本钩子齐全
"""

import os
import re
import sys

# creator-buddy 可能存在于三处：skills-manager 主库（WorkBuddy 经软链读这里）、
# WorkBuddy 部署目录、CodeBuddy 部署目录。改主库最有效，其余顺带补。
CANDIDATES = [
    os.path.expanduser('~/.skills-manager/skills/creator-buddy'),
    os.path.expanduser('~/.workbuddy/skills/creator-buddy'),
    os.path.expanduser('~/.codebuddy/skills/creator-buddy'),
]

MARK = '给「办事说明白」写稿：以 gzh-mine 为准'

ROUTE = '    - ../gzh-mine   # 账号覆盖层，见正文开头「以 gzh-mine 为准」\n'

HOOK = '''## ⚠️ 给「办事说明白」写稿：以 gzh-mine 为准（本技能只做能力层）

本文提供的是**通用能力与工艺**，不是这个号的写法。只要用户要给「办事说明白」写、改、排版公众号文章（「写第 N 篇」「开始写 Dxx」「这篇改一下」「出封面」等），必须先读取并执行：

```
../gzh-mine/SKILL.md
```

那份 Skill 是**账号级覆盖层**，逐项覆盖本文的通用默认值：字数 900–1400、单段 ≤90 字、标题「先准确，再扎心」、封面深蓝底 + 2–4 字、排版固定模板、发布前四项核对、违规词自查、成稿存草稿箱。**冲突时以它为准，不以本文为准。**

本文在这个流程里的分工：

| 本文提供 | 本文不做 |
|---|---|
| 检索分支：`xhs-hotnotes`、`global-content-search`、`gzh-explosive-content-detector`、`baokuan-article-analysis` | 替这个号定标题 |
| 正文结构、去 AI 腔手法（`gzh-longform-writer`） | 定字数与章节厚度 |
| Markdown→内联 HTML 的转换手法（`space-wechat-layout`） | 定视觉风格与模板 |
| 出图调用、2.35:1 安全区算法（`space-gzh-cover`） | 定封面文案与维度 |

一句话：**本文出能力，gzh-mine 出标准和数值。**

'''

# 匹配任意版本的旧钩子：以 "## ⚠️ … gzh-mine …" 开头，到下一个二级标题之前
BLOCK_RE = re.compile(r'^## ⚠️[^\n]*gzh-mine[^\n]*\n[\s\S]*?(?=^## |\Z)', re.M)

CHANGELOG = '''
## 10. 写作钩子升到 v3：从「分支禁用」改为「能力层 / 覆盖层分工」

`python3 ~/.skills-manager/skills/gzh-mine/scripts/install_hook.py`

v2 把本文四个写作分支列为禁用，等于让 gzh-mine 重写一套方法论，与
「不重复造轮子」冲突。v3 改成：本文出能力与工艺，gzh-mine 出参数与标准，
冲突时以 gzh-mine 为准。旧版（v1 / v2）钩子会被整块替换。
'''


def patch_one(skill_md, check_only):
    """返回 (状态文字, 是否已改)"""
    if not os.path.exists(skill_md):
        return None, False

    text = open(skill_md, encoding='utf-8').read()
    has_current = MARK in text
    has_route = '../gzh-mine' in text

    if check_only:
        return ('当前版本在' if has_current else '当前版本缺', has_route), False

    if has_current and has_route:
        return ('已是最新，跳过', True), False

    changed = []
    if not has_current:
        m = BLOCK_RE.search(text)
        if m:
            text = text[:m.start()] + HOOK + text[m.end():]
            changed.append('旧钩子整块替换')
        else:
            anchor = '# Creator Buddy 总控 Skill\n'
            if anchor not in text:
                return ('找不到锚点，需手动', False), False
            text = text.replace(anchor, anchor + '\n' + HOOK, 1)
            changed.append('新插入')

    if not has_route:
        anchor = '    - gzh-Skills/baokuan-article-analysis\n'
        if anchor in text:
            text = text.replace(anchor, anchor + ROUTE, 1)
            changed.append('补 routes')
        else:
            changed.append('routes 锚点缺失（不影响写作）')

    open(skill_md, 'w', encoding='utf-8').write(text)
    return ('；'.join(changed), True), True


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
        print(f'{"✓" if did_change else "·"} {root}')
        print(f'    {state[0]} / routes {"在" if state[1] else "缺"}')
        if did_change:
            touched += 1
        if check_only and not (state[0] == '当前版本在' and state[1]):
            missing.append(root)

    if check_only:
        return 0 if not missing else 1

    changes = os.path.join(CANDIDATES[0], 'LOCAL-CHANGES.md')
    if touched and os.path.exists(changes):
        log = open(changes, encoding='utf-8').read()
        if '写作钩子升到 v3' not in log:
            open(changes, 'a', encoding='utf-8').write('\n---\n' + CHANGELOG)
            print('✓ 已写入 LOCAL-CHANGES.md')

    print(f'完成，改动 {touched} 份。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
