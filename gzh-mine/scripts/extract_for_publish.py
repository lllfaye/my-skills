#!/usr/bin/env python3
"""
从 gzh-mine 的排版 html 里抽出正文，生成可直接交给 baoyu-post-to-wechat 的文件。

为什么需要这一步：
    排版 html 的结构是  .titlebar + #content + .panel（标题栏和运营信息都在正文外）。
    baoyu 的 --html 模式只认 #output，找不到就退回 document.body —— 那会把标题栏、
    复制按钮、运营信息面板一起粘进公众号正文。

用法：
    python3 scripts/extract_for_publish.py 附件/D08-xxx-排版.html
    python3 scripts/extract_for_publish.py 输入.html 输出.html

默认输出：同目录下 <原名>-投递.html
"""

import sys
from html.parser import HTMLParser
from pathlib import Path

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}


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


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1

    src = Path(sys.argv[1]).expanduser().resolve()
    if not src.exists():
        print(f"[x] 找不到输入文件：{src}")
        return 1

    dst = Path(sys.argv[2]).expanduser().resolve() if len(sys.argv) > 2 else src.with_name(
        src.stem.removesuffix("-排版") + "-投递.html"
    )

    parser = ContentExtractor()
    parser.feed(src.read_text(encoding="utf-8"))

    if not parser.started:
        print("[x] 没找到 <div id=\"content\">。确认这份 html 是 gzh-mine 模板产出的。")
        return 2
    if not parser.finished:
        print("[x] #content 的 div 没有闭合，标签配对可能有问题，先跑 check_article.py。")
        return 2

    body = "".join(parser.parts)
    title = parser.doc_title.strip() or src.stem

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

    print(f"[ok] 已生成投递件：{dst}")
    print(f"[ok] 正文长度：{len(body)} 字符（原文 {len(src.read_text(encoding='utf-8'))} 字符）")
    if parser.img_count:
        print(
            f"[!] 正文里有 {parser.img_count} 个 <img>。html 模式不会上传图片，"
            "粘过去会是空白 —— 先确认这些图是不是微信素材库里已有的外链。"
        )
    else:
        print("[ok] 正文无图片，html 模式可直接粘。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
