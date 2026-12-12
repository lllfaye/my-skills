#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给公众号建合集 + 把已发表的文章批量加进合集。

为什么需要它：
    合集不是文章字段，已发表的文章没法在编辑器里补加合集。微信只在「合集管理」
    里提供「添加已有内容」，能把历史文章批量挑进去。这个入口在后台深处，
    而且列表是分页 + 虚拟渲染的，靠手点 21 篇要翻三次页。

用法：
    # 看现有合集和内容数
    python3 album_build.py --list

    # 建合集（已存在就跳过创建，直接复用）
    python3 album_build.py --name 医保 --desc "报销比例、异地备案……"

    # 把文章加进合集（按标题片段匹配，片段之间用 | 分隔）
    python3 album_build.py --name 医保 --keys "医保报销比例|异地就医|门诊统筹"

    # 一次做完：没有就建、有就往里塞
    python3 album_build.py --name 医保 --desc "…" --keys "医保报销比例|异地就医"

踩过的坑（都写在代码里）：
    1. 「创建合集」是个下拉，必须先选「文章合集」，而且会**新开一个标签页**
    2. 名称输入框只认真实键盘输入（DOM 赋 value 后计数器还是 0/30，发布会报名称不能为空）；
       简介 textarea 反而吃 JS 的 input 事件 —— 两者不一样，别统一处理
    3. 新建合集页会弹「新功能说明 · 付费合集」，挡住底部按钮，先点「我知道了」
    4. 「添加已有内容」「确定」「发布」三个按钮会被列表容器判定为 covered，
       agent-browser 的坐标点击打不进去，只能 DOM `.click()`
    5. 列表每页 10 条，勾选的是 id 集合，**翻页不会丢**（已实测：3 页勾 10 篇，确定后 10 篇入库）
    6. 合集要再点一次「发布」才落盘；发布后跳回列表页，看「当前内容数」

