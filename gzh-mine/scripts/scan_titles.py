#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批量扫标题的合规风险。

用法：
    python3 scan_titles.py 办事说明白-定位与90天发布计划.md
    python3 scan_titles.py 已发布标题.md        # 用 ## 标题候选 + 编号列表写即可

支持两类来源：
  1. 选题表行  | D12 | 社保 | 标题 |      或  | D61 | 标题 |
  2. 编号列表  ## 标题候选 下面的 1. xxx / 2、xxx
只有红线算「必须改」，黄线和标题敏感词算「看一眼」。
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import risk_words

CJK = re.compile(r'[\u4e00-\u9fff]')
COLLECTIONS = {'社保', '医保', '公积金', '补贴'}


def from_table(text):
    out = []
    for line in text.split('\n'):
        if not re.match(r'^\|\s*D\d+\s*\|', line):
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) == 2:
            out.append(cells[1])
        elif len(cells) >= 3 and cells[1] in COLLECTIONS:
            tail = [c for c in cells[2:] if c]
            if tail:
                out.append(tail[-1])
    return out


def from_list(text):
    out = []
    for line in text.split('\n'):
        m = re.match(r'^\s*\d+[.、)]\s*(.+)$', line.strip())
        if m:
            out.append(m.group(1).strip())
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    text = open(sys.argv[1], encoding='utf-8').read()
    titles = from_table(text)
    # 编号列表只在文章格式（有「## 标题候选」）时才当标题，避免把正文里的编号条目算进来
    if '## 标题候选' in text:
        titles += from_list(text)

    seen, rows = set(), []
    for t in titles:
        if t and t not in seen:
            seen.add(t)
            rows.append(t)

    if not rows:
        print('没找到标题，检查文件格式')
        sys.exit(2)

    red_n = 0
    print(f'\n扫描 {len(rows)} 条标题')
    print('─' * 60)
    for t in rows:
        r, y, o = risk_words.scan(t, title_mode=True)
        n = len(CJK.findall(t))
        flags = []
        if r:
            flags.append('红线:' + '/'.join(r))
            red_n += 1
        if y:
            flags.append('黄线:' + '/'.join(y))
        if o:
            flags.append('敏感:' + '/'.join(o))
        if n > 22:
            flags.append(f'{n}字超长')
        if flags:
            print(f' ! {t}')
            print(f'   → {"；".join(flags)}')
    print('─' * 60)
    print(f'共 {len(rows)} 条，红线 {red_n} 条\n')
    sys.exit(1 if red_n else 0)


if __name__ == '__main__':
    main()
