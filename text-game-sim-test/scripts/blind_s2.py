#!/usr/bin/env python3
"""S2 盲玩基线驱动（真实点击，只读玩家可见文本）
==================================================
通过 agent-browser CLI 在真实浏览器里点按钮，逐屏读 `document.body.innerText` 与
可见 button，不读游戏源码/内部状态。策略是「读提示的新手」——按界面上的
「今日最划算」建议办事；事件/弹窗取第一个非过场选项；入夜、继续、知道了跟着主按钮走。
这是**脚本化的新手**，不是真人；报告里照实这么写。

用法：
  export TGSIM_SESSION=<agent-browser session id>     # scripts/ab.sh 同款
  python3 scripts/blind_s2.py --root <项目根> --url http://127.0.0.1:8765/index.html [--config my-ui.json]
输出：
  <root>/qa/sim/runs/blind-s2.jsonl                 每步 {step, day, text, buttons, chosen}
  <root>/qa/sim/screens/blind-desktop/*.png         按日/关键屏截图（day-01..、step-NNN、ending）

调试提示：改完驱动先 `--max-steps 12 --log /tmp/b.jsonl --shots /tmp/b` 冒烟，再跑全量；
一次完整局 ~300 步 × 每步 2~3 次 agent-browser 调用，整局要几分钟，别每改一行就跑整局。

换一个游戏：界面词表在 DEFAULT_VOCAB，用 --config JSON 覆盖任意键即可；
如果目标游戏的按钮不是 button/弹窗结构，改 decide() 的分支即可（别加内部状态读取）。
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import time

DEFAULT_VOCAB = {
    # 一出现就点的主按钮（按顺序优先）
    "hot": ["知道了 · 办今日的事", "知道了", "继续", "记下了", "跳过 · 直接开局"],
    # 标题页开新局
    "fresh_start": ["新开一局"],
    # 主盘/导航按钮前缀（只算界面外壳，不是行动）
    "board_chrome": [
        "存档", "银", "粮", "民心", "官声", "乡下", "县仓", "市上", "城隍庙", "乡绅府",
        "升堂", "报灾", "换差役", "收状纸", "请客捐粮", "请立牌坊", "查牢房", "收起",
        "坐衙", "故人", "义庄",
    ],
    # 地点卡里的行动按钮前缀（带数值预览，不以空格结尾匹配）
    "card_actions": ["催征", "劝农", "开仓赈济", "买粮", "借贷", "祭城隍", "拜会"],
    # 章节小结弹窗的关闭钮（和其他过场重叠时让位给别的选项）
    "chapter_dismiss": "知道了，接着办",
    # 入夜/过日按钮前缀
    "night": "入夜",
    # 从屏文读「今日最划算：X」提示
    "hint_regex": r"今日最划算：([^（\s]+)",
    # 提示里的行动 → 主盘地点卡名字
    "place_map": {"催征": "乡下", "劝农": "乡下", "赈济": "县仓", "买粮": "市上",
                  "借贷": "市上", "祭城隍": "城隍庙", "拜会": "乡绅府"},
    # 结局页特征按钮（出现即停，不再点「复制凭据」之类）
    "ending_marks": ["复制本局凭据", "回到首页", "看彩蛋", "重新开始"],
    # 每天第一次见到的日号截图正则
    "day_regex": r"第\s*(\d+)\s*日",
    # 开局清状态
    "reset_js": "localStorage.clear(); sessionStorage.clear(); location.reload()",
}


def sh(ab_bin, session, *args, timeout=30):
    r = subprocess.run([ab_bin, *args, "--session", session],
                       capture_output=True, text=True, timeout=timeout)
    return (r.stdout or "") + (r.stderr or "")


def observe(ab_bin, session):
    js = ('(()=>{const bs=[...document.querySelectorAll("button")].filter(e=>e.offsetParent!==null)'
          '.map(e=>({t:e.innerText.replace(/\\s+/g," ").trim(),d:!!e.disabled}));'
          'return JSON.stringify({text:document.body.innerText.replace(/\\n{2,}/g,"\\n"), buttons:bs})})()')
    out = sh(ab_bin, session, "eval", js).strip()
    # agent-browser eval 把字符串再 JSON 一次：先按整体解，失败再抽引号里的那段
    try:
        raw = json.loads(out)
    except Exception:
        m = re.search(r'^(".*")\s*$', out, re.S)
        raw = json.loads(m.group(1)) if m else out
    return json.loads(raw)


def click_text(ab_bin, session, prefix):
    """snapshot -i 找可见未禁用且文字以 prefix 开头的按钮，逐个 @ref 试到成功。"""
    out = sh(ab_bin, session, "snapshot", "-i")
    refs = []
    for line in out.splitlines():
        m = re.match(r'^\s*- button "(.*?)" \[(.*?)ref=(e\d+)\]', line)
        if not m:
            continue
        name, mid, ref = m.group(1), m.group(2), m.group(3)
        if "disabled" in mid:
            continue
        if name == prefix or name.startswith(prefix):
            refs.append(ref)
    for ref in refs:
        res = sh(ab_bin, session, "click", "@" + ref)
        if "✓" in res or "Done" in res:
            return True
    return False


def is_chrome(name, v):
    return name.startswith(tuple(v["board_chrome"]))


def is_board(name, v):
    return is_chrome(name, v) or any(name == a or name.startswith(a + " ") for a in v["card_actions"])


def decide(o, v):
    """只根据可见文本与可见按钮决定点哪个（返回按钮文字前缀；None = 卡住）。"""
    names = [b["t"] for b in o["buttons"] if not b["d"]]
    text = o["text"]
    for h in v["hot"]:
        if any(n == h for n in names):
            return h
    for fs in v["fresh_start"]:
        hit = next((n for n in names if n.startswith(fs)), None)
        if hit:
            return hit
    extras = [n for n in names if not is_board(n, v)]
    if v["chapter_dismiss"] in extras and len(extras) > 1:
        extras = [n for n in extras if n != v["chapter_dismiss"]]
    if extras:
        return extras[0]
    night = v["night"]
    if any(n.startswith(night) for n in names):
        return night
    if any(n == "收起" for n in names):
        for n in names:
            if n == "收起" or is_chrome(n, v):
                continue
            return n.split(" ")[0]
    m = re.search(v["hint_regex"], text)
    target = m.group(1) if m else None
    if target in v["place_map"]:
        return v["place_map"][target]
    if target:
        for n in names:
            if n.startswith(target):
                return n.split(" ")[0]
    for n in names:
        if not is_chrome(n, v):
            return n
    return None


def main():
    here = pathlib.Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description="S2 盲玩驱动（读提示的新手，真实点击）")
    ap.add_argument("--session", default=os.environ.get("TGSIM_SESSION", ""), help="agent-browser session id（或设 TGSIM_SESSION）")
    ap.add_argument("--root", default=os.getcwd(), help="被测项目根（产物落 <root>/qa/sim/...）")
    ap.add_argument("--ab", default=os.environ.get("TGSIM_AB", "agent-browser"), help="agent-browser 可执行文件")
    ap.add_argument("--log", default="", help="轨迹 JSONL 路径（默认 <root>/qa/sim/runs/blind-s2.jsonl）")
    ap.add_argument("--shots", default="", help="截图目录（默认 <root>/qa/sim/screens/blind-desktop）")
    ap.add_argument("--max-steps", type=int, default=700)
    ap.add_argument("--settle", type=float, default=0.32, help="每次点击后等待秒数")
    ap.add_argument("--reload-wait", type=float, default=1.2)
    ap.add_argument("--config", default="", help="UI 词表覆盖 JSON（键同 DEFAULT_VOCAB）")
    ap.add_argument("--url", default="", help="先打开这个地址（如 http://127.0.0.1:8765/index.html）；大屏/窄屏分别开一次")
    ap.add_argument("--no-reset", action="store_true", help="不清 localStorage、不刷新（接着当前页走）")
    a = ap.parse_args()

    if not a.session:
        ap.error("缺少 --session / TGSIM_SESSION")
    vocab = dict(DEFAULT_VOCAB)
    if a.config:
        with open(a.config, encoding="utf-8") as f:
            vocab.update(json.load(f))

    root = pathlib.Path(a.root).resolve()
    log_path = pathlib.Path(a.log) if a.log else root / "qa/sim/runs/blind-s2.jsonl"
    shot_dir = pathlib.Path(a.shots) if a.shots else root / "qa/sim/screens/blind-desktop"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    shot_dir.mkdir(parents=True, exist_ok=True)

    if a.url:
        sh(a.ab, a.session, "open", a.url)
        time.sleep(a.reload_wait)
    if not a.no_reset:
        sh(a.ab, a.session, "eval", vocab["reset_js"])
        time.sleep(a.reload_wait)

    ended = False
    stuck_reason = None
    steps = 0
    last_day = None
    with open(log_path, "w", encoding="utf-8") as logf:
        while steps < a.max_steps:
            try:
                o = observe(a.ab, a.session)
            except Exception as e:  # noqa: BLE001
                print("obs error", e, flush=True)
                time.sleep(1)
                continue
            text = o["text"]
            names = [b["t"] for b in o["buttons"] if not b["d"]]
            m = re.search(vocab["day_regex"], text)
            day = int(m.group(1)) if m else None
            if day and day != last_day:
                last_day = day
                sh(a.ab, a.session, "screenshot", str(shot_dir / f"day-{day:02d}.png"))

            # 结局页：只判可见按钮特征，不往下点
            if steps > 10 and any(n.startswith(tuple(vocab["ending_marks"])) for n in names):
                logf.write(json.dumps({"step": steps, "day": day, "text": text[-1600:],
                                       "buttons": [b["t"] for b in o["buttons"]], "chosen": None,
                                       "note": "ending"}, ensure_ascii=False) + "\n")
                sh(a.ab, a.session, "screenshot", str(shot_dir / "ending.png"))
                ended = True
                break

            choice = decide(o, vocab)
            logf.write(json.dumps({"step": steps, "day": day, "text": text[-1600:],
                                   "buttons": [b["t"] for b in o["buttons"]], "chosen": choice},
                                  ensure_ascii=False) + "\n")
            logf.flush()
            if not choice:
                stuck_reason = f"NO_CHOICE buttons={names[:8]}"
                sh(a.ab, a.session, "screenshot", str(shot_dir / f"stuck-step-{steps}.png"))
                print(f"[{steps}] {stuck_reason}", flush=True)
                break
            if not click_text(a.ab, a.session, choice):
                stuck_reason = f"CLICK_FAILED {choice!r} buttons={names[:8]}"
                sh(a.ab, a.session, "screenshot", str(shot_dir / f"stuck-step-{steps}.png"))
                print(f"[{steps}] {stuck_reason}", flush=True)
                break
            steps += 1
            if steps % 20 == 0:
                print(f"progress step={steps} day={day} chosen={choice}", flush=True)
            if steps % 10 == 0:
                sh(a.ab, a.session, "screenshot", str(shot_dir / f"step-{steps:03d}.png"))
            time.sleep(a.settle)

        console = ""
        try:
            console = sh(a.ab, a.session, "errors")[:2000]
        except Exception as e:  # noqa: BLE001
            console = f"errors-cmd-failed: {e}"
        logf.write(json.dumps({"type": "meta", "steps": steps, "ended": ended,
                               "stuck": stuck_reason, "console": console},
                              ensure_ascii=False) + "\n")
    print(json.dumps({"log": str(log_path), "shots": str(shot_dir), "steps": steps,
                      "ended": ended, "stuck": stuck_reason}, ensure_ascii=False))
    return 0 if ended else 1


if __name__ == "__main__":
    sys.exit(main())
