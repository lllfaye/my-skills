#!/usr/bin/env python3
"""封面 1:1 自检：算出微信会把首图哪里裁掉，输出那张方图。

为什么需要这个脚本
------------------
公众号编辑器里**只有一处上传封面的位置**，比例 2.35:1。转发卡片用的 1:1
不是第二次上传，是微信用 CSS 从这张首图里现裁的：

    .card-cover-img { width: 235%; transform: translate(-29%, 0%) }

也就是把首图横向放大到 235%、再左移 29%，可视窗口正好落在
首图宽度的 [29.0%, 71.55%] —— 中间 42.55% 的那一块，垂直居中。

所以「方图」不是要传的第二张图，是**一张自检图**：提前看到转发卡片长什么样。
字要是超出了中间这块，转发出去就是被切两头的。

用法
----
    python3 cover_check.py 封面D21-要自己提-首图.png
    python3 cover_check.py --dir ~/Documents/Obsidian/微信公众号/附件/封面

输出 `<同名>-方图.png`，再打一行结论。
"""
from __future__ import annotations

import argparse
import glob
import os
import subprocess
import sys

# 微信 1:1 取景窗口：首图宽度的中间 42.55%（29.0% ~ 71.55%）
WIN_RATIO = 0.4255

# 首图标准比例，用来判断输入对不对
ASPECT = 2.35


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


def check(img_path, out_path=None, quiet=False):
    """裁出微信 1:1 取景框 → 返回 (方图路径, 窗口尺寸, 是否安全)。"""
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
        print(f"[!] 取景框 {side}px 比图高 {h}px 还大，说明这张图不够宽，"
              f"微运会缩着裁，实际效果会比这里更糊")
        side = h

    if out_path is None:
        base, _ = os.path.splitext(img_path)
        out_path = base.replace("-首图", "") + "-方图.png"

    # sips -c 是居中裁：x 居中、y 居中，正好等于微信的取景窗口
    subprocess.run(["sips", "-c", str(side), str(side), img_path,
                    "--out", out_path], capture_output=True, check=False)

    if not quiet:
        print(f"[ok] 1:1 取景框：{side}x{side}（首图 {w}x{h} 的中间 {WIN_RATIO:.2%}）")
        print(f"[ok] 自检图：{out_path}")
        print()
        print("    这张方图**不用上传**，打开看一眼就行：")
        print("    字被切了 → 首图的字超出了中间那块 → 缩窄字宽或把核心词挪到中间")
        print("    字完整   → 转发卡片就是这个样子，可以发了")

    return out_path, side, side <= h


def main():
    ap = argparse.ArgumentParser(description="按微信规则裁出封面 1:1 自检图")
    ap.add_argument("image", nargs="?", help="首图路径")
    ap.add_argument("--dir", help="批量处理目录下所有 *-首图.png")
    ap.add_argument("--out", help="指定输出路径")
    a = ap.parse_args()

    if a.dir:
        files = sorted(glob.glob(os.path.join(os.path.expanduser(a.dir), "*-首图.png")))
        if not files:
            print(f"[x] {a.dir} 下没有 *-首图.png")
            return 1
        for f in files:
            print(f"== {os.path.basename(f)}")
            check(f)
            print()
        return 0

    if not a.image:
        ap.error("要么给一张图，要么用 --dir")
    check(a.image, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
