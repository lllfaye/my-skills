#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把草稿的元数据补全：作者、原创声明、合集、摘要、封面，最后可以保存草稿。

为什么单独一个脚本：
    baoyu 的 wechat-article.ts 只 paste 正文 + 填摘要（+ 可选的文章作者），
    不碰原创声明、合集、封面、方图。这些都在编辑器右侧的「设置」区，
    个人订阅号没有 draft/add 接口权限，只能驱动浏览器点。

安全设计（三条硬约束，写在代码里，不是口头约定）：
    1. 只允许点白名单里的目标。任何文本命中「发表 / 群发 / 发送 / 定时」的元素，
       一律终止，绝不点击。发表出去不可撤回，这是唯一不能出错的地方。
    2. 每一步做完都回读验证，验证不过就停，不继续往下点。
    3. --save 是显式开关。不加就只做设置、不保存，用来试跑。

用法：
    # 编辑器已经打开着（baoyu 刚存完草稿，agent-browser 会话停在编辑页）
    python3 set_draft_meta.py --meta 附件/D21-xxx-投递.json
    python3 set_draft_meta.py --meta 附件/D21-xxx-投递.json --save

    # 自己打开编辑器
    python3 set_draft_meta.py --meta ... --editor-url "https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit&..."

    # 只跑其中几项
    python3 set_draft_meta.py --meta ... --skip-cover --no-original

