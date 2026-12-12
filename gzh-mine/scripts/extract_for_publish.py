#!/usr/bin/env python3
"""
从 gzh-mine 的排版 html 里抽出正文，生成可直接交给 baoyu-post-to-wechat 的文件，
同时把标题 / 摘要 / 合集 / 封面路径整理成一份 meta.json，供投递和后台设封面用。

为什么需要抽正文：
    排版 html 的结构是  .titlebar + #content + .panel（标题栏和运营信息都在正文外）。
    baoyu 的 --html 模式只认 #output，找不到就退回 document.body —— 那会把标题栏、
    复制按钮、运营信息面板一起粘进公众号正文。

为什么需要 meta.json：
    摘要、合集、封面都不在正文里，但都是草稿的必填项。
    baoyu 的 --summary 能自动填摘要（含回读校验），只是要有人把文字递过去。

用法：
    python3 scripts/extract_for_publish.py 附件/D08-xxx-排版.html
    python3 scripts/extract_for_publish.py 输入.html 输出.html
    python3 scripts/extract_for_publish.py 排版.html --md 文章/D08-xxx.md

默认行为：
    输出 <原名>-投递.html + <原名>-投递.json
    md 路径不给时，按 附件/../文章/<同名>.md 猜一次

摘要取值优先级：
    1. md「运营信息」里的「摘要：」
    2. 正文第一段前 100 字（截到句号/问号/分号处）
    3. 空（交给微信自动截取正文前 54 字，通常很难看）
"""

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}

SUMMARY_LIMIT = 100      # 微信摘要上限 128，留余量
SUMMARY_FALLBACK = 100   # 无「摘要：」行时，从正文第一段取多少字
SENTENCE_END = "。！？；"


class ContentExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.depth = 0
        self.started = False
        self.finished = False
        self.parts = []
        self.doc_title = ""
        self._in_title = False
        self.img_count = 0

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "title":
            self._in_title = True

        if self.finished:
            return

        if not self.started:
            if tag == "div" and attr.get("id") == "content":
                self.started = True
                self.depth = 1
                self.parts.append(self.get_starttag_text())
            return

        if tag == "div":
            self.depth += 1
        if tag == "img":
            self.img_count += 1
        self.parts.append(self.get_starttag_text())

    def handle_startendtag(self, tag, attrs):
        if self.started and not self.finished:
            self.parts.append(self.get_starttag_text())
            if tag == "img":
                self.img_count += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if not self.started or self.finished:
            return
        if tag in VOID_TAGS:
            return
        if tag == "div":
            self.depth -= 1
            if self.depth == 0:
                self.parts.append("</div>")
                self.finished = True
                return
        self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        if self._in_title:
            self.doc_title += data
        if self.started and not self.finished:
            self.parts.append(data)

    def handle_comment(self, data):
        if self.started and not self.finished:
            self.parts.append(f"<!--{data}-->")

    def handle_entityref(self, name):
        if self.started and not self.finished:
            self.parts.append(f"&{name};")

    def handle_charref(self, name):
        if self.started and not self.finished:
            self.parts.append(f"&#{name};")


def parse_args(argv):
    """返回 (src, dst, md, 错误信息)"""
    src = dst = md = None
    rest = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--md":
            if i + 1 >= len(argv):
                return None, None, None, "--md 后面要跟 md 路径"
            md = Path(argv[i + 1]).expanduser()
            i += 2
            continue
        if a.startswith("-"):
            return None, None, None, f"不认识的参数：{a}"
        rest.append(a)
        i += 1
    if rest:
        src = Path(rest[0]).expanduser()
    if len(rest) > 1:
        dst = Path(rest[1]).expanduser()
    return src, dst, md, None


def parse_ops_block(md_path):
    """从 md 的「## 运营信息」区块读 - 键：值，返回 dict"""
    if not md_path or not md_path.exists():
        return {}

    text = md_path.read_text(encoding="utf-8")
    m = re.search(r"^##\s*运营信息\s*$([\s\S]*?)(?=^##\s|\Z)", text, re.M)
    if not m:
        return {}

    ops = {}
    for line in m.group(1).splitlines():
        line = line.strip()
        if not line.startswith(("-", "*")):
            continue
        body = line.lstrip("-*").strip()
        if "：" in body:
            k, v = body.split("：", 1)
        elif ":" in body:
            k, v = body.split(":", 1)
        else:
            continue
        ops[k.strip()] = v.strip()
    return ops


