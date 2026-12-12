# 节点类型定义（Node Types）

互动影游剧本的框架节点图由以下 5 类基础节点构成。所有节点均有唯一 ID（如 `S03`、`C02`、`Q01`、`M01`、`BE04`）。

## 1. 节点类型表

| 类型 | 标识 | 说明 | 必填字段 | 可选字段 |
|---|---|---|---|---|
| **剧情节点** | `Scene` / `S` | 一段线性视频/剧本内容，无分支，纯播放 | 场景描述、拍摄素材提示 | 背景音乐、情绪节拍 |
| **选择节点** | `Choice` / `C` | 玩家做选择，2–4 个选项，每选项跳转到不同/相同节点 | 选项文案列表、每选项的目标节点、每选项的变量读写 | 倒计时、默认选项 |
| **QTE 节点** | `QTE` / `Q` | 即时操作判定（按键、滑动、点击时机），分成功/失败走向 | 操作描述、时机判定、成功目标、失败目标（常为 BE） | 难度、重试次数 |
| **汇流节点** | `Merge` / `M` | 多条分支在此汇合回主干；可读取此前变量以保留"选择痕迹" | 汇合目标节点、需读取的变量清单 | 汇流过渡台词 |
| **结局节点** | `Ending` / `E` | 终态节点，分 BE/NE/TE | 结局类型、结局文案、达成条件（变量阈值） | 彩蛋、复盘提示 |

### 结局类型约定

- `BE` — Bad Ending（坏结局 / 失败结局 / 死亡结局）
- `NE` — Normal Ending（普通结局）
- `TE` — True Ending（真结局，通常需满足全部隐藏条件）
- 编号规则：`BE001`、`NE002`、`TE001`，全局唯一、不重号。

## 2. 变量（Flag / Variable）

分支之间靠"变量"传递状态，使已收束的物理路径仍能体现玩家此前的选择痕迹。常见变量类别：

| 类别 | 示例 | 作用 |
|---|---|---|
| 好感度 | `affection.linqing` | 决定恋爱线/结盟线走向与结局 |
| 信任值 | `trust.zhangsan` | 决定角色是否向主角透露关键信息 |
| 线索旗标 | `flag.knowSecret`、`flag.hasKnife` | 决定后续场景是否解锁、台词是否变化 |
| 路线标记 | `route = "新世界线"` | 区分永不汇合的超大分叉（时间洞穴） |
| 情绪标记 | `emotion = "唏嘘"` | 仅影响过渡台词，随后汇流 |

> 建议：Demo 阶段 3–8 个变量，商业产品 8–15 个；超过 8 个必须用表格严格管理，超过 15 个需专业工具（Articy:draft）[citation:8]。

## 3. Mermaid 画法规范

### 3.1 基础画法

```mermaid
flowchart TD
    S01["S01 开场：主角回到老宅"] --> C01
    C01{"C01 要不要打开那封信？"}
    C01 -->|"打开"| S02a
    C01 -->|"烧掉"| S02b
    S02a["S02a 得知身世秘密<br/>flag.knowSecret=true"] --> M01
    S02b["S02b 一无所知<br/>flag.knowSecret=false"] --> M01
    M01["M01 汇流：三人晚餐<br/>（按 flag 变化台词）"] --> C02
```

### 3.2 形状约定

| 形状 | 用途 |
|---|---|
| `[ ]` 方框 | 剧情节点 Scene |
| `{ }` 菱形 | 选择节点 Choice |
| `{{ }}` 双菱形 | QTE 节点 |
| `( )` 圆角框 | 汇流节点 Merge |
| `(( ))` 圆形 | 结局节点 Ending（可用颜色区分 BE/NE/TE） |
| `==` 子图 `==` | 分章（Chapter）分组 |

### 3.3 样式约定

```mermaid
flowchart TD
    classDef scene fill:#e1f5fe,stroke:#0288d1
    classDef choice fill:#fff9c4,stroke:#fbc02d
    classDef qte fill:#ffe0b2,stroke:#f57c00
    classDef merge fill:#e8f5e9,stroke:#388e3c
    classDef be fill:#ffcdd2,stroke:#d32f2f
    classDef ne fill:#d7ccc8,stroke:#5d4037
    classDef te fill:#f8bbd0,stroke:#c2185b
```

### 3.4 汇流写法要点

汇流节点务必显式写出"读取了哪些变量"，否则读者无法判断"选择痕迹"如何保留：

```mermaid
M01["M01 汇流<br/>if flag.knowSecret → 台词A<br/>else → 台词B"]
```

### 3.5 时间洞穴（大分叉，永不汇合）

```mermaid
C00{"C00 命运岔口"}
C00 -->|"离开"| R1["route=新世界线（独立发展7集）"]
C00 -->|"回宫"| R2["route=回宫线（独立发展25集）"]
```

## 4. 节点明细表（CSV）字段定义

见 `templates/node-detail-template.csv`，字段依次为：

`节点ID, 节点类型, 所属章节, 内容/场景描述, 选项A/操作, 选项A目标, 选项B/操作, 选项B目标, 读变量, 写变量, 即时反馈, 拍摄素材提示, 备注`
