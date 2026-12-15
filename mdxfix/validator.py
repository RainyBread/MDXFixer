#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Structural validation for a converted cross-reader MDX."""
import collections
import html
import os
import re
import sys
import urllib.parse

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from mdict_utils.base.readmdict import MDX

from .links import is_unsafe_entry_target

HREF = re.compile(r'(?<![-\w])href="([^"]+)"')
LINK = re.compile(r"<link\b[^>]*>", re.I)
BAD = ["<script", "data-mk-search-query", "data-mk-search-route",
       "mk-article-search", "data-mk-reader-probe", "data-mk-dynamic-command"]


def _entry_target(href):
    """Return the HTML-unescaped target key of an entry:// href (no fragment)."""
    raw = href[8:].split("#", 1)[0]
    return html.unescape(raw)


def validate(mdx_path):
    m = MDX(mdx_path)
    header = {k.decode(): v.decode("utf-8", "replace") for k, v in m.header.items()}
    keys = collections.Counter()
    records = 0
    aliases = {}
    articles = set()
    problems = collections.Counter()
    hrefs = collections.Counter()
    css_files = collections.Counter()
    for k, v in m.items():
        records += 1
        keys[k] += 1
        if v.startswith(b"@@@LINK="):
            target = v[8:].strip()
            aliases[k] = target
            if not target:
                problems["empty_alias_target"] += 1
            if b"\n" in target or b"\r" in target:
                problems["newline_alias_target"] += 1
        else:
            articles.add(k)
            if v.startswith(b"<div data-mk-search"):
                problems["stub_record"] += 1
            s = v.decode("utf-8", "replace")
            for b in BAD:
                if b in s:
                    problems["forbidden:" + b] += 1
            for h in HREF.findall(s):
                if h.startswith("#"):
                    scheme = "anchor"
                elif h.startswith("/word/"):
                    scheme = "word"
                elif "://" in h:
                    scheme = h.split(":", 1)[0]
                else:
                    scheme = "relative"
                hrefs[scheme] += 1
                if h.startswith("entry://"):
                    raw = h[8:]
                    if raw.startswith("#"):
                        problems["entry_fragment_href"] += 1
                    else:
                        t = _entry_target(h)
                        if not t:
                            problems["empty_entry_href"] += 1
                        elif is_unsafe_entry_target(t):
                            problems["unsafe_entry_href"] += 1
            for tag in LINK.findall(s):
                mm = re.search(r'href="([^"]+)"', tag)
                if mm:
                    css_files[mm.group(1)] += 1
    dups = sum(1 for c in keys.values() if c > 1)
    # Resolve alias chains like converter.resolve_aliases() so a link to
    # another alias is not reported as dangling.
    missing_alias = 0
    alias_chains = 0
    for k, target in aliases.items():
        seen = {k}
        cur = target
        hops = 0
        ok = False
        while True:
            if cur in articles:
                ok = True
                break
            if cur in seen or hops > 32 or cur not in aliases:
                break
            seen.add(cur)
            cur = aliases[cur]
            hops += 1
        if ok:
            if hops > 0:
                alias_chains += 1
        else:
            missing_alias += 1
    missing_href = 0
    missing_href_counts = collections.Counter()
    missing_word_href = 0
    word_hrefs = 0
    mk_link_hrefs = 0
    # second pass for href targets (needs full key set)
    keyset = {k.decode("utf-8", "replace") for k in keys}
    for k, v in m.items():
        if v.startswith(b"@@@LINK="):
            continue
        s = v.decode("utf-8", "replace")
        for h in HREF.findall(s):
            if h.startswith("entry://"):
                raw = h[8:]
                if raw.startswith("#"):
                    continue  # same-page fragment, not a dictionary key target
                t = _entry_target(h)
                if t.startswith("mk-link-"):
                    mk_link_hrefs += 1
                if t not in keyset:
                    missing_href += 1
                    missing_href_counts[t] += 1
            elif h.startswith("/word/"):
                word_hrefs += 1
                t = urllib.parse.unquote(html.unescape(h[6:]))
                if t not in keyset:
                    missing_word_href += 1
    d = os.path.dirname(mdx_path)
    out = {
        "mdx": mdx_path,
        "file_mb": round(os.path.getsize(mdx_path) / 1e6, 1),
        "title": header.get("Title", ""),
        "encoding": header.get("Encoding", ""),
        "stylesheet_header": header.get("StyleSheet", ""),
        "records": records,
        "unique_keys": len(keys),
        "duplicate_keys": dups,
        "articles": len(articles),
        "aliases": len(aliases),
        "alias_chains_resolved": alias_chains,
        "missing_alias_targets": missing_alias,
        "missing_entry_hrefs": missing_href,
        "missing_entry_href_counts": dict(sorted(missing_href_counts.items())),
        "entry_hrefs": hrefs.get("entry", 0),
        "entry_fragment_hrefs": problems.get("entry_fragment_href", 0),
        "word_hrefs": word_hrefs,
        "missing_word_hrefs": missing_word_href,
        "mk_link_hrefs": mk_link_hrefs,
        "unsafe_entry_hrefs": problems.get("unsafe_entry_href", 0),
        "href_schemes": dict(hrefs),
        "stylesheet_links": dict(css_files),
        "problems": dict(problems),
    }
    # referenced external files
    missing_files = []
    for rel in css_files:
        if rel.startswith("http") or rel.startswith("data:"):
            continue
        if not os.path.exists(os.path.join(d, rel)):
            missing_files.append(rel)
    out["missing_external_files"] = missing_files
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    for p in argv:
        r = validate(p)
        print("=" * 70)
        for k, v in r.items():
            print(f"{k}: {v}")


if __name__ == "__main__":
    main()
