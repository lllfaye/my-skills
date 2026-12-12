#!/usr/bin/env python3
"""封面 1:1 自检：算出微信会把首图哪里裁掉，并判断字会不会被切。

为什么需要这个脚本
------------------
公众号编辑器里**只有一处上传封面的位置**，比例 2.35:1。转发卡片用的 1:1
不是第二次上传，是微信用 CSS 从这张首图里现裁的：

    .card-cover-img { width: 235%; transform: translate(-29%, 0%) }

也就是把首图横向放大到 235%、再左移 29%，可视窗口落在首图宽度的
[29.0%, 71.55%] —— 中间 42.55% 那一块，垂直居中。

已发布文章的分享封面（`msg_cdn_url`）实测就是这张 2.35:1 首图本身
（D20 拿到 1280x544），说明后端只存一张，1:1 是渲染时裁的。
所以「方图」不是要传的第二张图，是**一张自检图**。

字的宽度一旦超过 654px（1536 宽的 42.55%），裁出来的 1:1 就是断头断尾。

用法
----
    python3 cover_check.py 封面D21-要自己提-首图.png
    python3 cover_check.py --dir ~/Documents/Obsidian/微信公众号/附件/封面

输出 `<同名>-方图.png`（1:1 自检图）+ 一行结论。退出码：安全 0，贴边 1。
"""
from __future__ import annotations

import argparse
import glob
import os
import struct
import subprocess
import sys

# 微信 1:1 取景窗口：首图宽度的中间 42.55%（29.0% ~ 71.55%）
WIN_RATIO = 0.4255

# 首图标准比例，用来判断输入对不对
ASPECT = 2.35

# 本号封面底色 #1B3A5C，压成一行后背景亮度约 33，白字列约 85-95
BG_LUMA = 45.0

# 边缘留白低于这个比例就算贴边（字的笔画已经顶到裁切线上）
TOUCH = 0.005


def dims(path):
    p = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", path],
                       capture_output=True, text=True)
    w = h = 0
    for line in p.stdout.splitlines():
        line = line.strip()
        if line.startswith("pixelWidth:"):
            w = int(line.split(":")[1])
        elif line.startswith("pixelHeight:"):
            h = int(line.split(":")[1])
    return w, h


def row_profile(png, cols=654):
    """把图压成 1 行，返回每列的平均亮度。用亮度找字横向占到哪。"""
    tmp, bmp = "/tmp/_gzm_rp.png", "/tmp/_gzm_rp.bmp"
    subprocess.run(["sips", "-z", "1", str(cols), png, "--out", tmp],
                   capture_output=True)
    subprocess.run(["sips", "-s", "format", "bmp", tmp, "--out", bmp],
                   capture_output=True)
    d = open(bmp, "rb").read()
    off = struct.unpack("<I", d[10:14])[0]
    w = struct.unpack("<i", d[18:22])[0]
    out = []
    for x in range(w):
        b, g, r = d[off + x * 3], d[off + x * 3 + 1], d[off + x * 3 + 2]
        out.append(0.299 * r + 0.587 * g + 0.114 * b)
    return out


def edge_margin(png):
    """字离左右裁切线还有多少留白（比例）。返回 (左, 右)，无字返回 None。"""
    p = row_profile(png)
    n = len(p)
    bright = [i for i, v in enumerate(p) if v > BG_LUMA]
    if not bright:
        return None
    return bright[0] / n, (n - 1 - bright[-1]) / n


def check(img_path, out_path=None, quiet=False):
    """裁出微信 1:1 取景框并判安全。返回 (方图路径, 边长, 是否安全)。"""
    img_path = os.path.expanduser(img_path)
    if not os.path.exists(img_path):
        raise SystemExit(f"[x] 文件不存在：{img_path}")

    w, h = dims(img_path)
    if not w or not h:
        raise SystemExit(f"[x] 读不到尺寸：{img_path}")

    ratio = w / h
    if abs(ratio - ASPECT) > 0.08:
        print(f"[!] 这张不是 2.35:1（实际 {ratio:.2f}:1）——"
              f"封面位置只接受 2.35:1，先裁成 1536x654 再来")

    side = round(w * WIN_RATIO)
    if side > h:
        print(f"[!] 取景框 {side}px 比图高 {h}px 还大，这张图不够宽，"
              f"微运会缩着裁，实际会比这里更糊")
        side = h

    if out_path is None:
        base, _ = os.path.splitext(img_path)
        out_path = base.replace("-首图", "") + "-方图.png"

    # sips -c 是居中裁：x 居中、y 居中，正好等于微信的取景窗口
    subprocess.run(["sips", "-c", str(side), str(side), img_path,
                    "--out", out_path], capture_output=True, check=False)

    margins = edge_margin(out_path)
    if margins is None:
        safe, verdict = True, "整块没字（纯背景），不存在被切"
    else:
        L, R = margins
        safe = L >= TOUCH and R >= TOUCH
        if safe:
            verdict = f"字完整（左留白 {L:.1%}，右留白 {R:.1%}）"
        else:
            verdict = f"⚠ 字贴到裁切线上（左 {L:.1%}，右 {R:.1%}），转发卡片会断头断尾"

    if not quiet:
        print(f"[ok] 1:1 取景框：{side}x{side}（首图 {w}x{h} 的中间 {WIN_RATIO:.2%}）")
        print(f"[ok] 自检图：{out_path}")
        print(f"\n    {verdict}")
        if not safe:
            print()
            print("    怎么改：字宽压到 %dpx 以内（首图宽的 42.55%%），"
                  % round(w * WIN_RATIO))
            print("    或者拆成两行、每行 2 字，用高度换宽度。")
            print("    两侧那 %dpx 只放装饰（纹理、拉长的橙线），不放信息。"
                  % round(w * (1 - WIN_RATIO) / 2))
        print("\n    这张方图不用上传，微信自己裁；看一眼就行。")

    return out_path, side, safe


def main():
    ap = argparse.ArgumentParser(description="按微信规则裁出封面 1:1 自检图并判安全")
    ap.add_argument("image", nargs="?", help="首图路径")
    ap.add_argument("--dir", help="批量处理目录下所有 *-首图.png")
    ap.add_argument("--out", help="指定输出路径")
    a = ap.parse_args()

    if a.dir:
        files = sorted(glob.glob(os.path.join(os.path.expanduser(a.dir), "*-首图.png")))
        if not files:
            print(f"[x] {a.dir} 下没有 *-首图.png")
            return 1
        bad = []
        for f in files:
            _, _, safe = check(f, quiet=True)
            margins = edge_margin(f.replace("-首图", "-方图"))
            info = "整块无字" if margins is None else f"L{margins[0]:.1%} R{margins[1]:.1%}"
            print(f"{'  ✓ 安全' if safe else '  ⚠ 贴边'}  {info:<16} {os.path.basename(f)}")
            if not safe:
                bad.append(os.path.basename(f))
        print(f"\n{len(bad)}/{len(files)} 张贴边")
        if bad:
            print("  " + "、".join(x.replace("封面", "").replace("-首图.png", "") for x in bad))
        return 0 if not bad else 1

    if not a.image:
        ap.error("要么给一张图，要么用 --dir")
    _, _, safe = check(a.image, a.out)
    return 0 if safe else 1


if __name__ == "__main__":
    sys.exit(main())
