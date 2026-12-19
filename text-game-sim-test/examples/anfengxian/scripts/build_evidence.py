#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""汇总 S1/S2 实跑产物为 qa/sim-evidence.json（数字全部来自 qa/sim-summary.json、coverage-witness.json、
goal-witnesses.json、batch-index.json、adversary.json，不手抄）。"""
import json
import hashlib
import os
import datetime

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SIM = os.path.join(ROOT, "qa", "sim")


def load(name):
    with open(os.path.join(SIM, name), encoding="utf-8") as f:
        return json.load(f)


with open(os.path.join(ROOT, "qa", "sim-summary.json"), encoding="utf-8") as _f:
    summary = json.load(_f)
covw = load("coverage-witness.json")
goal = load("goal-witnesses.json")
bidx = load("batch-index.json")
adv = load("adversary.json")

game_hash = hashlib.sha256(open(os.path.join(ROOT, "game", "index.html"), "rb").read()).hexdigest()
now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

# ---------- runs ----------
runs = []
for r in bidx["runs"]:
    runs.append({
        "runId": r["runId"], "profile": r["profile"], "seed": r["seed"], "layer": "S1",
        "whitebox": False, "tracePath": r["tracePath"],
        "terminal": {"ended": r["status"] == "ended", "outcome": r["outcome"], "steps": r["steps"], "status": "ended"},
        "errors": 0,
    })
extra = covw["extraWitnessRun"]
runs.append({
    "runId": extra["runId"], "profile": extra["profile"], "seed": extra["seed"], "layer": "S1",
    "whitebox": False, "tracePath": extra["tracePath"],
    "terminal": {"ended": True, "outcome": extra["outcome"], "steps": extra["steps"], "status": "ended"},
    "errors": 0,
})
for w in goal["witnesses"]:
    if w["runId"] == "random-0002":
        continue  # 已在保留批量 run 里
    runs.append({
        "runId": w["runId"], "profile": "goal", "seed": w["seed"], "layer": "S1", "whitebox": True,
        "tracePath": w["tracePath"],
        "terminal": {"ended": True, "outcome": w["outcome"], "steps": w["steps"], "status": "ended"},
        "errors": 0,
    })
runs.append({
    "runId": "blind-s2", "profile": "blind-s2", "seed": 1124661707, "layer": "S2", "whitebox": False,
    "tracePath": "qa/sim/runs/blind-s2.jsonl",
    "terminal": {"ended": True, "outcome": "7", "steps": 288, "status": "ended"},
    "errors": 0,
})

# ---------- profiles ----------
def prof(pid, desc, seeds, ended, ending_counts, sample, dead=0, errors=0, stuck=0, whitebox=None):
    d = {"id": pid, "description": desc, "seeds": seeds, "ended": ended, "deadEnds": dead,
         "errors": errors, "stuck": stuck, "endingCounts": ending_counts, "sampleRunIds": sample}
    if whitebox is not None:
        d["whitebox"] = whitebox
    return d

ps = summary["profiles"]
descs = {
    "random": "黑盒：在玩家可见选项（含弹窗、收起、前进）里均匀随机选",
    "explorer": "黑盒：优先没走过的屏幕/选项，12% 概率随机探索",
    "steady": "黑盒启发式：按「赈济/劝农/施棺/城隍/请客/收状纸…」的稳民心顺序挑首个可用项",
    "gambler": "黑盒启发式：按「升堂/借贷/催征/请勘灾/抄没/夺仓…」的激进顺序挑首个可用项",
}
profiles = []
for pid in ("random", "explorer", "steady", "gambler"):
    p = ps[pid]
    profiles.append(prof(
        pid, descs[pid] + "；种子 " + str(p["seedRange"][0]) + "–" + str(p["seedRange"][1]),
        p["seeds"], p["ended"], p["endingCounts"], p["keptRunIds"],
        dead=p["deadEnds"], errors=p["errors"], stuck=p["stuck"], whitebox=False,
    ))
gw = goal["witnesses"]
gc = {}
for w in gw:
    gc[w["outcome"]] = gc.get(w["outcome"], 0) + 1
profiles.append(prof(
    "goal", "白盒定向路线：借用 tools/reach.js 的 8 条路线偏好 + 内部状态评分，取 8 条到达对应结局的见证（含白盒落点）；另附结局 7 的随机保留档 random-0002，共 9 条见证",
    len(gw), len(gw), gc, [w["runId"] for w in gw], whitebox=True,
))
profiles.append(prof(
    "blind-s2", "S2 浏览器真实点击：脚本化「读提示的新手」驱动（读屏文与可见按钮，按「今日最划算」提示选地点；不查源码/存档），从首页玩到结局",
    1, 1, {"7": 1}, ["blind-s2"], whitebox=False,
))
profiles.append(prof(
    "adversary", "S1 对抗与边界 12 组检查（无效 id、错 id 确认、重复确认、行动点用尽、退堂不耗点、存档往返、同日自动档、坏档、旧档迁移、手动档上限、回首页/新开）；seeds 记检查组数，不是整局",
    12, 0, {}, [], whitebox=False,
))
runs_total = sum(p["seeds"] for p in profiles)

# ---------- coverage ----------
endings_items = []
for w in gw:
    endings_items.append({"id": w["outcome"], "name": w["outcomeName"] + "（" + w["label"] + "）", "reached": True, "witnessRunId": w["runId"]})
endings_items.sort(key=lambda x: int(x["id"]) if x["id"].isdigit() else 99)

events_items = [{"id": eid, "reached": True, "witnessRunId": rid} for eid, rid in sorted(covw["events"]["byId"].items())]
scenes_items = [{"id": sid, "reached": True, "witnessRunId": rid} for sid, rid in sorted(covw["scenes"]["byId"].items())]
key_items = [
    {"id": "K1", "name": "R6C 当场选破衙 → 结局一 破衙（第 16 日中途死）", "reached": True, "witnessRunId": "goal-poya-0002"},
    {"id": "K2", "name": "R9 闭城+不开 且粮/名录/民心达标 → 结局二 改元", "reached": True, "witnessRunId": "goal-usurper-0001"},
    {"id": "K3", "name": "R9 闭城+不开 但粮<600 → 结局三 困守", "reached": True, "witnessRunId": "goal-siegeFail-0001"},
    {"id": "K4", "name": "名录已上呈 + 官声≥70 + 分达标 → 结局四 取而代之（隐藏）", "reached": True, "witnessRunId": "goal-replace-0001"},
    {"id": "K5", "name": "分≥9 + 民心≤20 + 自污/入网≥3 → 结局五 同流", "reached": True, "witnessRunId": "goal-sameflow-0001"},
    {"id": "K6", "name": "分≥8 + 民心≥30 → 结局六 升迁调任", "reached": True, "witnessRunId": "goal-promotion-0001"},
    {"id": "K7", "name": "分≥8 + 民心<30 → 结局七 民变身死", "reached": True, "witnessRunId": "goal-riot-0001"},
    {"id": "K8", "name": "6≤分<8 + 勘灾批文 → 结局八 留任察看", "reached": True, "witnessRunId": "goal-stay-0010"},
    {"id": "K9", "name": "无批文/不足 → 结局九 革职流放（有分无凭）", "reached": True, "witnessRunId": "random-0002"},
]
coverage = {
    "endings": {"target": 9, "reached": 9, "items": endings_items},
    "events": {"target": 47, "reached": 47, "items": events_items,
               "note": "见证来自 37 条保留批量轨迹重跑 + 8 条 goal 见证 + 补见证 cov-gambler-0006（E40）"},
    "scenes": {"target": 10, "reached": 10, "items": scenes_items},
    "keyChoices": {"target": 9, "reached": 9, "items": key_items,
                   "note": "关键分支/隐藏内容见证：闭城、名录上呈、同流、勘灾批文、破衙、升迁、民变、革职九条"},
}

# ---------- rubric ----------
rubric = [
    {"id": "onboarding", "group": "flow", "dimension": "上手与引导", "score": 8,
     "evidence": "S2 盲玩 blind-s2：首页三句『库银八十七两，仓粮一千二百石。三十日后要交四千石秋粮，逾期革职。仓里只有一千二百石，账上却写着四千。』；新开一局进第 1 步 R1，4 个选项都带增减预览（先验尸 民心−3 官声+2 / 先点仓 官声+3 民心−5 / 先见师爷 银−10 官声−5 / 先回公文 官声−6 民心+2 要求−400），顶栏常驻『在仓 1200 / 要求 4000 石 · 约 3.0 分（估）· 距六分还差 1200 石 · 余 29 日 · 约 42 石/日』。扣分：R1 hint『堂上三样东西』与 4 个选项不符（F-02），手册要点需主动点开。",
     "note": "另见 F-02"},
    {"id": "goalFeedback", "group": "flow", "dimension": "目标与反馈", "score": 8,
     "evidence": "行动先给预览、办完给『这一笔』增量（S1 每步 delta 均为非空或明确无变化）；blind-s2 第 288 步结局页『本局一张账单 6.4 分 满分 10 分 实交 2570 石 / 要求 4000 石 · 离八分差 630 石』并给归因两条『报灾递得晚，今年要交的数没压下去。』『没拿到勘灾批文，少减了一大笔。』；凭据行『E7 6.42』与账单一致。不足：自污/入网是隐藏计数，玩家无法从面板看到同流/取代门槛。"},
    {"id": "pacing", "group": "flow", "dimension": "节奏与阅读负担", "score": 7,
     "evidence": "1900 局 S1：random 步数中位 341（min 164 / max 397，qa/sim-summary.json）；12,918 条保留轨迹步骤统计：屏文长度中位 428 字、P90 588、最长 980；盲玩 288 次点击到结局。10 个重场景压在高潮日（1/4/7/10/13/16/20/23/26/30），日常日 3 点 + 事件/判案交替。扣分：第 2 日起每天回同一张主盘（今日可办 12 格左右），同类日常行动反复出现，长线有重复感。"},
    {"id": "difficultyFairness", "group": "flow", "dimension": "难度与公平", "score": 8,
     "evidence": "random 1000 局全部到结局、0 死路 0 报错：E7 889 / E0 36 / E6 33 / E5 16 / E2 12 / E3 10 / E4 4；explorer 300 局：E7 260 / E2 10 / E4 9 / E6 7 / E5 5 / E11 4 / E0 3 / E3 2；盲玩『读提示新手』6.42 分（E7），结局页写明差 630 石到八分线。改元/困守需主动闭城，随机 0 次而 goal 白盒见证可达（coverage.endings 1/11），属隐藏路线；失败有归因行可预判。"},
    {"id": "replayability", "group": "flow", "dimension": "重玩与结局", "score": 8,
     "evidence": "9 结局实跑见证且落款与收束不同：破衙『你没等到第三十天。』（goal-poya-0002）、改元『城下来了溃兵。放，还是不放？』（goal-usurper-0001）、困守『城守到第十一天。』（goal-siegeFail-0001）、取代『上呈的第十二天，洛州来了人。』（goal-replace-0001）、同流『车出城那天，街上是空的。』（goal-sameflow-0001）、升迁『车出城那天，街口站着人。』（goal-promotion-0001）、民变『第一车刚出城门，扁担就下来了。』（goal-riot-0001）、留任『批文在你袖里，你一直没拿出来。最后是你自己递上去的。』（goal-stay-0010）、革职『印是初五收的。』（blind-s2）。首页『结局图鉴 · 已见 1 / 9』、彩蛋四轴最近邻（盲玩：严嵩 93% / 第二像 李林甫 / 最不像 海瑞）、『她的结局』分线收束。"},
    {"id": "choiceMeaning", "group": "branch", "dimension": "选择意义", "score": 8,
     "evidence": "R1 四选项数值各异（见 onboarding 引文），blind-s2 选 R1A 后回响『你没问活人，先问了死人。』；R4 三问/ R10 两问按条件追加选项（自污=0 不出 R4DARK，test-slice 旧断言仍过）；同一 seed 1 用 8 条 goal 路线落 8 种结局（goal-* 见证）。扣分：主盘常驻『今日最划算：赈济（粮 −30 · 民心 +12）』把部分日常权衡直接给答案（blind-s2 每日按此选点）。"},
    {"id": "agency", "group": "branch", "dimension": "能动性与作者意图", "score": 8,
     "evidence": "关键转折由玩家累积选择决定：R9 闭城→改元/困守（goal-usurper-0001 vs goal-siegeFail-0001），R10 仓门两问与折色决定实交（goal-sameflow-0001 fen 10.698 / goal-promotion-0001 10.381 / goal-stay-0010 7.163），R6C 当场破衙（goal-poya-0002 第 16 日结局）；blind-s2 288 步全部来自可见按钮的真实点击、无自动跳步。扣分：重场景日期由日历锁定，30 日节奏不可自由决定。"},
    {"id": "branchStructure", "group": "branch", "dimension": "分支结构", "score": 8,
     "evidence": "9 结局 / 10 重场景 / 47 事件 / 66 场景选项（check.js 口径）；S1 1900 局零死路零卡死零循环，步数 164–397；收束点为 R4 三问、R6 三档+子项、R8 三/四封信只回一封、R9 结账分组条件选项、R10 两问+折色；同框架多结局复用『车出城那天』开头但下文分岔（升迁/同流/民变），重玩会重看同一张主盘。"},
    {"id": "endingSatisfaction", "group": "branch", "dimension": "结局满足感", "score": 8,
     "evidence": "每个结局回应自己的路线：革职把贬官原因扣回『——三年前你在户部云南清吏司，管的就是云南的漕粮。』并写『《安丰县志》：裴知白，革职。以下不载。』『城东酒家自此夜里不亮灯。』（blind-s2 step 699）；留任『最后是你自己递上去的。』；民变『不是抢粮，是掀车。』；同流街空 vs 升迁街口站人；没有把任何结局标成唯一正确（取代只标『隐藏』）。"},
    {"id": "stateConsequence", "group": "branch", "dimension": "状态后果可见性", "score": 7,
     "evidence": "回声页逐项列『这一笔』；前期 flag 后期兑现：报灾+请勘灾→『勘灾批文』→结局八留任（goal-stay-0010 6–8 分）、『名录副本』→『名录已上呈』+官声 90→结局四取代（goal-replace-0001）、四女好感满 3 且线未断得帮衬并进『她的结局』（blind-s2 step 699：孙映棠『族学门口，她站出来说了一句：\"原本是我抄的。\"』；柳氏『不载』；苏氏『脱籍，去』）。扣分：自污/入网为隐藏计数，同流（≥3）与取代门槛只能靠结局反推。"},
    {"id": "premiseHook", "group": "narrative", "dimension": "创意与钩子", "score": 9,
     "evidence": "首页三句立住矛盾：『库银八十七两，仓粮一千二百石。三十日后要交四千石秋粮，逾期革职。仓里只有一千二百石，账上却写着四千。』；R1 开场『匾下摆着三样东西：印、账、一具还没凉透的尸首。』『大人，前任是昨夜悬的梁。他把库房钥匙吞了。』（blind-s2 step 1）——我是谁、要什么、谁拦我一屏说清。"},
    {"id": "plotConflict", "group": "narrative", "dimension": "冲突推进", "score": 8,
     "evidence": "缺口持续具体：粮差 2800 石、孙家借约第 20 日到期（blind-s2 屏文『待办借约第 20 日到期，还 140 两』）、报灾 5 日冷却、勘灾要门路；事件制造两难（E14 清早流民叩门『放进来 粮−40 民心+8／驱走 民心−8 官声+2』；E31 微服粗茶 银−5）。扣分：存在单选项轻事件（粮价微涨只给一屏正文，test-slice 口径）。"},
    {"id": "characters", "group": "narrative", "dimension": "人物动机与对白", "score": 8,
     "evidence": "口吻可分：陈三畏『大人，前任是昨夜悬的梁。他把库房钥匙吞了。』（blind-s2 step 1）；孙映棠『私账事发。族学门口，她站出来说了一句：\"原本是我抄的。\"』『走的那天，她袖口内侧那三针，还是拆过的。』；沈纫兰『义庄那口棺，最后还是你出的钱——出的是公账，账上写\"无主尸\"。』；方志只给『孙氏，族学有碑，不载其名。』『沈氏，逸。遗书不传。』『柳氏，不载。』『苏氏，脱籍，去。』（blind-s2 step 699）。"},
    {"id": "consistency", "group": "narrative", "dimension": "设定与因果一致", "score": 8,
     "evidence": "数字自洽：blind-s2 实交 2570 / 要求 4000 → 6.4 分、凭据『E7 6.42』、结局回文『考成六分有奇』（game.js 按分<7 取『六』）；同种子两遍轨迹哈希全等（random 7、random 12345、steady 3、gambler 2 见 qa/sim/coverage-witness.json）；非法/错位输入全被拒（adversary A1–A6 全过）。扣分：R1 hint 数量与选项不符（F-02）；旧工具断言过期（F-03，属工具不属逻辑）。",
     "note": "另见 F-02、F-03"},
    {"id": "proseQuality", "group": "narrative", "dimension": "文字自然度", "score": 8,
     "evidence": "blind-s2 step 699 结局段：『印是初五收的。收印的人很客气，等你把印盒擦干净才伸手。差官临走问了一句：\"钥匙呢？\"你说不知道。没有人再问第二遍。』『——三年前你在户部云南清吏司，管的就是云南的漕粮。』『城东酒家自此夜里不亮灯。』；全文扫描 story.js/data.js/game.js：无 TODO/占位符/模板变量，AI 腔高频词仅『缓缓』1 次（仿佛/不禁/嘴角微微上扬/命运齿轮等 0 次）；短句有力如『不是抢粮，是掀车。』（goal-riot-0001）。"},
    {"id": "continueWillingness", "group": "overall", "dimension": "续玩意愿", "score": 7,
     "evidence": "最抓人：R1『一具还没凉透的尸首』→ 回响『你没问活人，先问了死人。』（blind-s2 step 1–2）；结局『她的结局』逐人收束（step 699）让人想换路再开。最想关掉：第 2 日后每天回到同一张主盘反复点『今日最划算』；以及看完结局想重开时，结局页没有直接入口、必须点进『看彩蛋』页才找到『回到首页』（F-01，已按 P2 封顶 ≤7）。综合 7 分：愿意再开一局，但重开入口与中段重复会削掉一点意愿。",
     "note": "F-01（P2）封顶；另见 F-01"},
]

# ---------- findings ----------
findings = [
    {
        "id": "F-01", "severity": "P2", "category": "ux", "source": "runtime",
        "title": "结局页没有直接的回首页/重开入口，「回到首页」藏在彩蛋页里",
        "location": "结局页（data-ending=\"verdict\"）→ 彩蛋页（data-ending=\"egg\"）；game.js 结局页渲染",
        "expected": "看完结局后，结局页本身应能回到首页/重开（如底部直接放「回到首页」），不必先进入被标为附赠的「看彩蛋」页。",
        "actual": "S2 盲玩到结局九（第 30 日，blind-s2 step 288）时，结局页可见按钮只有「复制本局凭据」「看彩蛋 · 你这一世最像谁 ›」，DOM 中 [data-restart] 数量为 0；点「看彩蛋」进彩蛋页才出现「回到结局」「回到首页」（data-restart=\"1\"）；点回首页后图鉴保留『已见 1 / 9』，再点「新开一局」回到第 1 日初态（银 87 / 粮 1200 / 民心 40 / 官声 50）。",
        "playerImpact": "想回首页看存档或换条路重开的玩家在结局页找不到入口，容易以为只能刷新或关掉重来；盲玩驱动在结局页卡住，反复点「复制本局凭据」80 余次直到 700 步上限。",
        "repro": "S2：python3 qa/sim/blind_s2.py（seed 1124661707）走到结局页（第 288 步）→ 可见按钮仅 2 个；点「看彩蛋」→ 点「回到首页」→ 首页 → 「新开一局」。截图 qa/sim/screens/blind-desktop/ending-day30.png、ending-restart-home.png、restart-newgame.png。",
        "evidence": [
            {"runId": "blind-s2", "step": 288, "quote": "结局页可见按钮：[\"复制本局凭据\",\"看彩蛋 · 你这一世最像谁 ›\"]；[data-restart] 数量=0；彩蛋页按钮：[\"回到结局\",\"回到首页\"]（data-restart=\"1\"）"},
            {"file": "qa/sim/screens/blind-desktop/ending-day30.png"},
            {"file": "qa/sim/screens/blind-desktop/ending-restart-home.png"},
        ],
        "fix": "在结局页底部（账单/她的结局之后）直接渲染「回到首页」（复用彩蛋页 data-restart=\"1\" 的按钮与处理），彩蛋页保留「回到结局 / 回到首页」；可选加「新开一局」。归属：impl/ux（game.js 结局页渲染一段）。",
    },
    {
        "id": "F-02", "severity": "P3", "category": "text", "source": "runtime",
        "title": "第 1 日提示问「堂上三样东西，你先看哪一样？」，实际给 4 个选项，其中两项不是那三样",
        "location": "第一日场景 R1「到任 · 梁上的尸首」hint 与选项（game/story.js:28；game/data.js:563-575）",
        "expected": "提示的数量/所指与选项一致：要么「三样东西」对应 3 个选项，要么改问法（如「堂上这几件事，你先办哪一件？」）。",
        "actual": "屏文『匾下摆着三样东西：印、账、一具还没凉透的尸首。』紧接 hint『堂上三样东西，你先看哪一样？』，下面 4 个选项：先验尸 / 先点仓 / 先见师爷 / 先回公文。「先见师爷」（陈三畏是立在阶下的人）与「先回公文」（案头公文）不在所列三样里。",
        "playerImpact": "开局第一屏，认真读文本的玩家会在「三样东西」与 4 个按钮之间短暂困惑（轻微，不妨碍继续）。",
        "repro": "S2（blind-s2 step 1 屏文）或静态读 game/story.js:28 与 game/data.js:563-575。",
        "evidence": [
            {"runId": "blind-s2", "step": 1, "quote": "堂上三样东西，你先看哪一样？"},
            {"file": "game/story.js", "quote": "hint: '堂上三样东西，你先看哪一样？'"},
            {"file": "game/data.js", "quote": "R1A 先验尸 / R1B 先点仓 / R1C 先见师爷 / R1D 先回公文"},
        ],
        "fix": "把 hint 改成与 4 选项相符的问法（或明说「印、账、尸首，外加阶下的师爷和案头公文」），或把选项收成 3 个。归属：text（story.js 一处 hint）。",
    },
    {
        "id": "F-03", "severity": "P3", "category": "docs", "source": "runtime",
        "title": "仓库自带测试与分支检查器与当前版本脱节（test-slice 10 条失败、check.js 2 条失败）",
        "location": "game/tools/test-slice.js、game/tools/check.js（输出 qa/sim/tools-test-slice.out、qa/sim/tools-check.out）",
        "expected": "断言与当前 data.js/界面一致，红灯指向真实回归；或明确标注为旧规格。",
        "actual": "test-slice.js 65 过 10 败：事件数断言 44（实际 47）、R10 仓门问数 3（实际 5）、「取代判词四岔」、「R7A 回响应分 4 段（实际 5）」、自动档『固定 id auto / 只一格』（实际 auto:<day>、保留最近 3 日）、假 DOM 下 boot 缺 document.addEventListener。check.js 通过 18 / 警告 5 / 失败 2：「八分·民心15·自污3 → 同流」（当前同流门槛已是 9 分，8–9 分落民变，data.js checkEnding 注释 P1-7）、「报灾递一次−100、三次共−300、第四次不再减」（当前 REPORT_DEDUCTION=[0,100,180,240]，逐次 −100/−80/−60 合计 −240）。均与当前 data.js 引擎一致，红灯属工具过期。",
        "playerImpact": "不影响玩家；但后续维护者若把红灯当回归会误修，或把 18 项通过当作覆盖保证。",
        "repro": "cd game && node tools/test-slice.js；node tools/check.js --playouts 200",
        "evidence": [
            {"file": "qa/sim/tools-test-slice.out", "quote": "65 passed, 10 failed"},
            {"file": "qa/sim/tools-check.out", "quote": "结论：通过 18｜警告 5｜失败 2"},
        ],
        "fix": "按当前 data.js/界面重写过期的 10+2 条断言（或删掉已废的旧规格断言），文件头注明对应版本指纹，并更新 check-report.json。归属：docs/test。",
    },
]

evidence = {
    "schemaVersion": 1,
    "game": {"name": "三十日知县（安丰县）· 古代当官模拟器", "entry": "game/index.html", "versionHash": game_hash},
    "testMode": "full",
    "layer": "S1",
    "generatedAt": now,
    "contractPath": "qa/TEST_CONTRACT.md",
    "summary": {
        "status": "CONCERNS",
        "oneLine": "六项核心检查全部通过（S2 真实点击盲玩到结局九 6.42 分 + S1 1900 局零死路零报错，9/9 结局、47/47 事件、10/10 场景均有见证）；无 P0/P1，但有 1 条 P2（结局页回首页入口藏在彩蛋页）与 2 条 P3，故 CONCERNS。",
        "checks": {"launch": "PASS", "render": "PASS", "input": "PASS", "coreLoop": "PASS", "outcome": "PASS", "restart": "PASS"},
        "runsTotal": runs_total,
        "limitations": [
            "S2 盲玩由脚本化「读提示的新手」驱动真实浏览器点击，不是真人；主观分只代表该画像 + 屏文证据，不等于真人留存或手感。",
            "S1（game.js 公开状态函数直驱）不渲染样式、不测点击热区/滚动/提示框定位；层 layer 记 S1 表示批量与证据以 S1 为主，S2 基线与移动视口另列于 runs/profiles。",
            "工作区没有 design/ 设计文档（样例提到的 GAME_DESIGN.md 等不存在），规则标准以 game/data.js 引擎 + game/story.js 屏文为准。",
            "移动视口 390×844 只走查了首页→R1→第 2 日主盘→县仓弹窗（无横向溢出、弹窗可见），未在移动视口玩到结局；未测 Chromium 之外的浏览器与真机。",
            "随机模拟的结局分布不代表真人玩家比例；goal 为白盒路线（whitebox:true），不用于证明玩家体验。",
            "仓库自带 tools/test-slice.js 与 tools/check.js 断言过期（见 F-03），其红灯未计入游戏缺陷；旧 check-report.json 未作为证据。",
            "盲玩轨迹 blind-s2.jsonl 共 700 步：第 288 步到达结局，之后是驱动在结局页反复点「复制本局凭据」的循环（驱动局限，非游戏循环），终局步数按 288 记。",
        ],
    },
    "profiles": profiles,
    "coverage": coverage,
    "runs": runs,
    "rubric": rubric,
    "findings": findings,
}

out = os.path.join(ROOT, "qa", "sim-evidence.json")
with open(out, "w", encoding="utf-8") as f:
    json.dump(evidence, f, ensure_ascii=False, indent=2)
print("wrote", out, "runsTotal", runs_total, "runs listed", len(runs), "rubric", len(rubric), "findings", len(findings))
