#!/usr/bin/env python3
"""文字游戏叙事结构校验器。

用法:
    python3 check_story.py check story.json
    python3 check_story.py simulate story.json -n 2000

只依赖 Python 3 标准库。数据结构见 templates/story.json。
"""

import argparse
import json
import random
import sys
from collections import defaultdict


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_index(story):
    nodes = story.get("nodes", [])
    by_id = {}
    for n in nodes:
        nid = n.get("id")
        if not nid:
            raise SystemExit("节点缺少 id: %s" % json.dumps(n, ensure_ascii=False)[:80])
        if nid in by_id:
            raise SystemExit("节点 id 重复: %s" % nid)
        by_id[nid] = n
    incoming = defaultdict(int)
    for n in nodes:
        for c in n.get("choices", []):
            incoming[c.get("to")] += 1
    return by_id, incoming


def start_nodes(story, by_id, incoming):
    turns = [n.get("turn", 0) for n in by_id.values()]
    if not turns:
        return []
    first = min(turns)
    cand = [n for n in by_id.values() if n.get("turn", 0) == first and incoming[n["id"]] == 0]
    if not cand:
        cand = [n for n in by_id.values() if n.get("turn", 0) == first]
    return [n["id"] for n in cand]


def cmd_check(story, gap_limit=3):
    by_id, incoming = build_index(story)
    nodes = list(by_id.values())
    issues = []

    for n in nodes:
        nid = n["id"]
        for i, c in enumerate(n.get("choices", [])):
            to = c.get("to")
            if to not in by_id:
                issues.append(("DANGLING", nid, "第 %d 个选项「%s」指向不存在的节点 %s"
                               % (i + 1, c.get("label", ""), to)))
        if not n.get("choices") and not n.get("ending"):
            issues.append(("DEADEND", nid, "既没有选项也没有结局标记，玩家会卡死"))

    starts = start_nodes(story, by_id, incoming)
    if not starts:
        issues.append(("NO_START", "-", "找不到起始节点（没有第 1 回合的节点）"))
    seen = set()
    stack = list(starts)
    while stack:
        nid = stack.pop()
        if nid in seen or nid not in by_id:
            continue
        seen.add(nid)
        for c in by_id[nid].get("choices", []):
            stack.append(c.get("to"))
    for n in nodes:
        if n["id"] not in seen:
            issues.append(("ORPHAN", n["id"], "没有任何路径能到达这个节点"))

    for n in nodes:
        choices = n.get("choices", [])
        if len(choices) >= 2:
            sigs = set()
            for c in choices:
                sig = json.dumps([c.get("to"), c.get("effects", {}), c.get("requires", {}),
                                  c.get("sets", [])], sort_keys=True, ensure_ascii=False)
                sigs.add(sig)
            if len(sigs) == 1:
                issues.append(("FAKE_CHOICE", n["id"],
                               "全部 %d 个选项效果与去向完全相同，等于没有选择" % len(choices)))

    threads = story.get("threads", [])
    tids = [t["id"] for t in threads]
    per_thread = defaultdict(set)
    for n in nodes:
        for t in n.get("threads", []):
            if t not in tids:
                issues.append(("UNKNOWN_THREAD", n["id"], "节点标了未声明的线程 %s" % t))
            per_thread[t].add(n.get("turn", 0))
    turns = sorted({n.get("turn", 0) for n in nodes})
    for t in threads:
        got = sorted(per_thread.get(t["id"], ()))
        if not got:
            issues.append(("BROKEN_THREAD", t["id"], "这条线程在全游戏里没有任何节点"))
            continue
        span = [x for x in turns if got[0] <= x <= turns[-1]]
        run = 0
        worst = 0
        worst_end = None
        for x in span:
            if x in got:
                run = 0
            else:
                run += 1
                if run > worst:
                    worst = run
                    worst_end = x
        if worst > gap_limit:
            issues.append(("BROKEN_THREAD", t["id"],
                           "连续 %d 个回合没有节点（断到第 %s 回合），上限 %d"
                           % (worst, worst_end, gap_limit)))

    for e in story.get("endings", []):
        if e.get("when", {}).get("reachable_check") is False:
            continue

    return issues, seen, starts


def effects_apply(state, effects):
    for k, v in (effects or {}).items():
        state[k] = state.get(k, 0) + v


def clamp(story, state):
    stats = story.get("stats", {})
    for k, cfg in stats.items():
        if k not in state:
            continue
        lo = cfg.get("min")
        hi = cfg.get("max")
        if lo is not None and state[k] < lo:
            state[k] = lo
        if hi is not None and state[k] > hi:
            state[k] = hi


def meets(story, state, flags, requires):
    if not requires:
        return True
    for f in requires.get("flags", []):
        if f not in flags:
            return False
    for k, cond in (requires.get("stats") or {}).items():
        val = state.get(k, 0)
        if "min" in cond and val < cond["min"]:
            return False
        if "max" in cond and val > cond["max"]:
            return False
    return True


def ending_match(story, state, flags, turn, when):
    if not when:
        return False
    if "turn" in when and turn < when["turn"]:
        return False
    tmax = when.get("turn_max")
    if tmax is not None and turn > tmax:
        return False
    for f in when.get("flags", []):
        if f not in flags:
            return False
    for f in when.get("not_flags", []):
        if f in flags:
            return False
    for k, cond in (when.get("stats") or {}).items():
        val = state.get(k, 0)
        if "min" in cond and val < cond["min"]:
            return False
        if "max" in cond and val > cond["max"]:
            return False
    return True


