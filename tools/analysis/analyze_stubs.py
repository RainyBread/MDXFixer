#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Measure how many stub-only keys can be recovered from article headwords/aliases."""
import collections
import html
import re
import sys
import unicodedata

sys.stdout.reconfigure(encoding="utf-8")
from mdict_utils.base.readmdict import MDX

TAG = re.compile(r"<[^>]+>")


def clean_text(s):
    s = TAG.sub("", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def norm(s):
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("【", "").replace("】", "")
    return re.sub(r"\s+", " ", s).strip()


def analyze(path):
    m = MDX(path)
    entries = collections.defaultdict(list)
    for k, v in m.items():
        entries[k].append(v)
    def kind(v):
        if v.startswith(b"@@@LINK="):
            return "link"
        if v.startswith(b'<link rel="stylesheet" href="monokakido-search/shortcut.css"'):
            return "article"
        if v.startswith(b"<div data-mk-search-query"):
            return "stubq"
        if v.startswith(b"<div data-mk-search-route"):
            return "stubr"
        return "other"

    stub_only = []
    articles = {}
    aliases = {}
    for k, vs in entries.items():
        kinds = {kind(v) for v in vs}
        if kinds <= {"stubq", "stubr"}:
            stub_only.append(k)
        for v in vs:
            if kind(v) == "article" and k not in articles:
                articles[k] = v
            elif kind(v) == "link" and k not in aliases:
                aliases[k] = v[8:].strip()

    forms = collections.defaultdict(set)  # normalized surface -> article keys
    headword_count = 0
    for k, v in articles.items():
        s = v.decode("utf-8", "replace")
        for m2 in re.finditer(
            r'data-monokakido-tag="headword"[^>]*>(.*?)</span>', s, re.S
        ):
            t = clean_text(m2.group(1))
            for cand in {t, norm(t), t.strip("【】")}:
                if cand:
                    forms[norm(cand)].add(k)
                    headword_count += 1
        # key-derived forms
        kt = k.decode("utf-8", "replace")
        base = kt.split(" ", 1)[0]
        for cand in {kt, base, norm(base)}:
            if cand:
                forms[norm(cand)].add(k)
    alias_keys = set(aliases)
    matched = 0
    matched_samples = []
    unmatched = []
    for k in stub_only:
        kt = k.decode("utf-8", "replace")
        n = norm(kt)
        if k in alias_keys or n in forms:
            matched += 1
            if len(matched_samples) < 20:
                matched_samples.append((kt, bool(k in aliases), n in forms))
        elif len(unmatched) < 30:
            unmatched.append(kt)
    print(f"=== {path.split('/')[-1]}")
    print(f"unique keys {len(entries)} articles {len(articles)} aliases {len(aliases)} "
          f"stub_only {len(stub_only)}")
    print(f"stub-only recoverable by alias/headword: {matched} "
          f"({matched/max(1,len(stub_only)):.1%})")
    print("  matched samples:", matched_samples[:8])
    print("  unmatched samples:", unmatched[:15])


if __name__ == "__main__":
    for p in sys.argv[1:]:
        analyze(p)
