#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tree_to_html.py —— 互动影游框架节点图 · 可视化 HTML 生成器

功能：读取 05_节点明细表.csv，生成一个【单文件、零外部依赖】的 HTML 交互式节点图。
      这是 SKILL Q3-B 的交付物，供创作者沟通、内部评审、向导演/投资人演示。

特性：
  - 纯 SVG + 内联 CSS/JS，不依赖任何 CDN、不联网即可打开。
  - 节点按类型着色（Scene 蓝 / Choice 橙 / QTE 红 / Merge 紫 / Ending 绿）。
  - 可缩放、拖拽平移（鼠标滚轮 + 拖拽）。
  - 点击节点弹出详情卡：节点ID、类型、内容描述、选项文案、变量读写、即时反馈、跳转目标。
  - 顶部可按节点类型筛选（隐藏/显示某一类节点）。
  - 力导向布局（spring layout）自动排布，避免重叠。

用法：
    python3 tree_to_html.py 05_节点明细表.csv -o 05_框架节点图.html
    python3 tree_to_html.py 05_节点明细表.csv -o out.html --title "我的互动影游节点图"

依赖：仅标准库（csv / json / html / argparse）。
"""

import argparse
import csv
import json
import html as ihtml
import re
import sys


def read_nodes(path):
    nodes = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            nid = (row.get("节点ID") or "").strip()
            if not nid:
                continue
            nodes[nid] = row
    return nodes


def collect_targets(row):
    targets = []
    for key in ("选项A目标", "选项B目标", "选项C目标", "选项D目标",
                "选项A/操作", "选项B/操作", "选项C/操作"):
        v = (row.get(key) or "").strip()
        if v and v.startswith("["):
            m = re.match(r"\[([A-Za-z0-9_]+)\]", v)
            if m:
                targets.append(m.group(1))
    # 通用：若目标直接写节点ID（无括号）
    for key in ("跳转目标", "目标节点", "汇流目标"):
        v = (row.get(key) or "").strip()
        if v and re.fullmatch(r"[A-Za-z0-9_]+", v):
            targets.append(v)
    return targets


TYPE_COLOR = {
    "Scene":   ("#4C8BF5", "#EAF1FE"),   # 蓝
    "Choice":  ("#F5A623", "#FEF5E7"),   # 橙
    "QTE":     ("#E24A4A", "#FDECEC"),   # 红
    "Merge":   ("#9B59B6", "#F3ECF9"),   # 紫
    "Ending":  ("#27AE60", "#E9F7EF"),   # 绿
}
DEFAULT_COLOR = ("#95A5A6", "#F2F3F4")


def type_of(row):
    t = (row.get("节点类型") or "").strip()
    for key in TYPE_COLOR:
        if t.startswith(key):
            return key
    return "Scene"


def option_texts(row):
    """提取选项文案列表"""
    out = []
    for i, key in enumerate(("选项A", "选项B", "选项C", "选项D"), start=1):
        v = (row.get(key) or "").strip()
        if v:
            out.append(f"{key[-1]}. {v}")
    # 若只有目标无文案，补一行
    if not out:
        for key in ("选项A目标", "选项B目标", "选项C目标"):
            v = (row.get(key) or "").strip()
            if v:
                out.append(f"→ {v}")
    return out


def build_graph(nodes):
    """返回 {nodes: [...], links: [...]}，含力导向坐标"""
    nlist = []
    for nid, row in nodes.items():
        ntype = type_of(row)
        fg, bg = TYPE_COLOR.get(ntype, DEFAULT_COLOR)
        label = (row.get("内容/场景描述") or row.get("场景描述") or nid)[:28]
        nlist.append({
            "id": nid, "type": ntype, "fg": fg, "bg": bg,
            "label": label,
            "desc": ihtml.escape(row.get("内容/场景描述") or row.get("场景描述") or ""),
            "options": [ihtml.escape(x) for x in option_texts(row)],
            "targets": collect_targets(row),
            "read_var": ihtml.escape(row.get("读变量") or ""),
            "write_var": ihtml.escape(row.get("写变量") or ""),
            "feedback": ihtml.escape(row.get("即时反馈") or row.get("即时反馈描述") or ""),
            "shoot": ihtml.escape(row.get("拍摄素材提示") or ""),
        })

    # 建索引
    by_id = {n["id"]: n for n in nlist}
    links = []
    for n in nlist:
        for t in n["targets"]:
            if t in by_id:
                links.append({"source": n["id"], "target": t})

    # 简单力导向布局
    N = len(nlist)
    cols = int(N ** 0.5) + 1
    for i, n in enumerate(nlist):
        n.setdefault("x", (i % cols) * 180 + 90)
        n.setdefault("y", (i // cols) * 130 + 70)
        n["vx"] = 0.0
        n["vy"] = 0.0

    def dist(a, b):
        return ((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2) ** 0.5

    for _ in range(300):
        # 排斥
        for i in range(N):
            for j in range(i + 1, N):
                a, b = nlist[i], nlist[j]
                d = dist(a, b) or 1
                if d < 160:
                    f = (160 - d) / d * 0.05
                    dx, dy = a["x"] - b["x"], a["y"] - b["y"]
                    a["vx"] += dx * f
                    a["vy"] += dy * f
                    b["vx"] -= dx * f
                    b["vy"] -= dy * f
        # 吸引（连线）
        for lnk in links:
            a = by_id[lnk["source"]]
            b = by_id[lnk["target"]]
            d = dist(a, b) or 1
            target_d = 200
            f = (d - target_d) / d * 0.02
            dx, dy = b["x"] - a["x"], b["y"] - a["y"]
            a["vx"] += dx * f
            a["vy"] += dy * f
            b["vx"] -= dx * f
            b["vy"] -= dy * f
        # 层级化：让连线大致向下（y 方向轻微拉开）
        for lnk in links:
            a = by_id[lnk["source"]]
            b = by_id[lnk["target"]]
            if b["y"] < a["y"]:
                a["vy"] += 0.3
                b["vy"] -= 0.3
        # 阻尼 + 应用速度
        for n in nlist:
            n["vx"] *= 0.85
            n["vy"] *= 0.85
            n["x"] += n["vx"]
            n["y"] += n["vy"]
            n["x"] = max(60, min(4000, n["x"]))
            n["y"] = max(50, min(3000, n["y"]))

    return {"nodes": nlist, "links": links}


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>__TITLE__</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, "PingFang SC", "Microsoft YaHei", "WenQuanYi Micro Hei", sans-serif;
         background: #f5f6f8; color: #2c3e50; height: 100vh; display: flex; flex-direction: column; }
  header { background: #1f2d3d; color: #fff; padding: 12px 20px; display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
  header h1 { font-size: 17px; font-weight: 600; }
  .toolbar { display: flex; align-items: center; gap: 8px; margin-left: auto; flex-wrap: wrap; }
  .toolbar label { font-size: 12px; cursor: pointer; user-select: none;
                   background: rgba(255,255,255,.1); padding: 4px 10px; border-radius: 12px; display: inline-flex; align-items: center; gap: 5px;}
  .toolbar label input { cursor: pointer; }
  .toolbar button { background: #4C8BF5; color: #fff; border: none; padding: 5px 12px; border-radius: 6px; cursor: pointer; font-size: 12px; }
  .toolbar button:hover { background: #3a7bd5; }
  #canvas { flex: 1; overflow: hidden; position: relative; cursor: grab; }
  #canvas.dragging { cursor: grabbing; }
  svg { position: absolute; top: 0; left: 0; }
  .node rect { stroke-width: 2; cursor: pointer; transition: stroke-width .1s; }
  .node rect:hover { stroke-width: 4; }
  .node text { font-size: 12px; pointer-events: none; }
  .link { fill: none; stroke: #b0b8c1; stroke-width: 1.6; }
  .link-label { font-size: 10px; fill: #7f8c8d; pointer-events: none; }
  /* 详情弹窗 */
  #detail { position: fixed; right: -420px; top: 0; width: 400px; height: 100%;
            background: #fff; box-shadow: -4px 0 20px rgba(0,0,0,.15); transition: right .25s ease;
            padding: 22px; overflow-y: auto; z-index: 100; }
  #detail.open { right: 0; }
  #detail h2 { font-size: 15px; margin-bottom: 4px; }
  #detail .badge { display: inline-block; font-size: 11px; padding: 2px 9px; border-radius: 10px; color: #fff; margin-bottom: 14px; }
  #detail .field { margin-bottom: 12px; }
  #detail .field .k { font-size: 11px; color: #95a5a6; text-transform: uppercase; letter-spacing: .5px; margin-bottom: 3px; }
  #detail .field .v { font-size: 13px; line-height: 1.6; white-space: pre-wrap; word-break: break-word; }
  #detail .field .v.opt { color: #e67e22; font-weight: 500; }
  #detail .close { position: absolute; top: 12px; right: 14px; cursor: pointer; font-size: 20px; color: #aaa; }
  #detail .close:hover { color: #333; }
  .legend { display: flex; gap: 10px; font-size: 11px; align-items: center; }
  .legend span { display: inline-flex; align-items: center; gap: 4px; }
  .legend i { width: 11px; height: 11px; border-radius: 3px; display: inline-block; }
</style>
</head>
<body>
<header>
  <h1>__TITLE__</h1>
  <div class="legend" id="legend"></div>
  <div class="toolbar">
    <span style="font-size:12px;opacity:.8">筛选节点类型：</span>
    <span id="filters"></span>
    <button onclick="resetView()">重置视图</button>
    <button onclick="document.getElementById('detail').classList.remove('open')">关闭面板</button>
  </div>
</header>
<div id="canvas">
  <svg id="svg" xmlns="http://www.w3.org/2000/svg"></svg>
</div>
<div id="detail"><span class="close" onclick="closeDetail()">×</span><div id="detail-body"></div></div>

<script>
const GRAPH = __GRAPH_JSON__;
const TYPE_NAME = {Scene:"剧情场景", Choice:"选择节点", QTE:"即时操作", Merge:"汇流点", Ending:"结局"};
const svg = document.getElementById('svg');
const canvas = document.getElementById('canvas');
let scale = 1, transX = 0, transY = 0, activeTypes = new Set(Object.keys(TYPE_NAME));

// 构建图元
const nodeMap = {};
GRAPH.nodes.forEach(n => nodeMap[n.id] = n);
const visibleNodes = () => GRAPH.nodes.filter(n => activeTypes.has(n.type));

function render() {
  svg.innerHTML = '';
  const defs = document.createElementNS('http://www.w3.org/2000/svg','defs');
  svg.appendChild(defs);
  const linksG = document.createElementNS('http://www.w3.org/2000/svg','g');
  const nodesG = document.createElementNS('http://www.w3.org/2000/svg','g');
  svg.appendChild(linksG); svg.appendChild(nodesG);

  const vis = new Set(visibleNodes().map(n=>n.id));
  GRAPH.links.forEach(lk => {
    if(!vis.has(lk.source)||!vis.has(lk.target)) return;
    const a=nodeMap[lk.source], b=nodeMap[lk.target];
    const path=document.createElementNS('http://www.w3.org/2000/svg','path');
    const mx=(a.x+b.x)/2, my=(a.y+b.y)/2-30;
    path.setAttribute('d',`M${a.x},${a.y} Q${mx},${my} ${b.x},${b.y}`);
    path.setAttribute('class','link');
    linksG.appendChild(path);
  });

  visibleNodes().forEach(n => {
    const g=document.createElementNS('http://www.w3.org/2000/svg','g');
    g.setAttribute('class','node');
    g.setAttribute('transform',`translate(${n.x},${n.y})`);
    const rect=document.createElementNS('http://www.w3.org/2000/svg','rect');
    rect.setAttribute('width',150); rect.setAttribute('height',48);
    rect.setAttribute('x',-75); rect.setAttribute('y',-24);
    rect.setAttribute('rx',8);
    rect.setAttribute('fill',n.bg); rect.setAttribute('stroke',n.fg);
    g.appendChild(rect);
    const txt=document.createElementNS('http://www.w3.org/2000/svg','text');
    txt.setAttribute('text-anchor','middle'); txt.setAttribute('dy','4');
    txt.setAttribute('fill',n.fg);
    txt.textContent = n.id + ' · ' + n.label;
    g.appendChild(txt);
    g.onclick=(e)=>{e.stopPropagation(); openDetail(n);};
    nodesG.appendChild(g);
  });
  updateTransform();
}

function updateTransform(){
  svg.querySelectorAll('g').forEach(g=>{
    if(g.parentNode===svg){}
  });
  const t=svg.querySelector('g'); if(!t) return;
  svg.childNodes.forEach(c=>{
    if(c.tagName==='g') c.setAttribute('transform',`translate(${transX},${transY}) scale(${scale})`);
  });
}

function openDetail(n){
  const d=document.getElementById('detail-body');
  let html=`<h2>${escapeHtml(n.id)}</h2>
    <span class="badge" style="background:${n.fg}">${TYPE_NAME[n.type]||n.type}</span>`;
  if(n.desc) html+=`<div class="field"><div class="k">内容 / 场景描述</div><div class="v">${escapeHtml(n.desc)}</div></div>`;
  if(n.options.length){
    html+=`<div class="field"><div class="k">选项（${(n.type==='Choice'?'该节点选项数：'+n.options.length:'')}）</div>
      <div class="v opt">${n.options.map(o=>`• ${o}`).join('\\n')}</div></div>`;
  }
  if(n.targets.length) html+=`<div class="field"><div class="k">跳转目标节点</div><div class="v">${n.targets.map(t=>`→ ${escapeHtml(t)}`).join('\\n')}</div></div>`;
  if(n.read_var) html+=`<div class="field"><div class="k">读变量</div><div class="v">${n.read_var}</div></div>`;
  if(n.write_var) html+=`<div class="field"><div class="k">写变量</div><div class="v">${n.write_var}</div></div>`;
  if(n.feedback) html+=`<div class="field"><div class="k">即时反馈</div><div class="v">${n.feedback}</div></div>`;
  if(n.shoot) html+=`<div class="field"><div class="k">拍摄素材提示</div><div class="v">${n.shoot}</div></div>`;
  d.innerHTML=html;
  document.getElementById('detail').classList.add('open');
}
function closeDetail(){ document.getElementById('detail').classList.remove('open'); }
function escapeHtml(s){ const d=document.createElement('div'); d.textContent=s; return d.innerHTML; }

// 筛选器
const flt=document.getElementById('filters');
Object.keys(TYPE_NAME).forEach(t=>{
  const c=TYPE_COLOR[t]||DEFAULT_COLOR;
  const lb=document.createElement('label');
  const cb=document.createElement('input'); cb.type='checkbox'; cb.checked=true;
  cb.onchange=()=>{ cb.checked?activeTypes.add(t):activeTypes.delete(t); render(); };
  lb.appendChild(cb);
  const i=document.createElement('i'); i.style.background=c[0];
  lb.appendChild(i); lb.appendChild(document.createTextNode(TYPE_NAME[t]));
  flt.appendChild(lb);
});
// 图例
const lg=document.getElementById('legend');
Object.keys(TYPE_NAME).forEach(t=>{
  const c=TYPE_COLOR[t];
  const s=document.createElement('span');
  const i=document.createElement('i'); i.style.background=c[0];
  s.appendChild(i); s.appendChild(document.createTextNode(TYPE_NAME[t]));
  lg.appendChild(s);
});

// 缩放 / 拖拽
canvas.onwheel=e=>{ e.preventDefault();
  const f=e.deltaY<0?1.1:0.9; scale*=f; updateTransform(); };
let dragging=false, sx=0, sy=0, px=0, py=0;
canvas.onmousedown=e=>{ dragging=true; sx=e.clientX; sy=e.clientY; px=transX; py=transY;
  canvas.classList.add('dragging'); e.preventDefault(); };
window.onmousemove=e=>{ if(!dragging)return; transX=px+(e.clientX-sx); transY=py+(e.clientY-sy); updateTransform(); };
window.onmouseup=()=>{ dragging=false; canvas.classList.remove('dragging'); };
function resetView(){ scale=1; transX=0; transY=0; updateTransform(); }

render();
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description="框架节点图 → 可视化 HTML 生成器（Q3-B 交付物）")
    ap.add_argument("csv", help="节点明细表 CSV（05_节点明细表.csv）")
    ap.add_argument("-o", "--output", default="05_框架节点图.html", help="输出 HTML 路径")
    ap.add_argument("--title", default="互动影游框架节点图", help="页面标题")
    args = ap.parse_args()

    nodes = read_nodes(args.csv)
    if not nodes:
        print("❌ 未读到节点，请检查 CSV 表头（需含 '节点ID' 列）。", file=sys.stderr)
        return 2
    graph = build_graph(nodes)
    html = (HTML_TEMPLATE.replace("__TITLE__", ihtml.escape(args.title))
                        .replace("__GRAPH_JSON__", json.dumps(graph, ensure_ascii=False)))
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"✅ 已生成可视化节点图：{args.output}")
    print(f"   节点数 = {len(graph['nodes'])}，连线数 = {len(graph['links'])}")
    print(f"   双击即可在浏览器打开，无需联网、无外部依赖。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