def cmd_simulate(story, runs=2000, seed=7):
    rng = random.Random(seed)
    by_id, incoming = build_index(story)
    starts = start_nodes(story, by_id, incoming)
    by_turn = defaultdict(list)
    for n in by_id.values():
        by_turn[n.get("turn", 0)].append(n["id"])

    stats_cfg = story.get("stats", {})
    hits = defaultdict(int)
    stuck = 0
    truncated = 0
    obs = {k: [None, None] for k in stats_cfg}
    state0 = {k: v.get("start", 0) for k, v in stats_cfg.items()}

    for _ in range(runs):
        if not starts:
            break
        nid = rng.choice(starts)
        state = dict(state0)
        flags = set()
        ending = None
        steps = 0
        limit = 4 * max(1, len(by_turn)) + 10
        while steps < limit:
            steps += 1
            node = by_id[nid]
            turn = node.get("turn", 0)
            effects_apply(state, node.get("effects"))
            flags.update(node.get("sets", []))
            clamp(story, state)
            if node.get("ending"):
                ending = node["ending"]
                break
            for e in story.get("endings", []):
                if node.get("trigger") and e["id"] in node["trigger"]:
                    if ending_match(story, state, flags, turn, e.get("when")) and ending is None:
                        ending = e["id"]
            if ending:
                break

            choices = [c for c in node.get("choices", [])
                       if meets(story, state, flags, c.get("requires"))]
            if choices:
                c = rng.choice(choices)
                effects_apply(state, c.get("effects"))
                flags.update(c.get("sets", []))
                clamp(story, state)
                nxt = c.get("to")
                if nxt not in by_id:
                    nid = None
                    break
                nid = nxt
                continue

            later = by_turn.get(turn + 1, [])
            pool = [x for x in later if set(by_id[x].get("threads", [])) & set(node.get("threads", []))]
            pool = pool or later
            if pool:
                nid = rng.choice(pool)
                continue
            for e in sorted(story.get("endings", []), key=lambda x: -x.get("priority", 0)):
                if ending_match(story, state, flags, turn, e.get("when")):
                    ending = e["id"]
                    break
            if not ending:
                stuck += 1
            break
        else:
            truncated += 1

        if nid is None:
            stuck += 1
        if ending:
            hits[ending] += 1
        for k in obs:
            v = state.get(k, 0)
            lo, hi = obs[k]
            obs[k] = [v if lo is None else min(lo, v), v if hi is None else max(hi, v)]

    return hits, stuck, truncated, obs, runs


def main():
    ap = argparse.ArgumentParser(description="文字游戏叙事结构校验器")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="静态检查")
    c.add_argument("file")
    c.add_argument("--gap", type=int, default=3, help="线程允许连续断线的回合数，默认 3")
    s = sub.add_parser("simulate", help="随机模拟，估算结局覆盖率")
    s.add_argument("file")
    s.add_argument("-n", "--runs", type=int, default=2000)
    s.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    story = load(args.file)

    if args.cmd == "check":
        issues, seen, starts = cmd_check(story, args.gap)
        nodes = story.get("nodes", [])
        print("节点 %d 个，可达 %d 个，起始 %s" % (len(nodes), len(seen), ", ".join(starts) or "无"))
        if not issues:
            print("✅ 静态检查通过：无悬空引用、无孤儿、无死路、无线程断线、无假选择")
            return
        order = ["DANGLING", "NO_START", "ORPHAN", "DEADEND", "FAKE_CHOICE",
                 "BROKEN_THREAD", "UNKNOWN_THREAD"]
        issues.sort(key=lambda x: order.index(x[0]) if x[0] in order else 99)
        print("发现 %d 个问题：" % len(issues))
        for kind, where, msg in issues:
            print("  [%-14s] %-14s %s" % (kind, where, msg))
        hard = sum(1 for i in issues if i[0] in ("DANGLING", "NO_START", "ORPHAN", "DEADEND"))
        sys.exit(1 if hard else 0)

    hits, stuck, truncated, obs, runs = cmd_simulate(story, args.runs, args.seed)
    endings = story.get("endings", [])
    print("随机模拟 %d 局" % runs)
    print("\n结局覆盖率：")
    for e in sorted(endings, key=lambda x: -hits.get(x["id"], 0)):
        n = hits.get(e["id"], 0)
        flag = "  ← 从未触发，检查条件" if n == 0 else ""
        print("  %-22s %5d 局  %5.1f%%%s" % (e.get("title", e["id"]), n, 100.0 * n / runs, flag))
    miss = [e for e in endings if hits.get(e["id"], 0) == 0]
    print("\n属性取值范围：")
    for k, cfg in obs.items():
        lo, hi = cfg
        print("  %-12s %s .. %s（设定 %s .. %s）"
              % (k, lo, hi, story.get("stats", {}).get(k, {}).get("min", "-"),
                 story.get("stats", {}).get(k, {}).get("max", "-")))
    if stuck:
        print("\n⚠️  %d 局（%.1f%%）走到了没有任何出口的状态" % (stuck, 100.0 * stuck / runs))
    if truncated:
        print("⚠️  %d 局步数超限，可能存在回路" % truncated)
    if miss:
        print("\n%d 个结局从未触发：%s" % (len(miss), "、".join(e["id"] for e in miss)))
        sys.exit(1)


if __name__ == "__main__":
    main()