依赖：agent-browser（已装）。登录态走它自己的 gzh-meta 会话，首次扫码一次。
"""

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

SESSION = "gzh-meta"
BLOCKED_WORDS = ("发表", "群发", "发送", "定时发表")

# 已验证的选择器（2026-12-12 在「办事说明白」后台实测）
SEL_SUMMARY = "#js_description"
SEL_AUTHOR = "input[name=author]"
SEL_ORIG_ROW = "#js_original"
SEL_TAGS_AREA = "#js_article_tags_area"
SEL_TAGS_LABEL = "#js_article_tags_area .js_article_tags_label"
SEL_TAGS_DESC = "#js_article_tags_area .js_article_tags_content"
SEL_COVER_BTN = "#js_cover_area .js_cover_btn_area"
SEL_COVER_PREVIEW = "#js_cover_area .js_cover_preview_new"
SEL_COVER_SQUARE = "#js_cover_area .js_cover_preview_square"
SEL_SAVE = "#js_submit button"
SEL_PUBLISH = "#js_send"

# 弹窗里的「确定 / 确认」一律是主按钮，「取消」是默认按钮
DLG_PRIMARY = "button.weui-desktop-btn_primary"
DLG_DEFAULT = "button.weui-desktop-btn_default"

SKILL_MD = Path(__file__).resolve().parent.parent / "SKILL.md"


class Abort(Exception):
    pass


def ab(args, timeout=120, quiet=True):
    cmd = ["agent-browser", "--session", SESSION] + args
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        msg = (p.stderr or p.stdout).strip()
        if not quiet:
            print(f"    ✗ {' '.join(args)[:80]} → {msg[:200]}")
        raise Abort(msg[:400] or f"退出码 {p.returncode}")
    return p.stdout


def js(code, timeout=60):
    cmd = ["agent-browser", "--session", SESSION, "eval", "--stdin"]
    p = subprocess.run(cmd, input=code, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise Abort((p.stderr or p.stdout).strip()[:300])
    out = p.stdout.strip()
    # eval 的输出是 JSON 字符串字面量，解一层
    if (out.startswith('"') and out.endswith('"')) or (out.startswith('[') and out.endswith(']')):
        try:
            return json.loads(out)
        except json.JSONDecodeError:
            pass
    return out


_js = js


def _truthy(v):
    """eval 回来的可能是 True、'True'、'true'、'1' —— 统一一下。
    之前用 `is True` 判断，结果字符串 'true' 被判成 False，白跑一轮。"""
    return str(v).strip().strip('"').lower() in ("true", "1", "yes")


def assert_safe(sel_or_text):
    """点之前把目标文本抓出来，命中禁区词就终止。"""
    text = _js(f"""(() => {{
      const el = document.querySelector({json.dumps(sel_or_text)});
      if (!el) return '';
      return (el.innerText || el.value || el.getAttribute('title') || '');
    }})()""")
    for w in BLOCKED_WORDS:
        if w in (text or ""):
            raise Abort(f"目标是禁区按钮「{w}」，已终止：{text[:40]}")


def click_text(pattern):
    """在可见元素里按「角色 + 名字」找 ref 再点。

    两个必须注意的点，都踩过：
    1. 快照里写的是 [ref=e378]，不带 @，但 click 要 @e378
    2. 名字要连角色一起写，比如 `link "从图片库选择"`。
       光写「从图片库选择」会命中工具栏那个「图片」按钮的描述文本
    """
    out = ab(["snapshot", "-i"])
    best = None
    for line in out.splitlines():
        if pattern in line and "ref=" in line:
            best = line
            break
    if not best:
        raise Abort(f"快照里找不到 {pattern}")
    for w in BLOCKED_WORDS:
        if w in best:
            raise Abort(f"目标是禁区按钮「{w}」：{best.strip()[:60]}")
    m = re.search(r"ref=(e\d+)", best)
    if not m:
        raise Abort(f"{pattern} 那行没有 ref：{best.strip()[:60]}")
    ab(["click", "@" + m.group(1)])
    time.sleep(0.8)
    return best.strip()


def snap_has(pattern):
    return pattern in ab(["snapshot", "-i"])


def wait_text(pattern, timeout=6.0, interval=0.6):
    """页面上出现某段文字就返回 True。浮层、弹窗都有动画，固定 sleep 不可靠。"""
    end = time.time() + timeout
    while time.time() < end:
        if snap_has(pattern):
            return True
        time.sleep(interval)
    return False


def wait_until(fn, timeout=8.0, interval=0.6):
    """轮询一个回读函数。回读本身可能抛 Abort（元素暂时不在），当 False 处理。"""
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                return True
        except Abort:
            pass
        time.sleep(interval)
    return False


def row_text(sel):
    return str(_js(f"""(() => {{
      const el = document.querySelector({json.dumps(sel)});
      return el ? el.innerText.replace(/\\s+/g, ' ').trim() : '';
    }})()"""))


# ---------------------------------------------------------------- 弹窗

def dialog_open(timeout=10):
    """微信的弹窗有隐藏模板，且纯文字不进 -i 快照，所以直接按可见尺寸判断 DOM。"""
    end = time.time() + timeout
    while time.time() < end:
        ok = _truthy(_js("""(() => {
          const d = [...document.querySelectorAll('.weui-desktop-dialog')]
            .find(e => e.getBoundingClientRect().width > 50);
          return !!d;
        })()"""))
        if ok:
            return True
        time.sleep(0.8)
    return False


def click_in_dialog(css, desc=""):
    """点可见弹窗里的某个元素。

    必须打标记绕一层：页面上同时存在多个隐藏的 .weui-desktop-dialog 模板，
    `querySelector('.weui-desktop-dialog .weui-desktop-btn_primary')` 很可能拿到
    隐藏的那个，agent-browser 会直接报「not visible, so the click would not reach it」。
    先给可见弹窗里的目标打 data-gzm，再按这个唯一选择器点，真实鼠标事件照点。
    """
    ok = _truthy(_js(f"""(() => {{
      document.querySelectorAll('[data-gzm]').forEach(e => e.removeAttribute('data-gzm'));
      const d = [...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x => x.getBoundingClientRect().width > 50);
      if (!d) return false;
      const t = d.querySelector({json.dumps(css)});
      if (!t) return false;
      t.setAttribute('data-gzm', '1');
      return true;
    }})()"""))
    if not ok:
        raise Abort(f"可见弹窗里找不到 {desc or css}")
    ab(["click", '[data-gzm="1"]'])
    time.sleep(0.9)


def cancel_dialog():
    try:
        click_in_dialog(DLG_DEFAULT, "取消")
    except Abort:
        pass


def dismiss_all_dialogs(max_tries=3):
    """开工前把残留的弹窗关掉。

    上一步没收尾的弹窗会盖住设置区，点过去会报
    「covered by <div.no-opts ...>, so the input would land on that element instead」。
    """
    for _ in range(max_tries):
        if not dialog_open(1.2):
            return True
        try:
            click_in_dialog(DLG_DEFAULT, "取消")
        except Abort:
            try:
                click_in_dialog(".weui-desktop-dialog__close-btn", "关闭")
            except Abort:
                return False
        time.sleep(0.8)
    return not dialog_open(1.0)


def dialog_input_value(ph):
    return str(_js(f"""(() => {{
      const d = [...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x => x.getBoundingClientRect().width > 50);
      if (!d) return '';
      const i = d.querySelector('input[placeholder={json.dumps(ph)}]');
      return i ? i.value : '';
    }})()"""))


def fill_dialog_input(ph, value):
    """填弹窗里的输入框。必须派发 input 事件 —— 微信的计数器（x/8）只认 input，
    只改 value + change 会出现「界面有字、计数 0/8、提交被判空」。这一条卡了两轮。"""
    return str(_js(f"""(() => {{
      const d = [...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x => x.getBoundingClientRect().width > 50);
      if (!d) return 'missing-dialog';
      const i = d.querySelector('input[placeholder={json.dumps(ph)}]');
      if (!i) return 'missing-input';
      i.focus();
      i.value = {json.dumps(value)};
      i.dispatchEvent(new Event('input', {{ bubbles: true }}));
      i.dispatchEvent(new Event('change', {{ bubbles: true }}));
      i.blur();
      return i.value;
    }})()"""))


# ---------------------------------------------------------------- 作者

def read_account():
    """从 SKILL.md 的 frontmatter 读账号名，当作者默认值。"""
    try:
        head = SKILL_MD.read_text(encoding="utf-8")[:1200]
        m = re.search(r"^\s*account:\s*(.+)$", head, re.M)
        return m.group(1).strip().strip('"').strip("'") if m else ""
    except OSError:
        return ""


def set_author(name):
    """文章作者 = 原创声明里的「作者」，同一个输入框（input[name=author]）。"""
    name = (name or "").strip()
    if not name:
        raise Abort("作者为空")
    if len(name) > 8:
        raise Abort(f"作者「{name}」超 8 字，原创声明的作者上限是 8 个字")
    print("  · 作者")
    res = str(_js(f"""(() => {{
      const el = document.querySelector({json.dumps(SEL_AUTHOR)});
      if (!el) return 'missing';
      el.focus();
      el.value = {json.dumps(name)};
      el.dispatchEvent(new Event('input', {{ bubbles: true }}));
      el.dispatchEvent(new Event('change', {{ bubbles: true }}));
      el.blur();
      const c = el.parentElement.querySelector('em.frm_counter');
      return (c ? c.innerText : '?') + '|' + el.value;
    }})()"""))
    if res == "missing":
        raise Abort("页面上没有作者输入框（是不是不在编辑页）")
    counter, _, got = res.partition("|")
    if got.strip() != name:
        raise Abort(f"作者回读不一致：写入「{name}」，读回「{got}」")
    if counter.strip() != f"{len(name)}/8":
        # 本机走 CDP，微信的计数器只认可信键盘事件，永远停在 0/8（标题 0/64、
        # 摘要 0/120 同样如此）。只要回读的 value 一致就以 value 为准——
        # 计数只是展示层，真正提交读的是 input.value；后面勾原创时还会再验一次
        # 「文字原创 · 作者：xxx」，那一步才是真正的兜底。
        if counter.strip().startswith("0/"):
            print(f"  ! 作者计数未刷新（{counter.strip()}），value 已回读一致，继续")
        else:
            raise Abort(f"作者计数没跟上：{counter.strip()}，应为 {len(name)}/8（input 事件没派发？）")
    print(f"  ✓ 作者：{name}（{counter.strip()}）")


# ---------------------------------------------------------------- 原创声明

def original_done(author):
    t = row_text(SEL_ORIG_ROW)
    return "文字原创" in t and (not author or author in t)


def set_original(author):
    """原创声明三步：设置区勾「原创」→ 弹窗（作者已带入、协议已勾）→ 确定。

    已验证：弹窗里的作者就是文章作者，先在文章里把作者填好，弹窗会自动带入，
    不需要在弹窗里再填一遍。协议框默认已勾选，**绝不能点它**（见下）。
    """
    if original_done(author):
        print("  ✓ 原创声明：已是「文字原创」")
        return
    print("  · 原创声明")
    click_text('checkbox "原创')
    if not dialog_open(8):
        raise Abort("原创声明弹窗没出来")

    got = dialog_input_value("请输入作者")
    if got.strip() != (author or "").strip():
        print(f"  · 原创声明：弹窗作者是「{got}」，补填")
        fill_dialog_input("请输入作者", author or "")
        time.sleep(0.4)
        if dialog_input_value("请输入作者").strip() != (author or "").strip():
            raise Abort("原创弹窗里的作者填不进去")

    # 协议框：只能改 DOM。它的 label 里包着《…使用协议》的链接，
    # 点上去会跳到条款页、编辑器整个卸载，前面填的全丢。这条写死。
    checked = _truthy(_js("""(() => {
      const d = [...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x => x.getBoundingClientRect().width > 50);
      if (!d) return false;
      const boxes = [...d.querySelectorAll('input[type=checkbox]')];
      const agree = boxes[boxes.length - 1];
      if (!agree) return false;
      if (!agree.checked) {
        agree.checked = true;
        agree.dispatchEvent(new Event('change', { bubbles: true }));
      }
      return agree.checked;
    })()"""))
    if not checked:
        raise Abort("原创声明弹窗里没找到协议复选框")

    click_in_dialog(DLG_PRIMARY, "确定")
    if not wait_until(lambda: original_done(author), 10):
        raise Abort(f"点完确定，设置区还是没出现「文字原创」（当前：{row_text(SEL_ORIG_ROW)[:60]}）")
    print(f"  ✓ 原创声明：{row_text(SEL_ORIG_ROW)[:40]}")


# ---------------------------------------------------------------- 合集

def tags_done(name):
    t = row_text(SEL_TAGS_AREA)
    return name in t and "未添加" not in t


def set_collection(name):
    """合集：点「未添加」→ 下拉展开 → 选同名合集 → 确认。

    账号里没有这个合集时**不替用户建**（创建合集是账号级资产，且要给简介），
    直接取消、把勾去掉、如实报告。这是 2026-12-12 卡住的真实原因：
    不是弹窗打不开，是「暂无相关合集」——一个都没建过。
    """
    name = (name or "").strip()
    if not name:
        return None
    if tags_done(name):
        print(f"  ✓ 合集：已是「{name}」")
        return None
    print(f"  · 合集：{name}")
    dismiss_all_dialogs()
    try:
        ab(["click", SEL_TAGS_LABEL])
    except Abort as e:
        if "covered" not in str(e):
            raise
        dismiss_all_dialogs()
        ab(["click", SEL_TAGS_LABEL])
    if not dialog_open(8):
        raise Abort("合集弹窗没出来")
    time.sleep(0.5)
    click_in_dialog(".select-input input", "合集下拉框")
    time.sleep(0.6)

    hit = _truthy(_js(f"""(() => {{
      const d = [...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x => x.getBoundingClientRect().width > 50);
      if (!d) return false;
      const box = d.querySelector('.select-opts-con');
      if (!box) return false;
      const item = [...box.querySelectorAll('*')].find(e =>
        e.children.length === 0 && (e.innerText || '').trim() === {json.dumps(name)});
      if (!item) return false;
      item.setAttribute('data-gzm', '1');
      return true;
    }})()"""))
    if not hit:
        opts = str(_js("""(() => {
          const d = [...document.querySelectorAll('.weui-desktop-dialog')]
            .find(x => x.getBoundingClientRect().width > 50);
          const box = d && d.querySelector('.select-opts-con');
          return box ? box.innerText.replace(/\\s+/g, ' ').trim().slice(0, 60) : '';
        })()"""))
        cancel_dialog()
        # 勾是空的，但复选框已经被点成 true 了，保存会报「请选择合集」，得退回去
        _js(f"""(() => {{
          const cb = document.querySelector({json.dumps(SEL_TAGS_AREA + " input.js_article_tags")});
          if (cb && cb.checked) {{
            cb.checked = false;
            cb.dispatchEvent(new Event('change', {{ bubbles: true }}));
          }}
          return true;
        }})()""")
        return f"合集「{name}」没选中（下拉里是「{opts or '空'}」）——账号里还没建这个合集"

    ab(["click", '[data-gzm="1"]'])
    time.sleep(0.6)
    click_in_dialog(DLG_PRIMARY, "确认")
    if not wait_until(lambda: tags_done(name), 10):
        raise Abort(f"合集点完确认还是「{row_text(SEL_TAGS_AREA)[:40]}」")
    print(f"  ✓ 合集：{name}")
    return None


# ---------------------------------------------------------------- 摘要

def set_text_verified(selector, value):
    """填文字并回读。微信的 textarea 认 input 事件，不认直接改 value。"""
    _js(f"""(() => {{
      const el = document.querySelector({json.dumps(selector)});
      if (!el) return 'missing';
      el.focus();
      el.value = {json.dumps(value)};
      el.dispatchEvent(new Event('input', {{ bubbles: true }}));
      el.dispatchEvent(new Event('change', {{ bubbles: true }}));
      el.blur();
      return el.value;
    }})()""")
    time.sleep(0.5)
    got = str(_js(f"""(() => (document.querySelector({json.dumps(selector)}) || {{}}).value || '')()"""))
    if got != value:
        raise Abort(f"摘要回读不一致：写入 {len(value)} 字，读回 {len(got)} 字")
    return got


def set_summary(text):
    print("  · 摘要")
    set_text_verified(SEL_SUMMARY, text)
    print(f"  ✓ 摘要：{len(text)} 字")


# ---------------------------------------------------------------- 封面

def wait_dialog_title(title, timeout=10.0):
    """等可见弹窗的标题变成某个值（比如「选择图片」→「编辑封面」）。"""
    return wait_until(lambda: _truthy(_js(f"""(() => {{
      const d = [...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x => x.getBoundingClientRect().width > 50);
      if (!d) return false;
      const t = d.querySelector('.weui-desktop-dialog__title');
      return !!t && (t.innerText || '').trim() === {json.dumps(title)};
    }})()""")), timeout, 0.5)


def cover_is_set(selector=SEL_COVER_PREVIEW):
    """空封面也会有一个 background-image: url("")，所以不能只看有没有 url(，
    必须要求是真实的 http(s) 地址。这个坑卡了一轮。"""
    return _truthy(_js(f"""(() => {{
      const el = document.querySelector({json.dumps(selector)});
      if (!el) return false;
      const bg = getComputedStyle(el).backgroundImage || '';
      return /url\\(\\s*["']?https?:/i.test(bg);
    }})()"""))


def wait_cover_set(selector=SEL_COVER_PREVIEW, timeout=20):
    """确认之后图还要走一遍上传和 CDN，固定 sleep 会误判成失败。"""
    return wait_until(lambda: cover_is_set(selector), timeout, 1.0)


def click_visible(css, desc=""):
    """点第一个真正可点的目标：可见、且中心点没被别的元素盖住。

    同一类元素常有好几个实例（空状态按钮 / 已设状态的「修改」/ 隐藏模板），
    querySelector 拿到的往往是隐藏那个，agent-browser 会报 not visible 或 covered。
    这里先用 elementFromPoint 验证中心点确实落在目标或它的子元素上，再打标记去点。
    """
    ok = _truthy(_js(f"""(() => {{
      document.querySelectorAll('[data-gzm]').forEach(e => e.removeAttribute('data-gzm'));
      for (const el of [...document.querySelectorAll({json.dumps(css)})]) {{
        const r = el.getBoundingClientRect();
        if (r.width < 2 || r.height < 2) continue;
        const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
        if (cy < 0 || cy > innerHeight || cx < 0 || cx > innerWidth) continue;
        const hit = document.elementFromPoint(cx, cy);
        if (!hit) continue;
        if (hit === el || el.contains(hit) || hit.contains(el)) {{
          el.setAttribute('data-gzm', '1');
          return true;
        }}
      }}
      return false;
    }})()"""))
    if not ok:
        raise Abort(f"找不到可点的 {desc or css}")
    ab(["click", '[data-gzm="1"]'])
    time.sleep(0.9)


def open_cover_menu():
    """把界面推进到「选择图片」弹窗（素材库）。

    只走空封面那条路：点封面区 → 浮层菜单 → 从图片库选择。

    已有封面时不硬闯——编辑器里根本没有换图入口：hover 出来的「修改」只会
    打开「编辑封面」（只能拖裁剪框，里面那个「上一步」是 0×0 隐藏的），
    页面上也没有删除按钮。要换只能删草稿重来。
    """
    for _ in range(3):
        if wait_text('heading "选择图片"', 1.0):
            return
        if wait_text('link "从图片库选择"', 1.0):
            click_text('link "从图片库选择"')
            if wait_text('heading "选择图片"', 6):
                return
            continue
        if cover_is_set():
            raise Abort("这张草稿已经有封面，编辑器里换不了图；要换得删掉草稿重建")
        try:
            click_visible(SEL_COVER_BTN, "选择封面")
        except Abort:
            # 浮层已展开时，菜单自己是覆盖方，点到会报 covered，忽略即可
            pass
        if wait_text('link "从图片库选择"', 3):
            continue
    raise Abort("封面选择浮层打不开")


def click_dialog_button(text, timeout=10.0):
    """点可见弹窗里文字恰好等于 text 的按钮。

    为什么不用 a11y ref：素材库弹窗里「下一步」「确认」会被 <::before>
    之类的装饰层盖住，agent-browser 直接报 covered。DOM click 不受这个限制，
    另外要等按钮从 disabled 变可用（选完图、上传完才可点）。
    """
    for w in BLOCKED_WORDS:
        if w in text:
            raise Abort(f"拒绝点击禁区按钮「{text}」")

    end = time.time() + timeout
    while time.time() < end:
        res = _js(f"""(() => {{
          const d = [...document.querySelectorAll('.weui-desktop-dialog')]
            .find(x => x.getBoundingClientRect().width > 50);
          if (!d) return 'no-dialog';
          const b = [...d.querySelectorAll('button')]
            .find(x => (x.innerText || '').trim() === {json.dumps(text)});
          if (!b) return 'not-found';
          if (b.disabled) return 'disabled';
          b.click();
          return 'clicked';
        }})()""")
        if res == "clicked":
            time.sleep(1.0)
            return
        if res == "not-found":
            raise Abort(f"弹窗里没有「{text}」按钮")
        time.sleep(0.6)
    raise Abort(f"「{text}」一直不可点")


def click_image_item(name):
    """在素材库里选中一张图。

    条目结构是 .weui-desktop-img-picker__item，里面是 label + img + 文件名。
    真实鼠标点击会报「covered by <::before>」——label 的伪元素盖在图片上，
    所以这里用 DOM click，实测能正常选中（选完「下一步」才变可点）。
    """
    res = _js(f"""(() => {{
      const d = [...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x => x.getBoundingClientRect().width > 50);
      if (!d) return 'no-dialog';
      const name = {json.dumps(name)};
      let hit = null;
      for (const e of d.querySelectorAll('*')) {{
        if ((e.innerText || '').trim() !== name) continue;
        if (e.getBoundingClientRect().width < 10) continue;
        hit = e;                     // 取最后一个，前面往往是隐藏的同名模板
      }}
      if (!hit) return 'not-found';
      const item = hit.closest('.weui-desktop-img-picker__item')
                || hit.closest('label') || hit.closest('li') || hit.parentElement;
      item.click();
      return 'clicked';
    }})()""")
    if res == "not-found":
        raise Abort(f"图片库里找不到 {name}")
    if res == "no-dialog":
        raise Abort("图片库弹窗不在了（是不是被关掉了）")
    time.sleep(1.0)


def set_cover(img_path, label="封面"):
    """封面链路（已实测）：封面区 → 从图片库选择 → 点同名图 → 下一步 → 裁剪确认。
    图片不在素材库时，先点「上传文件」把本地文件塞进去。"""
    img = Path(img_path).expanduser()
    if not img.exists():
        raise Abort(f"封面文件不存在：{img}")

    print(f"  · {label}：打开选择器")
    open_cover_menu()
    if not snap_has('heading "选择图片"'):
        raise Abort("图片库弹窗没出来")

    name = img.name
    # 列表是异步加载的，刚打开弹窗时直接判断会误判成「素材库没有」
    if not wait_text(name, 3):
        print(f"  · {label}：素材库没有，先上传")
        # 「上传文件」是个 <label>，点它的 ref 会被 label 自己盖住（covered by label）。
        # 文件框 0 宽藏着，页面里又有好几个 input[type=file]，所以要定位到
        # 可见弹窗里的那一个再塞文件，否则会传到别处、素材库一直不刷新。
        if not _truthy(_js("""(() => {
          document.querySelectorAll('[data-gzm]').forEach(e => e.removeAttribute('data-gzm'));
          const d = [...document.querySelectorAll('.weui-desktop-dialog')]
            .find(x => x.getBoundingClientRect().width > 50);
          if (!d) return false;
          const f = d.querySelector('input[type=file]');
          if (!f) return false;
          f.setAttribute('data-gzm', '1');
          return true;
        })()""")):
            raise Abort("图片库弹窗里没有文件输入框")
        ab(["upload", '[data-gzm="1"]', str(img)])
        if not wait_text(name, 15):
            raise Abort(f"上传后素材库里还是找不到 {name}（上传可能失败）")
        print(f"  · {label}：已上传，列表刷新到了")

    click_image_item(name)
    # 弹窗要从「选择图片」换成「编辑封面」，中间有动画；上传后列表重绘时
    # 第一次点常常被吞掉，所以要重试，不能点一次就认。
    for attempt in range(3):
        click_dialog_button("下一步")
        if wait_dialog_title("编辑封面", 8):
            break
    else:
        raise Abort("点了三次下一步，还是没进到裁剪界面")

    # 裁剪框里的图要等 CDN 加载完再点确认，早了会点空（确认完背景仍是 url("")）
    wait_until(lambda: _truthy(_js("""(() => {
      const d = [...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x => x.getBoundingClientRect().width > 50);
      if (!d) return false;
      return [...d.querySelectorAll('img')]
        .some(i => /^https?:/.test(i.src || '') && i.getBoundingClientRect().width > 100);
    })()""")), 10, 0.5)
    time.sleep(1.2)

    click_dialog_button("确认")
    time.sleep(2.5)

    if not wait_cover_set():
        raise Abort(f"{label}确认后 20 秒内回读不到背景图，没设上")
    print(f"  ✓ {label}：已设上")


# ---------------------------------------------------------------- 保存

def verify_links(expected):
    """回读正文里的文章内链。

    微信对 <a> 的要求是五个属性齐全（linktype="text" / data-linktype="2" /
    textvalue / href / target），少一个就退化成普通外链、保存时被剥成纯文本，
    而且不报错。所以只能回读 a[linktype="text"] 数数。
    """
    if not expected:
        return
    got = js("""(() => {
      const eds = [...document.querySelectorAll('[contenteditable=true]')]
        .filter(e => e.getBoundingClientRect().width > 100);
      const body = eds[eds.length - 1];
      if (!body) return [];
      return [...body.querySelectorAll('a')]
        .filter(a => (a.getAttribute('linktype') || '') === 'text')
        .map(a => (a.getAttribute('textvalue') || a.innerText || '').trim().slice(0, 30));
    })()""")
    got = got if isinstance(got, list) else []
    print(f"  · 正文互链：{len(got)} 条")
    if len(got) < len(expected):
        raise Abort(f"正文里只找到 {len(got)} 条文章内链，应该有 {len(expected)} 条"
                    "（html 里的 <a> 属性不全，被微信剥成纯文本了）")
    for t in got:
        print(f"      - {t}")


def save_draft():
    """最后一步。点之前再确认一次这不是「发表」。"""
    print("  · 保存为草稿")
    pub = str(_js(f"""(document.querySelector({json.dumps(SEL_PUBLISH)}) || {{}}).innerText || ''"""))
    if "发表" in (pub or ""):
        pass          # #js_send 存在是正常的，我们不去点它
    assert_safe(SEL_SAVE)
    try:
        ab(["click", SEL_SAVE])
    except Abort:
        # 选择器变了就退回按文字找，仍然受禁区词保护
        click_text('button "保存为草稿"')
    time.sleep(4)
    toast = str(_js("""(() => {
      const t = document.querySelector('.weui-desktop-toast');
      return t ? t.innerText.replace(/\\s+/g, ' ').trim() : '';
    })()"""))
    print(f"  ✓ 已点保存{('（' + toast + '）') if toast else ''}")


# ---------------------------------------------------------------- 入口

def ensure_editor():
    """确认当前标签页是文章编辑器；不是就回到会话里留着的编辑页。

    踩过的坑：合集弹窗里的「创建新合集」会整页跳去合集管理，把会话带跑偏，
    之后每一次点击都在错误页面上。会话里通常还留着编辑页（tab 列表里
    带 appmsg_edit 的那些），直接切回去比重新拼 URL 稳。
    """
    url = str(_js("location.href"))
    if "appmsg_edit" in url:
        return url

    out = ab(["tab"])
    ids = []
    for line in out.splitlines():
        if "appmsg_edit" not in line:
            continue
        m = re.search(r"\[t(\d+)\]", line)
        if m:
            ids.append(m.group(1))
    for tid in reversed(ids):        # 编号大的通常是最近打开的草稿
        try:
            ab(["tab", "t" + tid])
            time.sleep(2)
            url = str(_js("location.href"))
            if "appmsg_edit" in url:
                print(f"[·] 已切回编辑页（t{tid}）")
                return url
        except Abort:
            continue
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--meta", required=True, help="投递.json 路径")
    ap.add_argument("--editor-url", default=None, help="编辑器地址；给了就自己打开")
    ap.add_argument("--author", default=None, help="作者；不给就用 meta，再不给就用 SKILL.md 里的 account")
    ap.add_argument("--save", action="store_true", help="全部做完后保存草稿")
    ap.add_argument("--dry-run", action="store_true", help="只设置不保存（默认行为）")
    ap.add_argument("--skip-cover", action="store_true", help="不动封面")
    ap.add_argument("--skip-summary", action="store_true", help="不动摘要")
    ap.add_argument("--no-original", action="store_true", help="不勾原创声明")
    ap.add_argument("--skip-collection", action="store_true", help="不动合集")
    a = ap.parse_args()

    meta_path = Path(a.meta).expanduser()
    if not meta_path.exists():
        print(f"[x] 找不到 meta：{meta_path}")
        return 1
    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    if a.editor_url:
        print("[·] 打开编辑器")
        ab(["open", a.editor_url], timeout=180)
        time.sleep(5)

    # 先确认在编辑器页，不然点了会乱
    url = ensure_editor()
    if not url:
        print("[x] 当前页不是文章编辑器，会话里也没找到编辑页")
        print("    先让 baoyu 存一次草稿，或用 --editor-url 指定")
        return 2

    # 上次跑崩留下的弹窗会盖住设置区，开工前先清场
    dismiss_all_dialogs()

    author = (a.author or meta.get("author") or read_account()).strip()
    done, skipped, warned = [], [], []

    try:
        # 顺序有依赖：原创声明的作者就是文章作者，必须先填作者
        if author:
            set_author(author)
            done.append("作者")
        else:
            skipped.append("作者（没从任何地方读到账号名）")

        if a.no_original:
            skipped.append("原创声明（--no-original）")
        else:
            try:
                set_original(author)
                done.append("原创声明")
            except Abort as e:
                warned.append(f"原创声明没设上：{e}")

        if a.skip_collection:
            skipped.append("合集（--skip-collection）")
        elif meta.get("collection"):
            msg = set_collection(meta["collection"])
            (warned if msg else done).append(msg or "合集")
        else:
            skipped.append("合集（meta 里没有）")

        if a.skip_summary:
            skipped.append("摘要（--skip-summary）")
        elif meta.get("summary"):
            set_summary(meta["summary"])
            done.append("摘要")
        else:
            skipped.append("摘要（meta 里是空的）")

        if a.skip_cover:
            skipped.append("封面（--skip-cover）")
        elif meta.get("cover_first"):
            # 封面一旦设上，编辑器里就没有换图的入口了：hover 出来的「修改」
            # 只会打开「编辑封面」（只能调裁剪框，里面那个「上一步」是 0×0 隐藏的），
            # 页面上也没有删除按钮。所以这里不硬闯，避免把已设好的封面搞坏。
            if cover_is_set():
                skipped.append("封面（已有封面，编辑器内换不了：要换得删掉草稿重来）")
            else:
                set_cover(meta["cover_first"], "封面首图")
                done.append("封面首图")
        else:
            skipped.append("封面（meta 里没解析到路径）")

        # 方图不是上传项：1:1 是微信从首图里现裁的（中间 42.55%）。
        # -方图.png 只是 cover_check.py 裁出来的自检图，看一眼字有没有被切就行。

        if meta.get("related"):
            verify_links(meta["related"])
            done.append("正文互链")
        else:
            skipped.append("正文互链（meta 里没有「互链：」）")

        if a.save:
            save_draft()
            done.append("保存草稿")
        else:
            skipped.append("保存（没加 --save，试跑模式）")

    except Abort as e:
        print(f"\n[x] 中止：{e}")
        print("    已完成的：" + ("、".join(done) if done else "无"))
        print("    **没有保存**，草稿保持原样。可以手动补完再存。")
        return 3

    print()
    print("完成：" + ("、".join(done) if done else "无"))
    if warned:
        print("警告：")
        for w in warned:
            print("  [!] " + w)
    if skipped:
        print("跳过：" + "、".join(skipped))
    return 0


if __name__ == "__main__":
    sys.exit(main())
