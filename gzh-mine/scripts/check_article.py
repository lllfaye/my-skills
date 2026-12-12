#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公众号稿件自动检查。

用法：
    python3 check_article.py 文章/D08-xxx.md [附件/D08-xxx-排版.html]

检查 md 与 html 是否满足本账号的硬性要求。全部通过退出码 0，否则 1。
只做客观判断（字数、结构、禁用写法），不做文风评价。
"""

import os
import re
import sys
import glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import risk_words

CJK = re.compile(r'[\u4e00-\u9fff]')
AI_WORDS = ['本质上', '说白了', '换句话说', '值得注意的是', '综上所述', '笔者认为']
MAX_PARA = 90
SUMMARY_LIMIT = 100   # 微信上限 128，留余量
WORD_MIN, WORD_MAX = 900, 1400

results = []


def ok(name, detail=''):
    results.append((True, name, detail))


def bad(name, detail=''):
    results.append((False, name, detail))


def warn(name, detail=''):
    results.append((None, name, detail))


def cjk_len(s):
    return len(CJK.findall(s))


def section(text, start, end):
    if start not in text:
        return ''
    body = text.split(start, 1)[1]
    if end and end in body:
        body = body.split(end, 1)[0]
    return body


def extract_titles(text):
    """frontmatter 的 title 加上「标题候选」里的每一条。"""
    out = []
    m = re.search(r'^title:\s*(.+)$', text, re.M)
    if m:
        out.append(m.group(1).strip())
    cand = section(text, '## 标题候选', '## 正文')
    for line in cand.split('\n'):
        mm = re.match(r'^\s*\d+[.、)]\s*(.+)$', line.strip())
        if mm:
            t = mm.group(1).strip()
            if t and t not in out:
                out.append(t)
    return out


def check_title(text):
    titles = extract_titles(text)
    if not titles:
        warn('标题合规', '没找到标题')
        return

    red, yellow, tone, long_, punct = [], [], [], [], []
    for t in titles:
        r, y, o = risk_words.scan(t, title_mode=True)
        red += [w for w in r if w not in red]
        yellow += [w for w in y if w not in yellow]
        tone += [w for w in o if w not in tone]
        n = cjk_len(t)
        if n > 22 and t not in long_:
            long_.append(f'{n}字「{t[:16]}…」')
        if re.search(r'[!！]', t) or re.search(r'[\U0001F300-\U0001FAFF\u2600-\u27BF]', t):
            punct.append(t[:16])

    if red:
        bad('标题违规词', '、'.join(red))
    elif yellow or tone:
        warn('标题黄线词', '、'.join(yellow + tone))
    else:
        ok('标题合规', f'{len(titles)} 条')

    if long_:
        warn('标题过长', '；'.join(long_))
    else:
        ok('标题长度', '≤22 字')

    if punct:
        warn('标题标点', '有感叹号或表情：' + '、'.join(punct))
    else:
        ok('标题标点')


def check_md(path):
    text = open(path, encoding='utf-8').read()

    # frontmatter
    need = ['title', '序号', '合集', '目标字数', '实际字数', '地域口径']
    fm = text.split('---')[1] if text.startswith('---') else ''
    missing = [k for k in need if k + ':' not in fm]
    if missing:
        bad('frontmatter 字段', '缺 ' + '、'.join(missing))
    else:
        ok('frontmatter 字段')

    # 区块
    blocks = ['## 标题候选', '## 正文', '## 运营信息', '## 待核清单', '## 事实来源']
    miss = [b for b in blocks if b not in text]
    if miss:
        bad('必备区块', '缺 ' + '、'.join(miss))
    else:
        ok('必备区块')

    # 字数
    body = section(text, '## 正文', '## 运营信息')
    n = cjk_len(body)
    if n == 0:
        bad('正文字数', '没找到正文')
    elif n < WORD_MIN:
        warn('正文字数', f'{n} 字，低于 {WORD_MIN}')
    elif n > WORD_MAX:
        warn('正文字数', f'{n} 字，超出 {WORD_MAX}，需说明原因')
    else:
        ok('正文字数', f'{n} 字')

    # 超长段落
    paras = [l.strip() for l in body.split('\n')
             if l.strip() and not l.startswith(('#', '>', '|', '---', '-', '*'))]
    long_paras = [(cjk_len(p), p[:18]) for p in paras if cjk_len(p) > MAX_PARA]
    if long_paras:
        bad('段落长度', f'{len(long_paras)} 段超过 {MAX_PARA} 字：'
            + '；'.join(f'{c}字「{t}…」' for c, t in long_paras[:3]))
    else:
        ok('段落长度')

    # AI 腔
    hits = [w for w in AI_WORDS if w in body]
    if hits:
        bad('AI 腔词', '、'.join(hits))
    else:
        ok('AI 腔词')

    # 违规词（正文只查硬红线与黄线，不查术语）
    red, yellow, _ = risk_words.scan(body)
    if red:
        bad('正文违规词', '、'.join(red))
    elif yellow:
        warn('正文黄线词', '、'.join(yellow))
    else:
        ok('正文违规词')

    # 标题合规
    check_title(text)

    # 破折号
    d = body.count('——')
    if d > 6:
        warn('破折号', f'{d} 处，偏多')
    else:
        ok('破折号', f'{d} 处')

    # 待核清单是否真的核过
    todo = section(text, '## 待核清单', '## 事实来源')
    if '[x]' not in todo:
        bad('待核清单', '没有已核项，可能没真核')
    else:
        done = todo.count('[x]')
        left = todo.count('[ ]')
        ok('待核清单', f'已核 {done} 项，未核 {left} 项')

    # 事实来源条数
    src = section(text, '## 事实来源', '## 相关笔记')
    rows = len([l for l in src.split('\n') if l.startswith('|') and '---' not in l])
    if rows < 4:
        warn('事实来源', f'只有 {rows - 1} 条')
    else:
        ok('事实来源', f'{rows - 1} 条')

    return text


def check_html(path, md_text):
    html = open(path, encoding='utf-8').read()

    # 标签配对
    broken = []
    for tag in ['div', 'p', 'section', 'table']:
        o = len(re.findall(r'<%s[\s>]' % tag, html))
        c = len(re.findall(r'</%s>' % tag, html))
        if o != c:
            broken.append(f'{tag} {o}/{c}')
    if broken:
        bad('标签配对', '；'.join(broken))
    else:
        ok('标签配对')

    # 禁用结构
    if '<table' in html:
        bad('禁用 table', '会触发微信「特殊排版」警告')
    else:
        ok('无 table')

    if 'width:100%' in html or 'width="100%"' in html:
        bad('禁用 width:100%', '同上')
    else:
        ok('无 width:100%')

    if 'text-indent:-' in html or 'text-indent: -' in html:
        bad('禁用负缩进', '粘贴后会溢出')
    else:
        ok('无负缩进')

    # 标题是否作为大标题混进正文
    # 注意：正文里出现「回到标题：xxx」这类句子是正常的，只在大字号标题元素里才算违规
    m = re.search(r'id="titletext">(.+?)</span>', html)
    title = m.group(1).strip() if m else None
    if not title:
        bad('标题区', '找不到 #titletext')
    else:
        content = html.split('id="content"', 1)[-1].split('class="panel"', 1)[0]
        offender = False
        for hit in re.finditer(re.escape(title), content):
            tag_start = content.rfind('<p', 0, hit.start())
            if tag_start == -1:
                continue
            style = content[tag_start:hit.start()]
            size = re.search(r'font-size:\s*(\d+)px', style)
            if size and int(size.group(1)) >= 20:
                offender = True
                break
        if offender:
            bad('标题混入正文', '正文里有 20px 以上的标题级标题')
        else:
            ok('标题不在正文', title)

    # 复制按钮
    if 'copyRich()' in html and 'copyTitle()' in html:
        ok('复制按钮')
    else:
        bad('复制按钮', '缺 copyRich 或 copyTitle')

    # 设计参数
    if 'font-size:17px' in html and 'line-height:1.9' in html:
        ok('正文参数', '17px / 1.9')
    else:
        warn('正文参数', '正文不是 17px/1.9')

    return html


def check_cover(md_text, md_path):
    m = re.search(r'(封面[^\s/`）]*?)-(首图|方图)', md_text)
    if not m:
        warn('封面', '运营信息里没写封面文件名')
        return
    # 兼容「封面：封面Dxx-xxx」与「封面/封面Dxx-xxx」两种写法
    prefix = os.path.basename(m.group(1).split('：')[-1]).replace('封面/封面', '封面')
    covers_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(md_path))),
                              '附件', '封面')
    first = os.path.join(covers_dir, prefix + '-首图.png')
    if not os.path.exists(first):
        bad('封面文件', f'{prefix}-首图.png 不存在（要上传的只有这张 2.35:1）')
        return
    ok('封面文件', os.path.basename(first))

    # 1:1 不是第二个上传位，是微信从首图里现裁的（中间 42.55%）。
    # 这里按同样规则裁一张出来，判字有没有顶到裁切线。
    try:
        from cover_check import check as crop_square, edge_margin
        out, side, safe = crop_square(first, quiet=True)
        margins = edge_margin(out)
        if margins is None:
            ok('封面 1:1 自检', f'{side}x{side}，整块无字')
        elif safe:
            ok('封面 1:1 自检',
               f'{side}x{side}，字完整（左{margins[0]:.0%} 右{margins[1]:.0%}）')
        else:
            bad('封面 1:1 自检',
                f'字贴到裁切线上（左{margins[0]:.0%} 右{margins[1]:.0%}）'
                f'，转发卡片会断头断尾；字宽压到 654px 内或拆两行')
    except Exception as e:
        warn('封面 1:1 自检', f'没跑成：{e}')


def check_summary(md_text):
    """运营信息里的「摘要：」是必填项 —— 它是草稿箱里唯一被抓过去自动填的字段。

    不写的话微信会自动截正文前 54 字，经常截在句子中间。
    """
    ops = section(md_text, '## 运营信息', '## 待核清单')
    m = re.search(r'^[\s\-*]*摘要[：:]\s*(.+)$', ops, re.M)
    if not m:
        bad('摘要', '运营信息里缺「摘要：」，微信会自己截前 54 字')
        return
    summary = m.group(1).strip()
    n = len(summary)
    if n == 0:
        bad('摘要', '「摘要：」是空的')
        return
    if n > SUMMARY_LIMIT:
        bad('摘要', f'{n} 字，超过 {SUMMARY_LIMIT}')
        return
    red, yellow, _ = risk_words.scan(summary)
    if red:
        bad('摘要违规词', '、'.join(red))
        return
    if yellow:
        warn('摘要黄线词', '、'.join(yellow))
        return
    ok('摘要', f'{n} 字')


def check_links(md_text, html_text):
    """文末互链：写进 html 的 <a> 必须带齐微信认「文章链接」的五个属性。

    少了 linktype / data-linktype，微信保存草稿时会把它当普通外链剥掉——
    只留文字，成了纯文本，读者点不动，而且不会报错，特别难发现。
    """
    anchors = re.findall(r'<a\b[^>]*>(.*?)</a>', html_text or '', re.S)
    if not anchors:
        ops = section(md_text, '## 运营信息', '## 待核清单')
        if re.search(r'互链[：:]', ops):
            bad('互链', '运营信息写了「互链：」，但 html 里没有 <a>')
        else:
            warn('互链', '没有正文互链（新稿建议挂同合集上一篇）')
        return

    missing = []
    for tag in re.findall(r'<a\b[^>]*>', html_text or ''):
        low = tag.lower()
        if 'mp.weixin.qq.com' not in low:
            continue                      # 外站链接不管，本来就不该出现
        need = ['linktype="text"', 'data-linktype="2"', 'textvalue=', 'href=']
        lack = [k for k in need if k not in low]
        if lack:
            missing.append(','.join(lack))
    if missing:
        bad('互链属性', f'{len(missing)} 条缺 {"、".join(sorted(set(missing)))}——会被微信剥成纯文本')
        return
    ok('互链', f'{len(anchors)} 条，属性齐')


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)

    md_path = sys.argv[1]
    html_path = sys.argv[2] if len(sys.argv) > 2 else None

    print(f'\n检查 {os.path.basename(md_path)}')
    print('─' * 52)

    md_text = check_md(md_path)
    html_text = None
    if html_path and os.path.exists(html_path):
        html_text = open(html_path, encoding='utf-8').read()
        check_html(html_path, md_text)
    elif html_path:
        bad('HTML', f'文件不存在：{html_path}')
    check_cover(md_text, md_path)
    check_summary(md_text)
    check_links(md_text, html_text)

    fails = 0
    for state, name, detail in results:
        mark = '✓' if state else ('✗' if state is False else '!')
        if state is False:
            fails += 1
        print(f' {mark} {name:<12}{detail}')

    print('─' * 52)
    if fails:
        print(f'{fails} 项未通过\n')
        sys.exit(1)
    print('全部通过\n')


if __name__ == '__main__':
    main()
