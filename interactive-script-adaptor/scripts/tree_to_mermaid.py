#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tree_to_mermaid.py —— 从节点明细表 CSV 自动生成 Mermaid 流程图

用法：
    python3 tree_to_mermaid.py /path/to/05_节点明细表.csv [-o output.md]

功能：
  - 解析 CSV 中的 节点ID / 节点类型 / 内容描述 / 选项目标 等字段
  - 自动生成 Mermaid flowchart，用形状区分 Scene/Choice/QTE/Merge/Ending
  - 用颜色区分 BE / NE / TE 三类结局
  - 输出可粘贴进 05_框架节点图.md 的 Mermaid 代码块

节点类型 → 形状映射（与 references/node-types.md 一致）：
  Scene   → 方框 [ ]
  Choice  → 菱形 { }
  QTE     → 双菱形 {{ }}
  Merge   → 圆角框 ( )
  Ending  → 圆形 (( ))，按 BE/NE/TE 着色
"""

import argparse
import csv
import json
import re
import sys

SHAPE_OPEN = {
    "Scene": "[",
    "Choice": "{",
    "QTE": "{{",
}
SHAPE_CLOSE = {
    "Scene": "]",
    "Choice": "}",
    "QTE": "}}",
}

# 结局类型 → (形状, 样式类)
ENDING_CLASS = {
    "BE": ("(({}))", "be"),
    "NE": ("(({}))", "ne"),
    "TE": ("(({}))", "te"),
}

MERGE_OPEN, MERGE_CLOSE = "(", ")"


def sanitize_label(text, maxlen=40):
    """转义 Mermaid 特殊字符并截断"""
    text = text.replace('"', "#quot;").replace("\n", "<br/>")
    if len(text) > maxlen:
        text = text[:maxlen] + "…"
    return text


def node_shape(nid, ntype, desc):
    if ntype.startswith("Ending"):
        _, cls = _ending_class(desc)
        return f"(({sanitize_label(desc or nid)}))", cls
    if ntype.startswith("Merge"):
        return f"{MERGE_OPEN}{sanitize_label(desc or nid)}{MERGE_CLOSE}", "merge"
    key = ntype.split("/")[0].strip()
    op = SHAPE_OPEN.get(key, "[")
    cl = SHAPE_CLOSE.get(key, "]")
    return f"{op}{sanitize_label(desc or nid)}{cl}", _type_class(key)


def _ending_class(desc):
    up = (desc or "").upper()
    if "BE" in up or "坏结局" in up or "死亡" in up:
        return ENDING_CLASS["BE"]
    if "TE" in up or "真结局" in up or "真相" in up:
        return ENDING_CLASS["TE"]
    return ENDING_CLASS["NE"]


def _type_class(ntype):
    return {
        "Scene": "scene", "Choice": "choice", "QTE": "qte",
        "Merge": "merge",
    }.get(ntype, "scene")


def collect_links(row):
    """返回 [(选项文案, 目标节点ID)]"""
    links = []
    for i, label_col in enumerate(("选项A/操作", "选项B/操作", "选项C/操作"), 1):
        label = (row.get(label_col) or "").strip()
        target_col = ("选项A目标", "选项B目标", "选项C目标")[i - 1]
        target = (row.get(target_col) or "").strip()
        if target:
            # 提取 [节点ID]
            m = re.match(r"\[([A-Za-z0-9_]+)\]", target)
            if m:
                text = label if label else target
                links.append((sanitize_label(text, 24), m.group(1)))
    return links


def main():
    ap = argparse.ArgumentParser(description="从节点明细表 CSV 生成 Mermaid 流程图，或 --html 生成可视化 HTML 节点图")
    ap.add_argument("csv", help="节点明细表 CSV 路径")
    ap.add_argument("-o", "--output", help="输出文件路径（Markdown 或 HTML，视模式而定）")
    ap.add_argument("--html", action="store_true",
                    help="【Q3-B】不输出 Mermaid，改为生成可视化交互 HTML 节点图"
                         "（单文件、无外部依赖）。输出路径由 -o 指定，默认 05_框架节点图.html")
    ap.add_argument("--title", default="互动影游框架节点图", help="HTML 模式下的页面标题")
    args = ap.parse_args()

    # ---- Q3-B：HTML 可视化模式 ----
    if args.html:
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "tree_to_html", __file__.replace("tree_to_mermaid.py", "tree_to_html.py"))
        _mod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_mod)
        nodes = _mod.read_nodes(args.csv)
        if not nodes:
            print("❌ 未读到节点，请检查 CSV 表头（需含 '节点ID' 列）。", file=sys.stderr)
            sys.exit(2)
        graph = _mod.build_graph(nodes)
        from html import escape as _hesc
        html_str = _mod.HTML_TEMPLATE.replace("__TITLE__", _hesc(args.title, quote=True)) \
                                    .replace("__GRAPH_JSON__", json.dumps(graph, ensure_ascii=False))
        out = args.output or "05_框架节点图.html"
        with open(out, "w", encoding="utf-8") as f:
            f.write(html_str)
        print(f"✅ [Q3-B] 已生成可视化节点图：{out}")
        print(f"   节点数 = {len(graph['nodes'])}，连线数 = {len(graph['links'])}")
        print(f"   双击即可在浏览器打开，无需联网、无外部依赖。")
        return

    nodes = {}
    order = []
    with open(args.csv, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            nid = (row.get("节点ID") or "").strip()
            if nid and nid not in nodes:
                nodes[nid] = row
                order.append(nid)

    lines = []
    lines.append("```mermaid")
    lines.append("flowchart TD")
    # 样式定义
    lines.append("    classDef scene fill:#e1f5fe,stroke:#0288d1")
    lines.append("    classDef choice fill:#fff9c4,stroke:#fbc02d")
    lines.append("    classDef qte fill:#ffe0b2,stroke:#f57c00")
    lines.append("    classDef merge fill:#e8f5e9,stroke:#388e3c")
    lines.append("    classDef be fill:#ffcdd2,stroke:#d32f2f")
    lines.append("    classDef ne fill:#d7ccc8,stroke:#5d4037")
    lines.append("    classDef te fill:#f8bbd0,stroke:#c2185b")

    # 节点声明
    cls_map = {}
    for nid in order:
        row = nodes[nid]
        ntype = (row.get("节点类型") or "Scene").strip()
        desc = row.get("内容/场景描述") or nid
        shape, cls = node_shape(nid, ntype, desc)
        lines.append(f"    {nid}{shape}")
        cls_map[nid] = cls

    # 连线
    for nid in order:
        row = nodes[nid]
        for label, target in collect_links(row):
            lines.append(f"    {nid} -->|{label}| {target}")

    # 应用样式
    for nid, cls in cls_map.items():
        if cls:
            lines.append(f"    class {nid} {cls};")

    lines.append("```")

    out = "\n".join(lines)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(out + "\n")
        print(f"已写入 {args.output}")
    else:
        print(out)

    return 0


if __name__ == "__main__":
    sys.exit(main())
