#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给 creator-buddy 重放「写作流水线」钩子。

creator-buddy 是导入型技能，重新导入会覆盖本地补丁。
本脚本幂等：有钩子就跳过，没有就插入。任何时候跑都安全。

用法：
    python3 install_hook.py [--check]

    --check  只检查有没有钩子，不改文件
"""

import os
import sys

BUDDY = os.path.expanduser('~/.codebuddy/skills/creator-buddy')
SKILL = os.path.join(BUDDY, 'SKILL.md')
CHANGES = os.path.join(BUDDY, 'LOCAL-CHANGES.md')

MARK = '写作类任务：必须同时加载 gzh-minsheng-pipeline'

HOOK = '''## ⚠️ 写作类任务：必须同时加载 gzh-minsheng-pipeline

只要用户要**写、改、排版公众号文章**（「写第 N 篇」「开始写 Dxx」「这篇文章改一下」「出封面」等），除了本文的检索能力，**必须同时读取并执行**：

```
../gzh-minsheng-pipeline/SKILL.md
```

那份 Skill 固化了这个账号的全部硬性要求：标题不进正文、不用表格、封面只回答标题问的那一个问题、封面自动出、全国框架+成都落地、发布前四项核对。**写作规范以它为准，不以本文为准。**

本 Skill 负责上游（找选题、看同题爆款、查赛道数据），那份负责下游（成稿、排版、封面）。两者同时在场，不要只用其中一个。

'''

ROUTE = '    - ../gzh-minsheng-pipeline   # 写作流水线，见正文开头「写作类任务必读」\n'

CHANGELOG = '''
## 8. 写作流水线钩子（可重放）

`python3 ~/.codebuddy/skills/gzh-minsheng-pipeline/scripts/install_hook.py`

重新导入本技能后执行一次即可恢复。钩子内容见
`gzh-minsheng-pipeline/references/creator-buddy-hook.md`。
'''


def main():
    check_only = '--check' in sys.argv

    if not os.path.exists(SKILL):
        print(f'✗ 找不到 {SKILL}')
        return 1

    text = open(SKILL, encoding='utf-8').read()
    has_hook = MARK in text
    has_route = '../gzh-minsheng-pipeline' in text

    if check_only:
        print(f'钩子段落：{"在" if has_hook else "缺"}')
        print(f'routes 条目：{"在" if has_route else "缺"}')
        return 0 if (has_hook and has_route) else 1

    if has_hook and has_route:
        print('✓ 钩子已存在，跳过')
        return 0

    # 1. 插入正文小节：放在「你是创作者的全域内容搜索与运营分析总控」那一句之后
    if not has_hook:
        anchor = '再调用本仓库里的分支 Skill 或脚本完成搜索、分析和报告生成。\n'
        if anchor not in text:
            # 退回到一级标题之后
            anchor = '# Creator Buddy 总控 Skill\n'
            if anchor not in text:
                print('✗ 找不到插入锚点，请手动参照 references/creator-buddy-hook.md')
                return 1
            text = text.replace(anchor, anchor + '\n' + HOOK, 1)
        else:
            text = text.replace(anchor, anchor + '\n' + HOOK, 1)
        print('✓ 已插入钩子段落')

    # 2. 补 routes
    if not has_route:
        anchor = '    - gzh-Skills/baokuan-article-analysis\n'
        if anchor in text:
            text = text.replace(anchor, anchor + ROUTE, 1)
            print('✓ 已补 routes 条目')
        else:
            print('! routes 锚点没找到，跳过（不影响写作，只影响路由提示）')

    open(SKILL, 'w', encoding='utf-8').write(text)

    # 3. 记一笔
    if os.path.exists(CHANGES):
        log = open(CHANGES, encoding='utf-8').read()
        if '写作流水线钩子' not in log:
            open(CHANGES, 'a', encoding='utf-8').write('\n---\n' + CHANGELOG)
            print('✓ 已写入 LOCAL-CHANGES.md')

    print('完成。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