def parse_links(spec):
    """把「D20 公积金能贷多少 | 想算清能贷多少，这篇把公式列全了」解析成结构。

    一条互链写一行，多条用 ; 分隔。只记「链哪一篇」和「锚文本」，
    真正的 href 从这里查：微信公众号/数据/合集与互链映射.md
    """
    spec = (spec or "").strip()
    if not spec:
        return []
    out = []
    for chunk in re.split(r"[;；]", spec):
        chunk = chunk.strip()
        if not chunk:
            continue
        ref, _, anchor = chunk.partition("|")
        ref = ref.strip()
        anchor = anchor.strip()
        m = re.match(r"(D\d{2})", ref)
        out.append({"ref": m.group(1) if m else ref, "title": ref, "anchor": anchor})
    return out


def extract_title(html_text, fallback):
    """标题只在 .titlebar 的 #titletext 里。<title> 是排版稿名，不能当公众号标题用。"""
    m = re.search(r'<span[^>]*id="titletext"[^>]*>([\s\S]*?)</span>', html_text)
    if m:
        title = re.sub(r"<[^>]+>", "", m.group(1))
        title = title.replace("&nbsp;", " ").replace("&amp;", "&").strip()
        if title:
            return title, True
    return fallback, False


def body_to_text(html_body):
    text = re.sub(r"<[^>]+>", "\n", html_body)
    for a, b in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"')):
        text = text.replace(a, b)
    for para in text.split("\n"):
        para = para.strip()
        if len(para) >= 20:
            return para
    return ""


def clip_sentence(text, limit):
    """截到 limit 以内，优先断在句末标点，其次断在逗号"""
    if len(text) <= limit:
        return text
    head = text[:limit]
    cut = max((head.rfind(ch) for ch in SENTENCE_END), default=-1)
    if cut >= limit * 0.6:
        return head[: cut + 1]
    cut = head.rfind("，")
    if cut >= limit * 0.6:
        return head[:cut] + "。"
    return head.rstrip("，、；：") + "。"


def resolve_cover(spec, cover_dir):
    """把「封面D21-要自己提-首图/方图.png」解析成 (首图, 方图) 绝对路径"""
    if not spec:
        return None, None

    first = spec.split("/")[0].strip()
    if not first.endswith(".png"):
        first += ".png"
    head = cover_dir / first

    second = None
    if "-首图" in first:
        second = cover_dir / first.replace("-首图", "-方图")
    elif "/" in spec:
        tail = spec.split("/", 1)[1].strip()
        if not tail.endswith(".png"):
            tail += ".png"
        second = cover_dir / tail

    return (str(head.resolve()) if head.exists() else None,
            str(second.resolve()) if second and second.exists() else None)


