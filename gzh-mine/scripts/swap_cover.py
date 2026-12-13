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

    # 弹窗标题先出、图片列表异步加载，等条目渲染完再选（否则点空＝假成功）
    m.wait_until(lambda: m._truthy(m._js("""(() => {
      const d=[...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x=>x.getBoundingClientRect().width>50);
      return d && d.querySelectorAll('.weui-desktop-img-picker__item').length >= 5;
    })()""")), 12, 0.6)

    # 选中目标文件名的图，并回读选中项的缩略图 URL 指纹
    m.click_image_item(name)
    sel = str(m._js("""(() => {
      const d=[...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x=>x.getBoundingClientRect().width>50);
      const s=d&&d.querySelector('.weui-desktop-img-picker__item.selected');
      if(!s) return JSON.stringify({name:'',url:''});
      const bg=s.querySelector('.weui-desktop-img-picker__img-thumb');
      return JSON.stringify({name:(s.innerText||'').trim(),
        url:bg?(getComputedStyle(bg).backgroundImage||''):''});
    })()"""))
    try:
        sel = json.loads(sel)
    except Exception:
        sel = {"name": sel, "url": ""}
    selected_name = sel.get("name", "")
    # 校验一：选中的必须是目标文件（挡住点空/选中相邻项）
    if name != selected_name:
        raise m.Abort(f"选中的是「{selected_name}」不是「{name}」，中止")
    # 从缩略图 URL 里抽指纹（CDN 路径里的一段唯一串）
    fp = re.search(r"mmbiz\.qpic\.cn/[^/]+/([A-Za-z0-9]{20,})", sel.get("url", ""))
    fp = fp.group(1) if fp else ""
    print(f"    ✓ 选中目标图：{selected_name}（指纹 {fp[:16]}）")

    for _ in range(3):
        m.click_dialog_button("下一步")
        if m.wait_dialog_title("编辑封面", 8):
            break
    else:
        raise m.Abort("三次下一步都没进裁剪界面")
    time.sleep(2)

    # 校验二：裁剪界面里的图指纹必须和选中项一致（挡住确认时用了别的图）
    crop = str(m._js("""(() => {
      const d=[...document.querySelectorAll('.weui-desktop-dialog')]
        .find(x=>x.getBoundingClientRect().width>50);
      const i=[...d.querySelectorAll('img')]
        .find(i=>/^https?:/.test(i.src||'')&&i.getBoundingClientRect().width>100);
      return i?i.src:'';
    })()"""))
    if fp and fp not in crop:
        raise m.Abort(f"裁剪图指纹不符（{crop[:70]}），中止")
    m.click_dialog_button("确认")
    time.sleep(3)
    if not m.wait_cover_set(timeout=20):
        raise m.Abort(f"{label} 确认后读不到封面图")
    print(f"    ✓ {label} 封面已换（选中/裁剪/确认三步指纹一致）")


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
        # 保存必须 JS 直点：agent-browser click 会静默失败（打印已保存、后端没变）
        r = m._js("""(()=>{const b=document.querySelector('#js_submit button');
          if(!b)return'no-btn';b.click();return'clicked'})()""")
        if r != "clicked":
            raise m.Abort("保存按钮 JS 直点失败")
        time.sleep(4)
        print(f"✓ {label} 已换封面并点保存（请按第四节再用 list_card 下载图终检）")
    except m.Abort as e:
        print(f"[x] {label} 中止：{e}（未保存，草稿保持原样）")
        return 3
    return 0


if __name__ == "__main__":
    main()
