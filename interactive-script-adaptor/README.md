# 互动影游剧本改造器（Interactive Script Adaptor）· 使用索引

> 把一份**线性普通剧本**改造成**带完整框架节点图的分支互动影游剧本**。
> 主线固定，分支通过**对话式提问 + 设定提示**逐步完善。

## 30 秒上手

1. 准备好你的**原始剧本正文**（短剧/微短剧/小说章节均可）。
2. 把剧本丢给加载了本 Skill 的助手，说：
   > "帮我把这个剧本改成互动影游剧本，出框架节点图。"
3. **【新增·必须先答】助手会先连问三个问题（Q1→Q2→Q3），这三个答案决定后面所有参数上限**：
   - **Q1 目标投放平台**：A 微信小程序/抖音互动视频（轻量，单局 10–20 分、每 1–2 分一选、分叉深度 ≤2、变量 ≤5、选项默认 2）/ B Steam·手机 App（中重度）/ C 网页文字试水。
   - **Q2 每个选择的选项数量**：Skill **先按剧本逐节点分析**给建议（依据决策空间/信息完全度/后果可区分度/平台档位），再让你决定"按建议走 / 统一 2 项 / 统一 3 项 / 我逐节点指定"。
   - **Q3 框架节点图格式**：A Mermaid 文本（进文档）/ B 可视化 HTML（可交互演示，**单文件无依赖**），**默认两个都要**。
4. 助手会按 **7 步工作流**推进，每一步都会**先问你关键决策，再出该步产物**：
   - Step 1 → `01_适配评估报告.md`（这 IP 适不适合互动化？）
   - Step 2 → `02_主线关键路径.md`（先提纯主线）
   - Step 3 → `03_选择节点候选表.csv`（哪些场景该分叉？）
   - Step 4 → `04_剧情树.md` + `04_人物内核边界表.csv`（第二剧本框架）
   - Step 5 → `05_框架节点图.md` + `05_节点明细表.csv`（**你要的节点图**）
   - Step 6 → `06_分支剧本正文.md`（按专用格式落成分支）
   - Step 7 → `07_验证与合规清单.md`（Demo 测试 + 合规前置）

## 目录结构

```
interactive-script-adaptor/
├── SKILL.md                         # 主说明：能力边界、输入、7步工作流、设计禁忌
├── README.md                        # 本文件
├── references/
│   ├── node-types.md                # 节点类型定义 + Mermaid 画法
│   ├── script-format.md             # 互动影游剧本专用格式规范
│   └── design-principles.md         # 分支设计四方法论（结构形态/黄金法则/人物一致性/体量/合规）
├── templates/
│   ├── branch-script-template.md    # 分支剧本正文模板
│   └── node-detail-template.csv     # 节点明细表模板（含示例数据）
└── scripts/
    ├── validate_structure.py        # 校验：按 --platform 档位校验深度/变量/密度/选项数/孤立节点
    ├── tree_to_mermaid.py           # 生成 Mermaid 图；加 --html 生成可视化交互 HTML 节点图
    └── tree_to_html.py              # （被上者调用）纯 SVG 交互节点图的 HTML 生成内核
```

## 关键脚本

```bash
# ① 校验节点图（按平台档位自动套用上限：A=微信/抖音轻量，B=Steam/App中重度）
python3 scripts/validate_structure.py 05_节点明细表.csv --platform A
python3 scripts/validate_structure.py 05_节点明细表.csv --platform B --max-depth 4

# ② 生成 Mermaid 图（Q3-A，可贴进 Markdown / Wiki / 飞书 / 语雀）
python3 scripts/tree_to_mermaid.py 05_节点明细表.csv -o 05_框架节点图.md

# ③ 生成可视化交互 HTML 节点图（Q3-B，单文件、双击即开、无 CDN 依赖）
python3 scripts/tree_to_mermaid.py 05_节点明细表.csv --html -o 05_框架节点图.html --title "我的互动影游节点图"
```

> **② 和 ③ 为什么都要**：Mermaid 进文档、进版本管理、贴 Wiki；HTML 拿去**给导演 / 投资人 / 团队演示**——可缩放、可拖拽、点击节点看选项文案与变量读写。两者互补，默认都生成。

## 核心原则（务必先读）

- **互动影游是游戏，不是带选项的短剧。**
- **先写主线，再加分支。**
- **分支必须收束**（用汇流点控体量）。
- **每个选择都要有真实后果与即时反馈**，无伪选择。
- **每条分支、每个结局都要过审。**

详见 `SKILL.md` 与 `references/design-principles.md`。
