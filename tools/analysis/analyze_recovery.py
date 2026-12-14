#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Estimate how many stub-only keys can be recovered from article surface forms."""
import collections
import html
import re
import sys
import unicodedata

sys.stdout.reconfigure(encoding="utf-8")
from mdict_utils.base.readmdict import MDX

BRACKETS = [("【", "】"), ("［", "］"), ("〔", "〕"), ("(", ")"), ("（", "）"),
            ("[", "]"), ("{", "}"), ("〈", "〉"), ("《", "》")]


def norm(s):
    s = unicodedata.normalize("NFKC", s).lower()
    s = re.sub(r"\s+", " ", s).strip()
    return s


def surface_forms(key):
    out = set()
    s = key

    def add(x):
        x = norm(x)
        if x:
            out.add(x)
            out.add(x.replace(" ", "").replace("-", ""))

    add(s)
    # strip POS suffix in square/fullwidth brackets
    add(re.split(r"[\[［]", s, 1)[0])
    # Japanese display key: surface + reading/POS.  Do not do this for Latin
    # multi-word keys ("love affair[noun]" must not become "love").
    if re.search(r"[぀-ヿ㐀-鿿]", s):
        add(s.split(" ", 1)[0])
    # remove bracketed decorations, and extract their contents
    stripped = s
    for a, b in BRACKETS:
        for m in re.finditer(re.escape(a) + r"([^" + re.escape(b) + r"]*)" + re.escape(b), s):
            add(m.group(1))
        stripped = re.sub(re.escape(a) + r"[^" + re.escape(b) + r"]*" + re.escape(b), "", stripped)
    add(stripped)
    out.discard("")
    return out


def latin_variants(form):
    """Conservative English inflection variants for a single-token surface."""
    if not re.fullmatch(r"[a-z][a-z'-]*", form):
        return set()
    out = {form}
    out.add(form + "s")
    out.add(form + "es")
    out.add(form + "ed")
    out.add(form + "d")
    out.add(form + "ing")
    out.add(form + "er")
    out.add(form + "est")
    out.add(form + "ly")
    out.add(form + "'s")
    if form.endswith("e"):
        out.add(form[:-1] + "ing")
        out.add(form[:-1] + "ed")
    if form.endswith("y"):
        out.add(form[:-1] + "ies")
        out.add(form[:-1] + "ied")
        out.add(form[:-1] + "ier")
        out.add(form[:-1] + "iest")
        out.add(form[:-1] + "ily")
    if len(form) > 2 and form[-1] not in "aeiouy" and form[-2] in "aeiou":
        out.add(form + form[-1] + "ed")
        out.add(form + form[-1] + "ing")
    return out


def analyze(path):
    m = MDX(path)
    stub_only = set()
    articles = {}
    for k, v in m.items():
        if v.startswith(b"@@@LINK="):
            continue
        if v.startswith(b"<div data-mk-search-query"):
            stub_only.add(k.decode("utf-8", "replace"))
        elif v.startswith(b'<link rel="stylesheet" href="monokakido-search/shortcut.css"'):
            articles[k.decode("utf-8", "replace")] = True
    exact = collections.defaultdict(set)
    stem = collections.defaultdict(set)
    for key in articles:
        forms = surface_forms(key)
        for f in forms:
            exact[f].add(key)
            for v in latin_variants(f):
                stem[v].add(key)
    one = multi = none = 0
    samples = []
    for q in stub_only:
        n = norm(q)
        c = exact.get(n)
        if not c:
            c = stem.get(n)
        if not c:
            none += 1
            continue
        if len(c) == 1:
            one += 1
        else:
            multi += 1
        if len(samples) < 12 and n in ("love", "loved", "心", "こころ", "10月"):
            samples.append((q, sorted(c)[:6]))
    print(f"=== {path.split('/')[-1]}: articles={len(articles)} stub_only={len(stub_only)}")
    print(f"  recoverable one={one} multi={multi} none={none} "
          f"({(one+multi)/max(1,len(stub_only)):.1%})")
    print("  samples:", samples)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        analyze(p)
