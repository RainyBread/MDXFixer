#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Collect before/after statistics for the pilot dictionaries and write a report."""
import collections
import csv
import html
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from mdict_utils.base.readmdict import MDX

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _paths import FIXED_PILOT, MOOPOINT

ROOT = MOOPOINT
PILOTS = [
    ("OKG11.J", "Japanese dictionaries/Kogo/OKG11.J/OKG11.J.mdx"),
    ("OALD10.E", "English dictionaries/Oxford University Press/OALD10.E/OALD10.E.mdx"),
    ("CRJE.JE", "English-Japanese and Japanese-English dictionaries/English-Japanese and Japanese-English/CRJE.JE/CRJE.JE.mdx"),
    ("NHKACCENT.J", "Japanese dictionaries/Pronunciation/NHKACCENT.J/NHKACCENT.J.mdx"),
    ("CJ3.CNJ", "Other dictionaries for Japanese/Chinese-Japanese dictionary/CJ3.CNJ/CJ3.CNJ.mdx"),
]
OUT_ROOT = FIXED_PILOT


def stats(path, fixed=False):
    m = MDX(path)
    header = {k.decode(): v.decode("utf-8", "replace") for k, v in m.header.items()}
    records = 0
    keys = collections.Counter()
    art = alias = stubq = stubr = 0
    for k, v in m.items():
        records += 1
        keys[k] += 1
        if v.startswith(b"@@@LINK="):
            alias += 1
        elif fixed:
            art += 1
        elif v.startswith(b'<link rel="stylesheet" href="monokakido-search/shortcut.css"'):
            art += 1
        elif v.startswith(b"<div data-mk-search-query"):
            stubq += 1
        elif v.startswith(b"<div data-mk-search-route"):
            stubr += 1
    return {
        "title": header.get("Title", ""),
        "file_mb": round(os.path.getsize(path) / 1e6, 1),
        "records": records,
        "unique_keys": len(keys),
        "duplicates": sum(1 for c in keys.values() if c > 1),
        "articles": art,
        "aliases": alias,
        "stub_query": stubq,
        "stub_route": stubr,
    }


def main():
    rows = []
    for stem, rel in PILOTS:
        src = os.path.join(ROOT, rel)
        dst = os.path.join(OUT_ROOT, stem, stem + ".mdx")
        a = stats(src)
        b = stats(dst, fixed=True)
        css = os.path.join(os.path.dirname(dst), "style.css")
        row = collections.OrderedDict()
        row["dictionary"] = stem
        row["title"] = a["title"]
        row["source_mb"] = a["file_mb"]
        row["fixed_mb"] = b["file_mb"]
        row["source_records"] = a["records"]
        row["fixed_records"] = b["records"]
        row["stub_records_removed"] = a["stub_query"] + a["stub_route"]
        row["source_articles"] = a["articles"]
        row["fixed_articles_incl_result_pages"] = b["articles"]
        row["result_pages_and_recovered"] = b["articles"] - a["articles"]
        row["source_aliases"] = a["aliases"]
        row["fixed_aliases"] = b["aliases"]
        row["duplicate_keys"] = b["duplicates"]
        row["css_bytes"] = os.path.getsize(css) if os.path.exists(css) else 0
        rows.append(row)
    with open(os.path.join(OUT_ROOT, "pilot_stats.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