def main() -> int:
    src, dst, md, err = parse_args(sys.argv[1:])
    if err:
        print(f"[x] {err}")
        print(__doc__)
        return 1
    if not src:
        print(__doc__)
        return 1

    src = src.resolve()
    if not src.exists():
        print(f"[x] 找不到输入文件：{src}")
        return 1

    stem = src.stem.removesuffix("-排版")
    dst = (dst.resolve() if dst else src.with_name(stem + "-投递.html"))

    # md：显式给了就用；没给就按 附件/../文章/<同名>.md 猜
    if md is None:
        guess = src.parent.parent / "文章" / (stem + ".md")
        md = guess if guess.exists() else None
    elif md:
        md = md.resolve()
        if not md.exists():
            print(f"[!] 指定的 md 不存在：{md}，摘要退回正文第一段")
            md = None

    parser = ContentExtractor()
    raw_html = src.read_text(encoding="utf-8")
    parser.feed(raw_html)

    if not parser.started:
        print("[x] 没找到 <div id=\"content\">。确认这份 html 是 gzh-mine 模板产出的。")
        return 2
    if not parser.finished:
        print("[x] #content 的 div 没有闭合，标签配对可能有问题，先跑 check_article.py。")
        return 2

    body = "".join(parser.parts)
    title, title_ok = extract_title(raw_html, parser.doc_title.strip() or stem)

    out = (
        "<!DOCTYPE html>\n<html>\n<head>\n"
        '<meta charset="utf-8">\n'
        f"<title>{title}</title>\n"
        "</head>\n<body>\n"
        '<div id="output">\n'
        f"{body}\n"
        "</div>\n</body>\n</html>\n"
    )
    dst.write_text(out, encoding="utf-8")

    ops = parse_ops_block(md)
    summary = ops.get("摘要", "").strip()
    summary_src = "md 运营信息"
    if not summary:
        summary = clip_sentence(body_to_text(body), SUMMARY_FALLBACK)
        summary_src = "正文第一段（md 没写「摘要：」）"
    if summary and len(summary) > SUMMARY_LIMIT:
        summary = clip_sentence(summary, SUMMARY_LIMIT)
        summary_src += "，已截断"
    if summary:
        summary = summary.replace("\n", " ")

    cover_first, cover_square = resolve_cover(ops.get("封面", ""), src.parent / "封面")
    links = parse_links(ops.get("互链", ""))

    meta = {
        "title": title,
        "summary": summary,
        "summary_source": summary_src,
        "collection": ops.get("合集", ""),
        "content_declaration": ops.get("内容声明", ""),
        "cover_first": cover_first,
        "cover_square": cover_square,
        "related": links,
        "html": str(dst),
        "md": str(md) if md else None,
    }
    meta_path = dst.with_suffix(".json")
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"[ok] 已生成投递件：{dst}")
    print(f"[ok] 正文长度：{len(body)} 字符（原文 {len(raw_html)} 字符）")
    if title_ok:
        print(f"[ok] 标题：{title}")
    else:
        print(f"[!] 没找到 .titlebar 里的 #titletext，用 <title> 兜底：{title} —— 这个不是公众号标题，投递前必须改")
    if summary:
        flag = "" if summary_src == "md 运营信息" else "  ← 注意来源"
        print(f"[ok] 摘要（{len(summary)} 字，来源：{summary_src}）：{summary}{flag}")
    else:
        print("[!] 没拿到摘要。微信会自动截正文前 54 字，通常很难看，建议补「摘要：」")
    if meta["collection"]:
        print(f"[ok] 合集：{meta['collection']}")
    else:
        print("[!] 运营信息里没有「合集：」，后台要手动勾")
    if cover_first:
        print(f"[ok] 封面首图：{cover_first}")
        # 方图不上传，只是 1:1 自检结果；没有就现裁一张
        if cover_square and Path(cover_square).exists():
            print(f"[ok] 1:1 自检图：{cover_square}")
        else:
            print("[·] 方图还没裁，跑 cover_check.py 出 1:1 自检图（不上传）")
    else:
        print("[!] 没解析到封面路径。运营信息里写「封面：封面Dxx-文案-首图/方图.png」")
    if meta["related"]:
        for lk in meta["related"]:
            print(f"[ok] 互链：{lk['ref']}「{lk['anchor'] or '（未写锚文本，用原文标题）'}」")
    else:
        print("[!] 运营信息里没有「互链：」，文末不会挂同合集上一篇（见第十四节）")
    print(f"[ok] 元数据：{meta_path}")

    if parser.img_count:
        print(
            f"[!] 正文里有 {parser.img_count} 个 <img>。html 模式不会上传图片，"
            "粘过去会是空白 —— 先确认这些图是不是微信素材库里已有的外链。"
        )
    else:
        print("[ok] 正文无图片，html 模式可直接粘。")

    print("\n下一步（摘要自动带上）：")
    if summary:
        print(
            "  node wechat-article.ts \\\n"
            f'    --title "{title}" \\\n'
            f'    --html "{dst}" \\\n'
            f'    --summary "{summary}" \\\n'
            "    --submit"
        )
    else:
        print(f'  node wechat-article.ts --title "{title}" --html "{dst}" --submit')
    return 0


if __name__ == "__main__":
    sys.exit(main())
