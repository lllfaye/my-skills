#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在原草稿上直接换封面（不删稿、不新建）。

走「换一张 js_chooseCover → 从图片库选择 → 选中 → 下一步 → 裁剪确认 → 保存」链路。
已有封面走换一张；空封面自动退回 set_cover 首次链路。

用法：
    python3 swap_cover.py --meta 附件/Dxx-xxx-投递.json --appmsgid 100000167
    # 当前会话若已停在该草稿编辑器，可省略 --appmsgid（从 URL 读）。

关键：换封面一律在原草稿上做，不要删稿重建——删稿会丢作者/原创/合集/互链。
"""
import argparse, json, re, subprocess, sys, time
from pathlib import Path

SKILL = Path(__file__).resolve().parent
sys.path.insert(0, str(SKILL))
import set_draft_meta as m

BASE = ("https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit"
        "&action=edit&type=77&appmsgid={mid}&token={token}&lang=zh_CN")


def open_swap_menu():
    """点「换一张」→「从图片库选择」，推进到选择图片弹窗。"""
    for _ in range(4):
        if m.wait_dialog_title("选择图片", 1.0):
            return True
        # 找可见的 js_chooseCover（换一张），点开操作组
        m._js("""(() => {
          const b=[...document.querySelectorAll('#js_cover_area .js_chooseCover')]
            .find(x=>x.getBoundingClientRect().width>0);
          if(!b) return 'no-btn';
          b.click(); return 'clicked';
        })()""")
        time.sleep(0.6)
        # 点可见操作组里的「从图片库选择」
        m._js("""(() => {
          const g=[...document.querySelectorAll('#js_cover_area .js_chooseCoverWrap .pop-opr__group')]
            .find(x=>x.getBoundingClientRect().width>0);
          const b=g&&g.querySelector('.js_imagedialog');
          if(!b) return 'no-btn';
          b.click(); return 'clicked';
        })()""")
        if m.wait_dialog_title("选择图片", 6):
            return True
    return False


def swap_cover(img_path, label):
    img = Path(img_path).expanduser()
    if not img.exists():
        raise m.Abort(f"封面不存在：{img}")
    name = img.name

    # 空封面（如删稿重建的 D24）：换一张按钮不可见，走原始设封面链路
    if not m.cover_is_set():
        print(f"    空封面，走首次设封面链路")
        m.set_cover(str(img), label)
        return

    # 记录旧 url
    old = str(m._js("""(()=>{const c=document.querySelector('#js_cover_area .js_cover_preview_new');
      return c?getComputedStyle(c).backgroundImage:'none'})()"""))
    if not open_swap_menu():
        raise m.Abort("换一张菜单打不开")

    # 素材库里找同名图；没有就上传
    if not m.wait_text(name, 3):
        print(f"    素材库没有 {name}，先上传")
        ok = m._js("""(() => {
          document.querySelectorAll('[data-gzm]').forEach(e=>e.removeAttribute('data-gzm'));
          const d=[...document.querySelectorAll('.weui-desktop-dialog')]
            .find(x=>x.getBoundingClientRect().width>50);
          if(!d) return false;
          const f=d.querySelector('input[type=file]');
          if(!f) return false;
          f.setAttribute('data-gzm','1'); return true;
        })()""")
        if not m._truthy(ok):
            raise m.Abort("图片库里没有文件输入框")
        m.ab(["upload", '[data-gzm="1"]', str(img)])
        if not m.wait_text(name, 15):
            raise m.Abort(f"上传后仍找不到 {name}")

    m.click_image_item(name)
    for _ in range(3):
        m.click_dialog_button("下一步")
        if m.wait_dialog_title("编辑封面", 8):
            break
    else:
        raise m.Abort("三次下一步都没进裁剪界面")
    # 等裁剪图加载
    time.sleep(2)
    m.click_dialog_button("确认")
    # 回读新 url，必须和旧的不同
    for _ in range(20):
        new = str(m._js("""(()=>{const c=document.querySelector('#js_cover_area .js_cover_preview_new');
          return c?getComputedStyle(c).backgroundImage:'none'})()"""))
        if new and new != old and 'https' in new:
            print(f"    ✓ {label} 封面已换（URL 已变）")
            return
        time.sleep(1)
    raise m.Abort(f"{label} 确认后封面 URL 没变化")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--meta", required=True, help="投递.json 路径（读 cover_first）")
    ap.add_argument("--appmsgid", default=None, help="草稿 appmsgid；省略则从当前会话 URL 读")
    a = ap.parse_args()

    meta_path = Path(a.meta).expanduser()
    if not meta_path.exists():
        print(f"[x] 找不到 meta：{meta_path}")
        return 1
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    cover = meta.get("cover_first")
    if not cover:
        print("[x] meta 里没有 cover_first")
        return 1

    cur = str(m._js("location.href"))
    mid = a.appmsgid or ((re.search(r"appmsgid=(\d+)", cur) or [None, ""])[1])
    token = (re.search(r"token=(\d+)", cur) or [None, ""])[1]
    label = meta_path.stem.replace("-投递", "")
    print(f"=== {label} (appmsgid={mid}) → {Path(cover).name} ===")

    if mid and token and mid not in cur:
        m.ab(["navigate", BASE.format(mid=mid, token=token)], timeout=180)
        time.sleep(4)
        cur = str(m._js("location.href"))
        if mid not in cur:
            print(f"[x] 没打开编辑器（当前 {cur[:70]}）")
            return 2
    if "appmsg_edit" not in cur:
        print("[x] 当前页不是草稿编辑器，请先在会话里打开该草稿")
        return 2

    m.dismiss_all_dialogs()
    try:
        swap_cover(cover, label)
        m.save_draft()
        print(f"✓ {label} 已换封面并保存")
    except m.Abort as e:
        print(f"[x] {label} 中止：{e}（未保存，草稿保持原样）")
        return 3
    return 0


if __name__ == "__main__":
    main()
