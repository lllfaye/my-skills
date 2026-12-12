#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
validate_structure.py —— 互动影游节点图结构校验器

功能：读取 05_节点明细表.csv，校验分支结构是否落在"可控体量区间"，
      防止出现无限分叉、变量爆炸、选择点过密/过疏、选项数越档 等常见问题。

用法：
    python3 validate_structure.py /path/to/05_节点明细表.csv --platform A
    python3 validate_structure.py /path/to/05_节点明细表.csv --platform B --max-depth 4

退出码：0 = 通过（仅有提示级），1 = 存在警告级问题，2 = 存在错误级问题。

平台档位（由 --platform 指定，来自 SKILL Q1 目标投放平台）：
  A = 微信小程序/抖音互动视频（轻量）：单局10-20分、每1-2分一选、深度≤2、变量≤5、选项默认2(≤3)
  B = Steam/手机原生App（中重度）：单局60-180分、每4-8分一选、深度≤3、变量≤15、选项2-4
  C = PC网页/文字互动（试水）：同 A 体量，不要求实拍素材

校验项（依据行业黄金法则）：
  1. 分叉深度：任意一条从根到结局路径上的连续 Scene 分叉数不超过 max-depth（档位默认 A=2/B=3）。
  2. 变量数量：出现过的写变量（write）去重后不超过 max-vars（档位默认 A=5/B=15）[citation:8]。
  3. 选择点密度：统计 Choice 节点数 / 估算总分钟数（按每 Scene 平均分钟粗估），
     A 档应落在 1–2 分钟/个，B 档应落在 4–8 分钟/个[citation:8]。
  4. 单节点选项数：每个 Choice 的选项数不得超过档位上限（A 默认 2、偶可 3；B 可 2-4），
     且不得少于 2（<2 即伪选择）[citation:2]。
  5. 结局编号唯一性：BE/NE/TE 编号不得重复。
  6. 孤立节点：所有节点的目标节点必须存在（无悬空跳转）。
  7. 每个 Choice 至少 2 个有效选项，且每个选项必须有目标节点。