依赖：agent-browser，会话 gzh-meta（和 set_draft_meta.py 共用，扫一次码即可）。
"""

import argparse
import json
import subprocess
import sys
import time

SESSION = "gzh-meta"
TOKEN = None

LIST_BASE = "https://mp.weixin.qq.com/cgi-bin/appmsgalbummgr?action=list&type=-1&token={token}&lang=zh_CN"
EDIT_URL = "https://mp.weixin.qq.com/cgi-bin/appmsgalbummgr?action=edit&type=0&id={id}&lasttab=-1&token={token}&lang=zh_CN"


class Abort(Exception):
    pass


def ab(args, inp=None, timeout=180):
    p = subprocess.run(["agent-browser", "--session", SESSION] + args,
                       input=inp, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise Abort((p.stderr or p.stdout).strip()[:300])
    return p.stdout


def js(code, timeout=90):
    out = ab(["eval", "--stdin"], inp=code, timeout=timeout).strip()
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return out


def js_click(desc):
    """按 DOM 点。合集页的按钮普遍被列表容器判成 covered，坐标点击进不去。"""
    ok = js(f"""(() => {{
      const el = {desc};
      if (!el) return false;
      el.scrollIntoView({{ block: 'center' }});
      el.click();
      return true;
    }})()""")
    if not ok:
        raise Abort(f"点不到：{desc[:60]}")
    time.sleep(1.2)


def goto(url):
    ab(["open", url])
    time.sleep(3)


def token():
    global TOKEN
    if TOKEN:
        return TOKEN
    url = str(js("location.href"))
    if "token=" in url:
        TOKEN = url.split("token=")[1].split("&")[0]
    if not TOKEN:
        goto("https://mp.weixin.qq.com/")
        TOKEN = str(js("location.href")).split("token=")[1].split("&")[0]
    return TOKEN


def album_rows():
    """列表页 → [{name, count, id}]

    注意：操作列的「编辑 / 删除」是 <a> 但**没有 href**（走 onclick），
    所以合集 id 拿不到，只能点进去再看 URL。行结构固定 7 列：
    类别 / 名称 / 文末连续阅读 / 当前内容数 / 最后更新 / 访问人数 / 操作。
    """
    goto(LIST_BASE.format(token=token()))
    rows = js("""(() => {
      return [...document.querySelectorAll('tr')]
        .map(tr => {
          const tds = [...tr.querySelectorAll('td')]
            .map(td => (td.innerText || '').replace(/\\s+/g, ' ').trim());
          return tds.length >= 5 ? {name: tds[1], count: tds[3]} : null;
        })
        .filter(Boolean);
    })()""")
    return rows if isinstance(rows, list) else []


def find_album(name):
    for a in album_rows():
        if a.get("name") == name:
            return a
    return None


def open_album_edit(name):
    """点该行的「编辑」，进合集编辑页，从 URL 里取 id。"""
    ok = js(f"""(() => {{
      const trs = [...document.querySelectorAll('tr')].filter(tr => tr.querySelectorAll('td').length >= 5);
      const tr = trs.find(t => (t.querySelectorAll('td')[1].innerText || '').trim() === {json.dumps(name)});
      if (!tr) return false;
      const a = [...tr.querySelectorAll('a')].find(x => x.innerText.trim() === '编辑');
      if (!a) return false;
      a.setAttribute('data-gzm', '1');
      return true;
    }})()""")
    if not ok:
        raise Abort(f"列表里找不到合集「{name}」的编辑入口")
    ab(["click", '[data-gzm="1"]'])
    time.sleep(3)
    url = str(js("location.href"))
    if "action=edit" not in url:
        raise Abort(f"点编辑没进到合集编辑页：{url[:80]}")
    return url.split("id=")[1].split("&")[0] if "id=" in url else ""


def dismiss_feature_dialog():
    """新建合集页会弹「新功能说明 · 付费合集」，挡住底部按钮。"""
    js("""(() => {
      const d = [...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x => x.getBoundingClientRect().width > 50);
      if (!d) return 'none';
      const b = [...d.querySelectorAll('button')].find(x => /我知道了/.test(x.innerText || ''));
      if (b) { b.click(); return 'closed'; }
      return 'other';
    })()""")
    time.sleep(1.0)


def create_album(name, desc):
    goto(LIST_BASE.format(token=token()))
    js_click("[...document.querySelectorAll('button')].find(b => b.innerText.trim() === '创建合集')")
    time.sleep(1.0)

    # 创建合集是下拉：文章合集 / 贴图合集 / 视频合集 / 音频合集
    js_click("[...document.querySelectorAll('.weui-desktop-dropdown__list-ele')].find(e => e.innerText.trim() === '文章合集')")
    time.sleep(3)

    if "action=edit" not in str(js("location.href")):
        raise Abort("没有进到合集创建页（下拉没选中？）")

    dismiss_feature_dialog()

    # 名称：必须真实键盘输入，否则计数器不动、发布报空
    ab(["fill", 'input[placeholder="填写名称"]', name])
    time.sleep(0.6)
    if desc:
        # 简介 textarea 吃 JS input 事件
        js(f"""(() => {{
          const el = document.querySelector('textarea[placeholder="填写简介"]');
          if (!el) return 'missing';
          el.focus();
          el.value = {json.dumps(desc)};
          el.dispatchEvent(new Event('input', {{ bubbles: true }}));
          el.dispatchEvent(new Event('change', {{ bubbles: true }}));
          return el.value.length;
        }})()""")
        time.sleep(0.4)

    js_click("[...document.querySelectorAll('button')].find(b => b.innerText.trim() === '发布' && b.getBoundingClientRect().width > 0)")
    time.sleep(3)
    print(f"  ✓ 合集已创建：{name}")
    return find_album(name)


def match_and_check(keys):
    """在当前页勾选标题命中 keys 任意一个的文章，返回勾了几条。"""
    return js(f"""(() => {{
      const keys = {json.dumps(list(keys), ensure_ascii=False)};
      const d = [...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x => x.getBoundingClientRect().width > 50);
      if (!d) return -1;
      const boxes = [...d.querySelectorAll('input[type=checkbox]')];
      let n = 0;
      boxes.forEach(c => {{
        const row = c.closest('tr') || c.closest('.publish_list_item') || c.parentElement.parentElement;
        const t = (row ? row.innerText : '').replace(/\\s+/g, ' ');
        if (keys.some(k => t.includes(k)) && !c.checked) {{
          const lab = c.closest('label');
          (lab || c).click();
          n++;
        }}
      }});
      return n;
    }})()""")


def goto_page(n):
    """翻到第 n 页。返回是否成功。"""
    if n == 1:
        return True
    return bool(js(f"""(() => {{
      const d = [...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x => x.getBoundingClientRect().width > 50);
      if (!d) return false;
      const lbl = [...d.querySelectorAll('.weui-desktop-pagination__num')]
        .find(e => e.innerText.trim() === '{n}');
      if (!lbl) return false;
      lbl.click();
      return true;
    }})()"""))


def add_existing(keys, pages=4):
    """当前已经在合集编辑页。点「添加已有内容」→ 逐页勾 → 确定 → 发布。"""
    js_click("[...document.querySelectorAll('button')].find(b => b.innerText.trim() === '添加已有内容' && b.getBoundingClientRect().width > 0)")
    time.sleep(2)

    if js("""(() => !!([...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x => x.getBoundingClientRect().width > 50)))()""") is not True:
        raise Abort("「选择已有内容」弹窗没出来")

    total = 0
    for p in range(1, pages + 1):
        if p > 1:
            if not goto_page(p):
                break
            time.sleep(2)
        n = match_and_check(keys)
        print(f"  · 第 {p} 页勾选 {n if n >= 0 else 0} 条")
        total += n if n and n > 0 else 0
    if total == 0:
        print("  [!] 一条都没勾到，检查标题片段")
        js_click("[...[...document.querySelectorAll('.weui-desktop-dialog')].find(x => x.getBoundingClientRect().width > 50).querySelectorAll('button')].find(b => b.innerText.trim() === '取消')")
        return 0

    js_click("[...[...document.querySelectorAll('.weui-desktop-dialog')].find(x => x.getBoundingClientRect().width > 50).querySelectorAll('button')].find(b => b.innerText.trim() === '确定')")
    time.sleep(2)
    js_click("[...document.querySelectorAll('button')].find(b => b.innerText.trim() === '发布' && b.getBoundingClientRect().width > 0)")
    time.sleep(3)
    print(f"  ✓ 已加入 {total} 篇并发布")
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true", help="只列出现有合集")
    ap.add_argument("--name", help="合集名")
    ap.add_argument("--desc", default="", help="合集简介（新建时用）")
    ap.add_argument("--keys", default="", help="标题片段，多个用 | 分隔")
    ap.add_argument("--pages", type=int, default=4, help="最多翻几页（每页 10 篇）")
    a = ap.parse_args()

    if a.list or not a.name:
        rows = album_rows()
        if not rows:
            print("（还没有合集）")
        for r in rows:
            print(f"  {r['name']:<8} {r['count']} 篇")
        return 0

    album = find_album(a.name)
    if album:
        print(f"[·] 合集已存在：{a.name}（{album['count']} 篇）")
    else:
        create_album(a.name, a.desc)
        album = find_album(a.name)
        if not album:
            print("[x] 创建后列表里找不到这个合集")
            return 2
        print(f"[·] 新建：{a.name}（{album['count']} 篇）")

    if a.keys:
        open_album_edit(a.name)
        keys = [k.strip() for k in a.keys.split("|") if k.strip()]
        add_existing(keys, a.pages)
        row = find_album(a.name)
        print(f"[·] 现在：{row['name']} {row['count']} 篇" if row else "[·] 已发布")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Abort as e:
        print(f"\n[x] 中止：{e}")
        sys.exit(1)
