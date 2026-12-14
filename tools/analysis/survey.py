#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Survey every MDX in the tree: entry types, duplicate keys, links, resources."""
import collections
import csv
import html
import os
import re
import sys
import time
import urllib.parse

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from mdict_utils.base.readmdict import MDX

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "survey.csv")

ART_PREFIX = b'<link rel="stylesheet" href="monokakido-search/shortcut.css"'
STUBQ = b"<div data-mk-search-query"
STUBR = b"<div data-mk-search-route"
HREF = re.compile(r'href="([^"]+)"')
IMG = re.compile(r'<img\b[^>]*?\bsrc="([^"]+)"', re.I)


def kind(v):
    if v.startswith(b"@@@LINK="):
        return "link"
    if v.startswith(ART_PREFIX):
        return "article"
    if v.startswith(STUBQ):
        return "stubq"
    if v.startswith(STUBR):
        return "stubr"
    return "other"


def survey(path):
    t0 = time.time()
    m = MDX(path)
    header = {k.decode("utf-8", "replace"): v.decode("utf-8", "replace")
              for k, v in m.header.items()}
    by_key = {}
    key_counts = collections.Counter()
    counts = collections.Counter()
    links = set()
    hrefs = 0
    css_links = 0
    imgs = 0
    data_imgs = 0
    records = 0
    for k, v in m.items():
        records += 1
        t = kind(v)
        counts[t] += 1
        key_counts[k] += 1
        by_key[k] = by_key.get(k, 0) | {"article": 1, "link": 2, "stubq": 4,
                                         "stubr": 8, "other": 16}[t]
        if t == "link":
            links.add(v[8:].strip())
        elif t == "article":
            s = v.decode("utf-8", "replace")
            css_links += s.count("<link")
            for u in IMG.findall(s):
                imgs += 1
                if u.startswith("data:"):
                    data_imgs += 1
            for u in HREF.findall(s):
                if u.startswith("entry://"):
                    hrefs += 1
    article_keys = {k for k, bits in by_key.items() if bits & 1}
    stub_only = sum(1 for bits in by_key.values() if bits & ~(4 | 8) == 0)
    mixed = sum(1 for bits in by_key.values() if bits & (bits - 1))
    dup_keys = sum(1 for c in key_counts.values() if c > 1)
    resolved = sum(1 for t in links if t in article_keys)
    d = os.path.dirname(path)
    stem = os.path.splitext(os.path.basename(path))[0]
    css = os.path.join(d, "style.css")
    parts = sorted(f for f in os.listdir(d) if f.lower().endswith(".mdd"))
    return {
        "relpath": os.path.relpath(path, ROOT),
        "title": header.get("Title", ""),
        "mdx_bytes": os.path.getsize(path),
        "records": records,
        "unique_keys": len(by_key),
        "articles": counts["article"],
        "article_keys": len(article_keys),
        "stubq": counts["stubq"],
        "stubr": counts["stubr"],
        "links": counts["link"],
        "other": counts["other"],
        "stub_only_keys": stub_only,
        "mixed_type_keys": mixed,
        "dup_keys": dup_keys,
        "link_targets": len(links),
        "link_targets_article": resolved,
        "link_targets_missing": len(links) - resolved,
        "entry_hrefs": hrefs,
        "css_links": css_links,
        "imgs": imgs,
        "data_imgs": data_imgs,
        "style_css_bytes": os.path.getsize(css) if os.path.exists(css) else 0,
        "mdd_parts": len(parts),
        "mdd_names": ",".join(parts),
        "seconds": round(time.time() - t0, 1),
    }


def main():
    paths = []
    for root, dirs, files in os.walk(ROOT):
        if os.path.basename(root) == "_fixtools":
            dirs[:] = []
            continue
        for f in files:
            if f.lower().endswith(".mdx"):
                paths.append(os.path.join(root, f))
    paths.sort()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fieldnames = list(survey(paths[0]).keys())
    with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for i, p in enumerate(paths, 1):
            try:
                row = survey(p)
            except Exception as e:
                row = {"relpath": os.path.relpath(p, ROOT), "title": f"ERROR: {e}"}
            for k in fieldnames:
                row.setdefault(k, "")
            w.writerow(row)
            f.flush()
            print(f"[{i}/{len(paths)}] {os.path.relpath(p, ROOT)} "
                  f"art={row.get('articles')} stub_only={row.get('stub_only_keys')} "
                  f"{row.get('seconds')}s", flush=True)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