"""

import argparse
import csv
import re
import sys
from collections import defaultdict

# 平台档位预设（可被命令行参数覆盖）
PLATFORMS = {
    "A": {"max_depth": 2, "max_vars": 5, "scene_minutes": 1.8,
          "density_lo": 1.0, "density_hi": 2.5, "max_options": 3,
          "label": "微信小程序/抖音互动视频（轻量）"},
    "B": {"max_depth": 3, "max_vars": 15, "scene_minutes": 2.0,
          "density_lo": 4.0, "density_hi": 8.0, "max_options": 4,
          "label": "Steam/手机原生App（中重度）"},
    "C": {"max_depth": 2, "max_vars": 5, "scene_minutes": 1.8,
          "density_lo": 1.0, "density_hi": 2.5, "max_options": 3,
          "label": "PC网页/文字互动（试水）"},
}


def log(level, msg):
    tag = {"ERR": "❌ 错误", "WARN": "⚠️  警告", "INFO": "ℹ️  提示"}[level]
    print(f"[{tag}] {msg}")


def parse_args():
    p = argparse.ArgumentParser(description="互动影游节点图结构校验器")
    p.add_argument("csv", help="节点明细表 CSV 路径（05_节点明细表.csv）")
    p.add_argument("--platform", type=str.upper, default=None,
                   choices=list(PLATFORMS.keys()),
                   help="目标投放平台档位：A=微信/抖音轻量, B=Steam/App中重度, C=网页文字试水。"
                        "指定后自动套用该档位的深度/变量/密度/选项数上限（可被下方参数覆盖）")
    p.add_argument("--max-depth", type=int, default=None, help="允许的最大连续分叉深度（覆盖档位默认）")
    p.add_argument("--max-vars", type=int, default=None, help="允许的最大变量数（覆盖档位默认）")
    p.add_argument("--max-options", type=int, default=None, help="单节点最大选项数（覆盖档位默认）")
    p.add_argument("--scene-minutes", type=float, default=None, help="每个 Scene 平均分钟数（覆盖档位默认）")
    return p.parse_args()


def cfg(args):
    """合并档位预设与命令行显式参数，返回最终参数字典"""
    if args.platform:
        c = dict(PLATFORMS[args.platform])
        c["label"] = f"{c['label']}（--platform {args.platform}）"
    else:
        c = {"max_depth": 3, "max_vars": 15, "scene_minutes": 2.0,
             "density_lo": 4.0, "density_hi": 8.0, "max_options": 4,
             "label": "未指定平台（使用通用默认，等同于 B 档）"}
    if args.max_depth is not None:
        c["max_depth"] = args.max_depth
    if args.max_vars is not None:
        c["max_vars"] = args.max_vars
    if args.max_options is not None:
        c["max_options"] = args.max_options
    if args.scene_minutes is not None:
        c["scene_minutes"] = args.scene_minutes
    return c


def read_nodes(path):
    nodes = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            nid = (row.get("节点ID") or "").strip()
            if not nid:
                continue
            nodes[nid] = row
    return nodes


def collect_targets(row):
    """收集某节点所有跳转目标节点 ID"""
    targets = []
    for key in ("选项A目标", "选项B目标", "选项C目标", "选项A/操作", "选项B/操作", "选项C/操作"):
        v = (row.get(key) or "").strip()
        if v and v.startswith("["):
            m = re.match(r"\[([A-Za-z0-9_]+)\]", v)
            if m:
                targets.append(m.group(1))
    return targets


def collect_written_vars(row):
    """收集某节点写入的变量名"""
    vars_ = set()
    for key in ("写变量",):
        v = (row.get(key) or "").strip()
        if not v:
            continue
        parts = re.split(r"[;；,，\s]+", v)
        for part in parts:
            name = re.split(r"[=＝+\-]", part)[0].strip()
            if name:
                vars_.add(name)
    return vars_


def main():
    args = parse_args()
    c = cfg(args)
    nodes = read_nodes(args.csv)
    if not nodes:
        log("ERR", "未读到任何节点，请检查 CSV 表头是否正确（需含 '节点ID' 列）。")
        return 2

    log("INFO", f"当前参数档位：{c['label']}")
    log("INFO", f"上限设定：分叉深度≤{c['max_depth']} | 变量≤{c['max_vars']} "
                f"| 选项数≤{c['max_options']} | 密度 {c['density_lo']}–{c['density_hi']} 分钟/选择")

    errs = 0
    warns = 0

    # ---------- 校验 5：孤立节点 ----------
    all_ids = set(nodes.keys())
    for nid, row in nodes.items():
        for t in collect_targets(row):
            if t not in all_ids:
                log("ERR", f"节点 {nid} 跳转到不存在的目标节点 [{t}]（孤立/悬空跳转）。")
                errs += 1

    # ---------- 校验 6 / 新增：每个 Choice 的选项数合规（不得<2，不得超档位上限） ----------
    for nid, row in nodes.items():
        if (row.get("节点类型") or "").strip().startswith("Choice"):
            opts = [row.get(k) for k in ("选项A目标", "选项B目标", "选项C目标", "选项D目标")]
            valid = [o for o in opts if o and o.strip()]
            nvalid = len(valid)
            if nvalid < 2:
                log("ERR", f"选择节点 {nid} 有效选项不足 2 个（当前 {nvalid} 个），属于伪选择风险。")
                errs += 1
            elif nvalid > c["max_options"]:
                log("ERR", f"选择节点 {nid} 有 {nvalid} 个选项，超过平台档位 {c['label']} 的上限 "
                          f"{c['max_options']} 个。选项数是乘法因子，越档将直接导致拍摄量爆炸[citation:2][citation:8]。")
                errs += 1
            else:
                log("INFO", f"选择节点 {nid} 选项数 = {nvalid}（档位上限 {c['max_options']}）✓")

    # ---------- 校验 4：结局编号唯一性 ----------
    endings = defaultdict(list)
    for nid, row in nodes.items():
        if (row.get("节点类型") or "").strip().startswith("Ending"):
            desc = (row.get("内容/场景描述") or "").strip()
            endings[desc].append(nid)
    for desc, nids in endings.items():
        if len(nids) > 1:
            log("WARN", f"结局描述重复：{desc} 出现在节点 {nids}，建议用不同结局名区分。")
            warns += 1

    # ---------- 校验 1：分叉深度 ----------
    # 计算"从任一 Scene 出发、不经过 Merge，连续遇到 Choice 的最大数量"
    choice_of = {nid for nid, row in nodes.items()
                 if (row.get("节点类型") or "").strip().startswith("Choice")}
    merge_of = {nid for nid, row in nodes.items()
                if (row.get("节点类型") or "").strip().startswith("Merge")}

    def max_fork_depth(start):
        stack = [(start, 0)]
        best = 0
        while stack:
            cur, depth = stack.pop()
            if cur in merge_of:          # 遇到汇流，重置分叉计数
                depth = 0
            if cur in choice_of:
                depth += 1
            best = max(best, depth)
            for t in collect_targets(nodes.get(cur, {})):
                if t in nodes:
                    stack.append((t, depth))
        return best

    max_depth = 0
    for nid in nodes:
        d = max_fork_depth(nid)
        max_depth = max(max_depth, d)
    if max_depth > c["max_depth"]:
        log("ERR", f"最大连续分叉深度为 {max_depth}，超过平台档位上限 {c['max_depth']}。"
                  f"请增设汇流点（Merge）收束分支，避免体量爆炸[citation:2][citation:8]。")
        errs += 1
    else:
        log("INFO", f"最大连续分叉深度 = {max_depth}（档位上限 {c['max_depth']}）✓")

    # ---------- 校验 2：变量数量 ----------
    all_vars = set()
    for row in nodes.values():
        all_vars |= collect_written_vars(row)
    if len(all_vars) > c["max_vars"]:
        log("ERR", f"写变量共 {len(all_vars)} 个，超过平台档位上限 {c['max_vars']}。"
                  f"超过上限需专业工具（如 Articy:draft）管理，或精简变量[citation:8]。")
        errs += 1
    else:
        log("INFO", f"写变量共 {len(all_vars)} 个（档位上限 {c['max_vars']}）✓")

    # ---------- 校验 3：选择点密度（阈值按档位动态取值） ----------
    scene_count = sum(1 for row in nodes.values()
                      if (row.get("节点类型") or "").strip().startswith("Scene"))
    choice_count = len(choice_of)
    if scene_count > 0:
        total_min = scene_count * c["scene_minutes"]
        density = total_min / choice_count if choice_count > 0 else float("inf")
        lo, hi = c["density_lo"], c["density_hi"]
        if choice_count == 0:
            log("WARN", "未发现任何选择节点（Choice），本剧本等于线性剧本。")
            warns += 1
        elif density < lo:
            log("WARN", f"选择点密度约每 {density:.1f} 分钟一个（<{lo}），偏密，"
                        f"易致决策疲劳，A 档尤需警惕'选项过多导致拍摄量爆炸'[citation:8]。")
            warns += 1
        elif density > hi:
            log("WARN", f"选择点密度约每 {density:.1f} 分钟一个（>{hi}），偏疏，互动感缺失。")
            warns += 1
        else:
            log("INFO", f"选择点密度约每 {density:.1f} 分钟一个（档位区间 {lo}–{hi}）✓")
    else:
        log("WARN", "未发现任何剧情节点（Scene），无法估算密度。")
        warns += 1

    # ---------- 汇总 ----------
    print("\n" + "=" * 50)
    if errs:
        log("ERR", f"校验未通过：{errs} 个错误，{warns} 个警告。请先修复错误。")
        return 2
    elif warns:
        log("INFO", f"校验通过（含 {warns} 个提示/警告，可酌情优化）。")
        return 1
    else:
        log("INFO", "✅ 全部校验通过，结构健康。")
        return 0


if __name__ == "__main__":
    sys.exit(main())
