#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文字游戏模拟试玩证据自检（仅 Python 3 标准库）。

用法：
  python3 scripts/verify_evidence.py qa/sim-evidence.json --root <项目根>

只核对证据格式与结论是否自洽：
  - 必填字段、枚举、分数范围
  - 轨迹文件/契约文件是否真的存在
  - 覆盖见证是否指向真实存在的已通关 run，结局 id 是否对得上
  - findings 引用的 runId 是否存在
  - P0 / 核心检查 FAIL / NOT_RUN 与顶层 status 是否矛盾
  - S3 静态审查是否冒充满跑 PASS
不判断游戏好不好玩，也不判断证据内容是否真实（那要人看轨迹）。
"""

import argparse
import json
import os
import re
import sys

CHECK_KEYS = ["launch", "render", "input", "coreLoop", "outcome", "restart"]
CHECK_VALUES = {"PASS", "FAIL", "NOT_RUN"}
STATUS_VALUES = {"PASS", "CONCERNS", "FAIL"}
SEVERITIES = {"P0", "P1", "P2", "P3"}
CATEGORIES = {"runtime", "flow", "branch", "state", "save", "consistency", "ux", "text", "balance", "docs"}
SOURCES = {"runtime", "static", "inferred"}
TEST_MODES = {"full", "quick", "simulation", "branch", "regression"}
LAYERS = {"S1", "S2", "S3"}
RUN_STATUS = {"ended", "deadEnd", "stuck", "loop", "error"}
RUBRIC_GROUPS = {
    "onboarding": "flow", "goalFeedback": "flow", "pacing": "flow",
    "difficultyFairness": "flow", "replayability": "flow",
    "choiceMeaning": "branch", "agency": "branch", "branchStructure": "branch",
    "endingSatisfaction": "branch", "stateConsequence": "branch",
    "premiseHook": "narrative", "plotConflict": "narrative", "characters": "narrative",
    "consistency": "narrative", "proseQuality": "narrative",
    "continueWillingness": "overall",
}
FINDING_ID_RE = re.compile(r"^F-\d+$")


class Checker:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.errors = []
        self.warnings = []
        self.passed = []

    def err(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)

    def ok(self, msg):
        self.passed.append(msg)

    def require(self, cond, msg):
        if not cond:
            self.err(msg)
        return cond

    def nonempty_str(self, v):
        return isinstance(v, str) and v.strip() != ""

    def rel_exists(self, p):
        if not isinstance(p, str) or not p.strip():
            return False
        full = p if os.path.isabs(p) else os.path.join(self.root, p)
        return os.path.exists(full)

    def is_int(self, v):
        return isinstance(v, int) and not isinstance(v, bool)


def validate_coverage(chk, name, cov, runs_by_id, witness_ok):
    """cov: {target, reached, items:[{id,name?,reached,witnessRunId?}], note?}"""
    if not isinstance(cov, dict):
        chk.err(f"coverage.{name} 应为对象")
        return
    target = cov.get("target")
    reached = cov.get("reached")
    items = cov.get("items")
    if not chk.is_int(target) or target < 0:
        chk.err(f"coverage.{name}.target 应为 >=0 的整数")
        target = None
    if not chk.is_int(reached) or reached < 0:
        chk.err(f"coverage.{name}.reached 应为 >=0 的整数")
        reached = None
    if not isinstance(items, list):
        chk.err(f"coverage.{name}.items 应为数组")
        items = []
    if target is not None and reached is not None and reached > target:
        chk.err(f"coverage.{name}.reached({reached}) 大于 target({target})")
    if target == 0:
        if not chk.nonempty_str(cov.get("note", "")):
            chk.err(f"coverage.{name} 的 target=0 时必须在 note 说明口径（未统计/无法枚举）")
        if len(items) > 0:
            chk.err(f"coverage.{name}.target=0（不统计）时 items 应为空；要列目标就给出真实 target")

    ids = set()
    reached_count = 0
    for i, item in enumerate(items):
        where = f"coverage.{name}.items[{i}]"
        if not isinstance(item, dict):
            chk.err(f"{where} 应为对象")
            continue
        iid = item.get("id")
        if not chk.nonempty_str(iid):
            chk.err(f"{where}.id 不能为空")
            continue
        if iid in ids:
            chk.err(f"coverage.{name} 重复 id：{iid}")
        ids.add(iid)
        if not isinstance(item.get("reached"), bool):
            chk.err(f"{where}.reached 应为 true/false")
            continue
        if item["reached"]:
            reached_count += 1
            wid = item.get("witnessRunId")
            if not chk.nonempty_str(wid):
                chk.err(f"{where}({iid}) reached=true 但没有 witnessRunId")
            elif wid not in runs_by_id:
                chk.err(f"{where}({iid}) 的 witnessRunId={wid} 不在 runs[] 中（证据 run 必须列进 runs）")
            else:
                r = runs_by_id[wid]
                if not witness_ok(r):
                    chk.err(f"{where}({iid}) 的见证 run {wid} 不是一条已通关的 run")
                if name == "endings":
                    outcome = (r.get("terminal") or {}).get("outcome")
                    if outcome != iid:
                        chk.err(
                            f"coverage.endings[{iid}] 的见证 run {wid} terminal.outcome={outcome!r}，与结局 id 不一致"
                        )
        else:
            if item.get("witnessRunId"):
                chk.err(f"{where}({iid}) reached=false 却带了 witnessRunId")
    if reached is not None and reached != reached_count:
        chk.err(f"coverage.{name}.reached={reached}，但 items 里 reached=true 的个数是 {reached_count}")
    if target is not None and target > 0 and len(items) != target:
        chk.err(f"coverage.{name}.target={target}，但 items 列了 {len(items)} 个（应枚举全部目标，或 target 记 0 并说明）")


def validate(data, root):
    chk = Checker(root)
    if not isinstance(data, dict):
        chk.err("顶层应为 JSON 对象")
        return chk

    # ---- 顶层 ----
    chk.require(data.get("schemaVersion") == 1, "schemaVersion 必须为 1")
    game = data.get("game")
    if not isinstance(game, dict):
        chk.err("缺少 game 对象")
        game = {}
    for k in ("name", "entry", "versionHash"):
        chk.require(chk.nonempty_str(game.get(k)), f"game.{k} 不能为空")
    test_mode = data.get("testMode")
    chk.require(test_mode in TEST_MODES, f"testMode 必须是 {sorted(TEST_MODES)} 之一")
    layer = data.get("layer")
    chk.require(layer in LAYERS, f"layer 必须是 {sorted(LAYERS)} 之一")
    chk.require(chk.nonempty_str(data.get("generatedAt")), "generatedAt 不能为空")
    contract = data.get("contractPath")
    if chk.require(chk.nonempty_str(contract), "contractPath 不能为空"):
        if not chk.rel_exists(contract):
            chk.err(f"contractPath 不存在：{contract}（相对 --root={chk.root}）")
        else:
            chk.ok(f"契约文件存在：{contract}")

    # ---- runs ----
    runs = data.get("runs")
    runs_by_id = {}
    if not isinstance(runs, list):
        chk.err("runs 应为数组")
        runs = []
    for i, r in enumerate(runs):
        where = f"runs[{i}]"
        if not isinstance(r, dict):
            chk.err(f"{where} 应为对象")
            continue
        rid = r.get("runId")
        if not chk.nonempty_str(rid):
            chk.err(f"{where}.runId 不能为空")
            continue
        if rid in runs_by_id:
            chk.err(f"runs 中 runId 重复：{rid}")
            continue
        runs_by_id[rid] = r
        chk.require(chk.nonempty_str(r.get("profile")), f"{where}({rid}) 缺 profile")
        chk.require(
            chk.is_int(r.get("seed")) or chk.nonempty_str(r.get("seed")),
            f"{where}({rid}).seed 应为整数或非空字符串",
        )
        chk.require(r.get("layer") in LAYERS, f"{where}({rid}).layer 必须是 S1/S2/S3")
        tp = r.get("tracePath")
        if chk.require(chk.nonempty_str(tp), f"{where}({rid}) 缺 tracePath（证据 run 必须有轨迹文件）"):
            if not chk.rel_exists(tp):
                chk.err(f"{where}({rid}) 的 tracePath 不存在：{tp}")
        term = r.get("terminal")
        if not isinstance(term, dict):
            chk.err(f"{where}({rid}) 缺 terminal 对象")
        else:
            chk.require(isinstance(term.get("ended"), bool), f"{where}({rid}).terminal.ended 应为 bool")
            chk.require(chk.is_int(term.get("steps")) and term.get("steps", -1) >= 0, f"{where}({rid}).terminal.steps 应为 >=0 整数")
            if term.get("outcome") is not None:
                chk.require(chk.nonempty_str(term.get("outcome")), f"{where}({rid}).terminal.outcome 应为非空字符串或 null")
            if "status" in term:
                chk.require(term.get("status") in RUN_STATUS, f"{where}({rid}).terminal.status 非法：{term.get('status')!r}")
        if "errors" in r:
            chk.require(chk.is_int(r.get("errors")) and r.get("errors", -1) >= 0, f"{where}({rid}).errors 应为 >=0 整数")

    def witness_ok(r):
        t = r.get("terminal") or {}
        return t.get("ended") is True

    # ---- summary ----
    summary = data.get("summary")
    checks = {}
    if not isinstance(summary, dict):
        chk.err("缺少 summary 对象")
        summary = {}
    status = summary.get("status")
    if status not in STATUS_VALUES:
        chk.err(f"summary.status 必须是 {sorted(STATUS_VALUES)} 之一")
        status = None
    chk.require(chk.nonempty_str(summary.get("oneLine")), "summary.oneLine 不能为空（写一句理由）")
    checks_raw = summary.get("checks")
    if not isinstance(checks_raw, dict):
        chk.err("summary.checks 缺失")
        checks_raw = {}
    for k in CHECK_KEYS:
        v = checks_raw.get(k)
        if v not in CHECK_VALUES:
            chk.err(f"summary.checks.{k} 必须是 PASS/FAIL/NOT_RUN，实际 {v!r}")
        else:
            checks[k] = v
    extra = set(checks_raw.keys()) - set(CHECK_KEYS)
    if extra:
        chk.err(f"summary.checks 含多余键：{sorted(extra)}（只允许六项）")
    runs_total = summary.get("runsTotal")
    if not chk.is_int(runs_total) or runs_total < 0:
        chk.err("summary.runsTotal 应为 >=0 整数")
        runs_total = None
    lims = summary.get("limitations")
    if not isinstance(lims, list) or not all(isinstance(x, str) for x in lims):
        chk.err("summary.limitations 应为字符串数组")
        lims = []

    # ---- profiles ----
    profiles = data.get("profiles")
    profile_sum = 0
    if not isinstance(profiles, list) or len(profiles) == 0:
        if runs_total not in (0, None):
            chk.err("runsTotal>0 时 profiles 不能为空")
        profiles = []
    seen_pid = set()
    for i, p in enumerate(profiles):
        where = f"profiles[{i}]"
        if not isinstance(p, dict):
            chk.err(f"{where} 应为对象")
            continue
        pid = p.get("id")
        if not chk.nonempty_str(pid):
            chk.err(f"{where}.id 不能为空")
        elif pid in seen_pid:
            chk.err(f"profiles 重复 id：{pid}")
        seen_pid.add(pid)
        chk.require(chk.nonempty_str(p.get("description")), f"{where}({pid}) 缺 description")
        for k in ("seeds", "ended", "deadEnds", "errors", "stuck"):
            if not chk.is_int(p.get(k)) or p.get(k, -1) < 0:
                chk.err(f"{where}({pid}).{k} 应为 >=0 整数")
        if chk.is_int(p.get("seeds")):
            profile_sum += p["seeds"]
        ec = p.get("endingCounts")
        if not isinstance(ec, dict) or not all(
            isinstance(k, str) and chk.is_int(v) and v >= 0 for k, v in ec.items()
        ):
            chk.err(f"{where}({pid}).endingCounts 应为 {结局id: 次数} 对象")
        else:
            if chk.is_int(p.get("ended")) and sum(ec.values()) != p["ended"]:
                chk.err(
                    f"{where}({pid}) endingCounts 之和({sum(ec.values())}) 不等于 ended({p['ended']})"
                )
        sri = p.get("sampleRunIds", [])
        if sri and (not isinstance(sri, list) or not all(isinstance(x, str) for x in sri)):
            chk.err(f"{where}({pid}).sampleRunIds 应为字符串数组")
    if runs_total is not None and runs_total != profile_sum:
        chk.err(f"summary.runsTotal={runs_total} 不等于各 profiles.seeds 之和({profile_sum})")

    # ---- coverage ----
    cov = data.get("coverage")
    if not isinstance(cov, dict):
        chk.err("缺少 coverage 对象")
        cov = {}
    if "endings" not in cov:
        chk.err("coverage 缺 endings（至少要有结局覆盖）")
    else:
        validate_coverage(chk, "endings", cov.get("endings"), runs_by_id, witness_ok)
    for name in ("events", "scenes", "keyChoices"):
        if name in cov:
            validate_coverage(chk, name, cov.get(name), runs_by_id, witness_ok)

    # ---- rubric ----
    rubric = data.get("rubric")
    if not isinstance(rubric, list):
        chk.err("rubric 应为数组")
        rubric = []
    if len(rubric) == 0 and test_mode != "regression":
        chk.err("非 regression 模式的 rubric 不能为空（没有证据可评也要列出维度并标 null）")
    seen_dims = set()
    for i, item in enumerate(rubric):
        where = f"rubric[{i}]"
        if not isinstance(item, dict):
            chk.err(f"{where} 应为对象")
            continue
        did = item.get("id")
        if did not in RUBRIC_GROUPS:
            chk.err(f"{where}.id 非法：{did!r}")
        else:
            if did in seen_dims:
                chk.err(f"rubric 重复维度：{did}")
            seen_dims.add(did)
            if item.get("group") != RUBRIC_GROUPS[did]:
                chk.err(f"{where}({did}).group 应为 {RUBRIC_GROUPS[did]!r}，实际 {item.get('group')!r}")
        chk.require(chk.nonempty_str(item.get("dimension")), f"{where}({did}) 缺 dimension")
        score = item.get("score")
        if score is not None:
            if not (isinstance(score, (int, float)) and not isinstance(score, bool) and 0 <= score <= 10):
                chk.err(f"{where}({did}).score 应在 0–10 或为 null，实际 {score!r}")
        if not chk.nonempty_str(item.get("evidence")):
            chk.err(f"{where}({did}).evidence 不能为空（证据不足也要写缺什么证据）")

    # ---- findings ----
    findings = data.get("findings")
    if not isinstance(findings, list):
        chk.err("findings 应为数组")
        findings = []
    seen_fid = set()
    sev_counts = {"P0": 0, "P1": 0, "P2": 0, "P3": 0}
    for i, f in enumerate(findings):
        where = f"findings[{i}]"
        if not isinstance(f, dict):
            chk.err(f"{where} 应为对象")
            continue
        fid = f.get("id")
        if not chk.nonempty_str(fid) or not FINDING_ID_RE.match(fid):
            chk.err(f"{where}.id 必须形如 F-01，实际 {fid!r}")
        elif fid in seen_fid:
            chk.err(f"findings 重复 id：{fid}")
        else:
            seen_fid.add(fid)
        sev = f.get("severity")
        if sev not in SEVERITIES:
            chk.err(f"{where}({fid}).severity 必须是 P0–P3")
        else:
            sev_counts[sev] += 1
        chk.require(f.get("category") in CATEGORIES, f"{where}({fid}).category 非法：{f.get('category')!r}")
        chk.require(f.get("source") in SOURCES, f"{where}({fid}).source 非法：{f.get('source')!r}")
        for k in ("title", "location", "expected", "actual", "playerImpact", "repro", "fix"):
            if not chk.nonempty_str(f.get(k)):
                chk.err(f"{where}({fid}).{k} 不能为空")
        ev = f.get("evidence")
        if not isinstance(ev, list) or len(ev) == 0:
            chk.err(f"{where}({fid}).evidence 至少要有一项（runId / 原文引用 / 文件）")
            ev = []
        for j, e in enumerate(ev):
            ew = f"{where}({fid}).evidence[{j}]"
            if not isinstance(e, dict):
                chk.err(f"{ew} 应为对象")
                continue
            if not any(k in e for k in ("runId", "quote", "file")):
                chk.err(f"{ew} 至少要含 runId / quote / file 之一")
            if "runId" in e:
                if e["runId"] not in runs_by_id:
                    chk.err(f"{ew}.runId={e['runId']!r} 不在 runs[] 中（证据 run 必须列出）")
            if "step" in e:
                if not chk.is_int(e["step"]) or e["step"] < 0:
                    chk.err(f"{ew}.step 应为 >=0 整数")
            if "file" in e:
                if not chk.rel_exists(e["file"]):
                    chk.err(f"{ew}.file 不存在：{e['file']!r}")
            if "quote" in e and not chk.nonempty_str(e["quote"]):
                chk.err(f"{ew}.quote 不能为空字符串")

    # ---- 状态自洽 ----
    check_vals = list(checks.values())
    any_fail = "FAIL" in check_vals
    any_notrun = "NOT_RUN" in check_vals
    p0, p1, p2 = sev_counts["P0"], sev_counts["P1"], sev_counts["P2"]

    if status == "FAIL":
        if not (p0 or any_fail or (runs_total == 0)):
            chk.warn("status=FAIL 但既没有 P0、也没有 FAIL 的核心检查或 runsTotal=0（理由请写在 oneLine）")
    else:
        if p0:
            chk.err(f"存在 {p0} 条 P0，但 summary.status={status}（应为 FAIL）")
        if any_fail:
            bad = [k for k, v in checks.items() if v == "FAIL"]
            chk.err(f"核心检查 {bad} 为 FAIL，但 summary.status={status}（应为 FAIL）")
    if status == "PASS":
        if any_notrun:
            chk.err("有核心检查为 NOT_RUN，status 不能为 PASS")
        if p1 or p2:
            chk.err(f"存在 P1×{p1} / P2×{p2}，status 不能为 PASS（应为 CONCERNS）")
        if p0 or any_fail:
            chk.err("存在 P0 或 FAIL 检查，status 不能为 PASS")
        if runs_total == 0:
            chk.err("runsTotal=0，没有实跑记录，status 不能为 PASS")
        ended_runs = [r for r in runs_by_id.values() if (r.get("terminal") or {}).get("ended") is True]
        if not ended_runs:
            chk.err("runs[] 里没有任何一条 terminal.ended=true 的通关轨迹，status 不能为 PASS")
        endings = cov.get("endings") if isinstance(cov, dict) else None
        if isinstance(endings, dict):
            t = endings.get("target")
            rch = endings.get("reached")
            if chk.is_int(t) and t > 0 and rch != t:
                chk.err(f"结局覆盖未达标（reached={rch} / target={t}），status 不能为 PASS")
            if t == 0:
                chk.err("coverage.endings.target=0（未统计），status 不能为 PASS")
        if layer == "S3":
            chk.err("layer=S3 静态审查不能给出 PASS（未实跑只能 CONCERNS/FAIL）")
        if test_mode != "regression" and len(rubric) == 0:
            chk.err("status=PASS 但 rubric 为空")
    if layer == "S3":
        for k, v in checks.items():
            if v == "PASS":
                chk.err(f"layer=S3（静态审查）不能把检查 {k} 记为 PASS（未实跑应为 NOT_RUN/FAIL）")
    chk.ok(
        f"汇总：status={status}，runsTotal={runs_total}，P0×{p0}/P1×{p1}/P2×{p2}/P3×{sev_counts['P3']}，"
        f"checks=" + ",".join(f"{k}:{checks.get(k, '?')}" for k in CHECK_KEYS)
    )
    return chk


def main(argv=None):
    ap = argparse.ArgumentParser(description="文字游戏模拟试玩证据自检")
    ap.add_argument("evidence", nargs="?", default="qa/sim-evidence.json", help="证据 JSON 路径")
    ap.add_argument("--root", default=".", help="项目根目录（用于解析相对路径）")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    args = ap.parse_args(argv)

    if not os.path.exists(args.evidence):
        print(f"[ERROR] 证据文件不存在：{args.evidence}")
        return 1
    try:
        with open(args.evidence, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as exc:  # noqa: BLE001
        print(f"[ERROR] 证据文件不是合法 JSON：{exc}")
        return 1

    chk = validate(data, args.root)
    result = {
        "passed": chk.errors == [],
        "errors": chk.errors,
        "warnings": chk.warnings,
        "ok": chk.passed,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for m in chk.passed:
            print(f"[OK] {m}")
        for m in chk.warnings:
            print(f"[WARN] {m}")
        for m in chk.errors:
            print(f"[ERROR] {m}")
        if chk.errors:
            print(f"\nRESULT: FAIL（{len(chk.errors)} 个错误，{len(chk.warnings)} 个警告）")
        else:
            print(f"\nRESULT: PASS（证据自检通过；只证明证据齐全自洽，不证明游戏质量）")
    return 0 if not chk.errors else 1


if __name__ == "__main__":
    sys.exit(main())
