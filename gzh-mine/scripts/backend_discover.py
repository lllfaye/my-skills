#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读探测微信后台结构，为 set_draft_meta.py 采集真实选择器。

为什么单独一步：
    微信后台没有稳定的 id / class，凭印象写选择器只有两种结果——
    点错，或者静默失效（看起来成功，其实没设上）。所以先只看不动。

它做什么：
    1. 用 baoyu 那份 Chrome profile 打开 mp.weixin.qq.com（登录态共用，只需扫一次码）
    2. 判断是否已登录，没登录就提示你扫码
    3. 把当前页面的可交互元素树（含 @eN 引用）导出成文本 + JSON
    4. 不点击、不填表、不保存，什么都不改

用法：
    python3 scripts/backend_discover.py
    python3 scripts/backend_discover.py --url "https://mp.weixin.qq.com/..."

产出：
    附件/后台快照-<时间>.txt   人看的元素树
    附件/后台快照-<时间>.json  机器读的元素树（含 ref / role / name / selector 线索）
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HOME = Path.home()
PROFILE = HOME / "Library/Application Support/baoyu-skills/chrome-profile"
SESSION = "gzh-meta"
WECHAT_HOME = "https://mp.weixin.qq.com/"


def run(args, timeout=120):
    cmd = ["agent-browser", "--session", SESSION] + args
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        return 127, "", "找不到 agent-browser 命令"
    except subprocess.TimeoutExpired:
        return 124, "", f"超时 {timeout}s：{' '.join(cmd)}"
    return p.returncode, p.stdout, p.stderr


def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--url", default=WECHAT_HOME, help="要打开的后台页面，默认首页")
    ap.add_argument("--out-dir", default=None, help="快照输出目录，默认 <cwd>/附件")
    ap.add_argument("--headless", action="store_true", help="不显示窗口（默认显示，因为可能要看二维码）")
    a = ap.parse_args()

    if not shutil.which("agent-browser"):
        print("[x] 没装 agent-browser。先跑一次 agent-browser install")
        return 1

    out_dir = Path(a.out_dir).expanduser() if a.out_dir else Path.cwd() / "附件"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%m%d-%H%M%S")

    profile_args = ["--profile", str(PROFILE)] if PROFILE.exists() else []
    if not PROFILE.exists():
        print(f"[!] profile 不存在：{PROFILE}")
        print("    会用一个全新 profile，需要扫码登录；扫完后登录态留在该 profile 里")
        PROFILE.mkdir(parents=True, exist_ok=True)
        profile_args = ["--profile", str(PROFILE)]

    print(f"[·] 打开 {a.url}")
    window_args = [] if a.headless else ["--headed"]
    code, out, err = run(window_args + profile_args + ["open", a.url], timeout=180)
    if code != 0:
        print(f"[x] 打开失败（{code}）")
        print((err or out)[:800])
        return code

    # 给页面留时间渲染，登录态校验和首屏脚本都要时间
    time.sleep(4)

    print("[·] 抓取元素树")
    code, text, err = run(["snapshot", "-i"], timeout=180)
    if code != 0:
        print(f"[x] snapshot 失败（{code}）")
        print((err or text)[:800])
        return code

    txt_path = out_dir / f"后台快照-{stamp}.txt"
    txt_path.write_text(text, encoding="utf-8")

    json_path = None
    ccode, jout, jerr = run(["snapshot", "-i", "--json"], timeout=180)
    if ccode == 0 and jout.strip():
        json_path = out_dir / f"后台快照-{stamp}.json"
        try:
            json.loads(jout)          # 校验是合法 JSON 再落盘
            json_path.write_text(jout, encoding="utf-8")
        except json.JSONDecodeError:
            json_path.write_text(jout, encoding="utf-8")
            print("[!] snapshot --json 的输出不是合法 JSON，原样存了，先看 .txt")

    # 登录判断：出现扫码/登录字样，且没有草稿箱类入口
    low = text.lower()
    need_login = ("扫码" in text or "登录" in text or "login" in low) and (
        "草稿" not in text and "发表" not in text and "内容管理" not in text
    )

    print()
    print(f"[ok] 元素树：{txt_path}")
    if json_path:
        print(f"[ok] JSON  ：{json_path}")
    print()

    if need_login:
        print("[!] 看起来未登录。")
        print("    浏览器窗口应该已经打开并显示二维码，用微信扫码，然后重新跑一次这个脚本：")
        print(f"    python3 {Path(__file__).name}")
        print("    登录态会留在 profile 里，之后不用再扫。")
        print()
        print("    首次扫完如果窗口被关掉了，重跑会自动带上登录态。")
        return 3

    print("[ok] 看起来已登录。")
    print()
    print("接下来：在 .txt 里找下面这几处的 ref，告诉我，我据此写 set_draft_meta.py 的配置：")
    for hint in ["草稿箱", "选择封面", "摘要", "合集", "原创", "保存"]:
        hits = [l for l in text.splitlines() if hint in l]
        if hits:
            print(f"  含「{hint}」：")
            for l in hits[:3]:
                print(f"    {l.strip()[:120]}")
        else:
            print(f"  含「{hint}」：当前页没有（可能要先进草稿箱列表）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
