#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Write _fixed_all/BRIEF_RAW.txt: one line per dictionary (name:introduction).

The introduction is taken from the dictionary's own MDX "Description" header
(the About page), stripped of HTML, appendix listings and exporter footers.
"""
import csv
import html
import os
import re
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _paths import FIXED_ALL

OUT = FIXED_ALL
CJK = re.compile(r"[぀-ヿ㐀-鿿]")
CUT_PATTERNS = [
    r"\s+Appendices?\b",
    r"\s+付録\s",
    r"\s+附录\s",
    r"\s+Index\b",
    r"\s+インデックス\b",
]


def read_header(path):
    with open(path, "rb") as f:
        n = struct.unpack(">I", f.read(4))[0]
        data = f.read(n)
    text = data.decode("utf-16-le", "replace")
    return dict(re.findall(r'(\w+)="(.*?)"', text, re.S))


def clean_description(value):
    d = html.unescape(html.unescape(value or ""))
    d = re.sub(r"<(script|style)\b.*?</\1>", " ", d, flags=re.S | re.I)
    d = re.sub(r"<[^>]+>", " ", d)
    d = re.sub(r"\s+", " ", d).strip()
    cut = None
    for pat in CUT_PATTERNS:
        m = re.search(pat, d)
        if m and m.start() > 25 and (cut is None or m.start() < cut):
            cut = m.start()
    if cut:
        d = d[:cut]
    d = re.split(r"\s+Copyright\b", d)[0]
    d = re.sub(r"\s*All pages\s+Exported from.*$", "", d, flags=re.I)
    return d.strip(" .;:、，")


def intro(name, header, stats):
    title = html.unescape(header.get("Title", name)).strip()
    s = clean_description(header.get("Description", ""))
    for _ in range(3):
        hit = next((p for p in (title, name) if p and s.lower().startswith(p.lower())), None)
        if not hit:
            break
        s = s[len(hit):].lstrip(" .;:、，")
    if not s:
        s = (f"收录正文 {stats.get('fixed_articles', '?')} 条、"
             f"别名 {stats.get('fixed_aliases', '?')} 条")
    if len(s) > 220:
        cut = max(s.rfind(ch, 0, 220) for ch in "。．.!！?？")
        s = s[:cut + 1] if cut > 60 else s[:220].rstrip() + "…"
    if s and s[-1] not in "。．.!！?？":
        s += "。" if CJK.search(s) else "."
    return s


def main():
    stats = {}
    path = os.path.join(OUT, "report_renamed.csv")
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            stats = {r["stem"]: r for r in csv.DictReader(f)}
    names = sorted(d for d in os.listdir(OUT)
                   if os.path.isdir(os.path.join(OUT, d)) and not d.startswith("_"))
    lines = []
    for name in names:
        mdx = os.path.join(OUT, name, name + ".mdx")
        if not os.path.exists(mdx):
            continue
        h = read_header(mdx)
        lines.append(f"{name}:{intro(name, h, stats.get(name, {}))}")
    text = ["# 词典概要（109 本，均通过 EBWin4 打开验证）", ""]
    text.extend(lines)
    text.append("")
    target = os.path.join(OUT, "BRIEF_RAW.txt")
    with open(target, "w", encoding="utf-8") as f:
        f.write("\n".join(text))
    print(f"wrote {len(lines)} entries to {target}")


if __name__ == "__main__":
    main()
