#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Convert a MONOKAKIDO MDX shim into a static, EBWin4-friendly MDX.

The pipeline is selected by a repair mode (see :mod:`mdxfix.modes`):
  * de-duplicate keys, keeping article/link records over JS search stubs;
  * optionally clean scripts, toolbars, templates and shortcut.css links;
  * optionally rewrite entry:// hrefs (including percent-encoded Japanese
    keys) to cross-reader entry:// hrefs, generating safe @@@LINK aliases
    only for target keys that break reader link parsing;
  * optionally recover stub-only search keys as aliases or result pages;
  * write style.css and <stem>.css next to the output MDX.

The source MDX/MDD are never modified.
"""
import argparse
import collections
import hashlib
import html
import os
import re
import shutil
import struct
import sys
import tempfile
import unicodedata
import urllib.parse
import zlib

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from mdict_utils.base.readmdict import MDX
from mdict_utils.writer import MDictWriter

from .links import (MAX_ENTRY_KEY_LEN, escape_href_attr, hash_alias,
                    is_unsafe_entry_target, lookalike_alias)

ART_PREFIX = b'<link rel="stylesheet" href="monokakido-search/shortcut.css"'
STUBQ = b"<div data-mk-search-query"
STUBR = b"<div data-mk-search-route"
LINK_PREFIX = b"@@@LINK="
AUX_MARKER = b"data-mk-dynamic-command"
MULTI_ARTICLE_SEP = b'<hr class="mdxfix-multi-article-sep"/>'

BRACKETS = [("【", "】"), ("［", "］"), ("〔", "〕"), ("(", ")"), ("（", "）"),
            ("[", "]"), ("{", "}"), ("〈", "〉"), ("《", "》")]
CJK_RE = re.compile(r"[぀-ヿ㐀-鿿]")


def norm_key(s):
    # Mirrors the normalisation used by monokakido-search/matcher.js.
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("’", "'").replace("‘", "'")
    s = s.replace("‐", "-").replace("‑", "-")
    s = re.sub(r"[ァ-ヶ]",
               lambda m: chr(ord(m.group(0)) - 0x60), s)
    return re.sub(r"\s+", " ", s).lower().strip()


def compact_key(s):
    return re.sub(r"[\s\-‐‑–—・･]", "", s)


def surface_forms(key):
    out = set()
    s = key

    def add(x):
        x = norm_key(x)
        if x:
            out.add(x)
            out.add(compact_key(x))

    add(s)
    add(re.split(r"[\[［]", s, maxsplit=1)[0])
    if CJK_RE.search(s):
        add(s.split(" ", 1)[0])
    stripped = s
    for a, b in BRACKETS:
        for m in re.finditer(re.escape(a) + r"([^" + re.escape(b) + r"]*)" + re.escape(b), s):
            add(m.group(1))
        stripped = re.sub(re.escape(a) + r"[^" + re.escape(b) + r"]*" + re.escape(b), "", stripped)
    add(stripped)
    out.discard("")
    return out


def latin_variants(form):
    if not re.fullmatch(r"[a-z][a-z'\-]*", form):
        return set()
    out = {form, form + "s", form + "es", form + "ed", form + "d", form + "ing",
           form + "er", form + "est", form + "ly", form + "'s"}
    if form.endswith("e"):
        out.update({form[:-1] + "ing", form[:-1] + "ed"})
    if form.endswith("y"):
        out.update({form[:-1] + "ies", form[:-1] + "ied", form[:-1] + "ier",
                    form[:-1] + "iest", form[:-1] + "ily"})
    if len(form) > 2 and form[-1] not in "aeiouy" and form[-2] in "aeiou":
        out.update({form + form[-1] + "ed", form + form[-1] + "ing"})
    return out

RE_SCRIPT = re.compile(r"<script\b[^>]*>.*?</script\s*>", re.S | re.I)
RE_SCRIPT_SELF = re.compile(r"<script\b[^>]*/\s*>", re.I)
# Only the dynamic search-toolbar stylesheet lives inside the MDD.  The main
# style.css / appendix CSS stay as external <link>s: EBWin4 copies those files
# into its resource cache and applies them.
RE_LINK_TOOLBAR_CSS = re.compile(
    r'<link\b[^>]*href="monokakido-search/shortcut\.css"[^>]*?/?>', re.I
)
RE_TOOLBAR = re.compile(
    r'<div\s+class="[^"]*\bmk-article-search\b[^"]*"[^>]*>.*?</div\s*>',
    re.S | re.I,
)
RE_TEMPLATE = re.compile(r"<template\b[^>]*>.*?</template\s*>", re.S | re.I)
RE_TEMPLATE_SELF = re.compile(r"<template\b[^>]*/\s*>", re.I)
RE_PROBE = re.compile(
    r'<span\s+hidden\s+data-mk-reader-probe[^>]*>.*?</span\s*>', re.S | re.I
)
RE_HREF = re.compile(r'(?<![-\w])href="([^"]*)"')
RE_A_ENTRY = re.compile(
    r'<a\b([^>]*?)href="(entry://[^"]*)"([^>]*)>(.*?)</a\s*>', re.S | re.I
)
# Local CSS references in article HTML (for the no-style.css fallback).
RE_LINK_TAG = re.compile(r"<link\b[^>]*>", re.I | re.S)
RE_ATTR_HREF = re.compile(r'\bhref\s*=\s*["\']([^"\']+)["\']', re.I)
# ``file://images/foo.png`` style resource URLs written by some converters.
RE_FILE_URL_ATTR = re.compile(
    r'(\b(?:src|href|poster|data-src|data-href|data-original|data-full|'
    r'xlink:href)\s*=\s*")(file:(?://)?[^"]*)(")', re.I)
RE_ENG = re.compile(
    r'<span\b[^>]*data-monokakido-tag="eng"[^>]*>(.*?)</span\s*>', re.S | re.I
)
RE_TAG = re.compile(r"<[^>]+>")


def clean_html_text(s):
    return re.sub(r"\s+", " ", html.unescape(RE_TAG.sub("", s))).strip()


def kind(v):
    if v.startswith(LINK_PREFIX):
        return "link"
    if v.startswith(STUBQ):
        return "stubq"
    if v.startswith(STUBR):
        return "stubr"
    if AUX_MARKER in v[:4096]:
        return "aux"
    # MONOKAKIDO articles start with ART_PREFIX, but dictionaries from other
    # sources start with <Contents>, <link ...>, etc.  Treat every non-link,
    # non-stub, non-auxiliary record as an article instead of relying on a
    # fixed prefix.
    return "article"


def normalize_file_url(value):
    """Turn ``file://images/a.png`` into the relative path ``images/a.png``."""
    if not value:
        return value
    v = value.strip()
    m = re.match(r"^file:(?://+)?", v, re.I)
    if not m:
        return v
    rest = v[m.end():]
    rest = rest.replace("\\", "/").lstrip("/")
    return rest


def xml_attr_escape(s):
    return s.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")


class Converter:
    def __init__(self, mdx_path, out_dir, css_extra=(), keep_fonts=True, verbose=True,
                 record_size=512 * 1024, key_size=128 * 1024):
        self.mdx_path = mdx_path
        self.out_dir = out_dir
        self.css_extra = css_extra
        self.keep_fonts = keep_fonts
        self.verbose = verbose
        self.record_size = record_size
        self.key_size = key_size
        self.stats = collections.Counter()
        self.missing_targets = collections.Counter()
        self.extra_files = []
        self.link_alias = {}
        self._link_used = set()
        self.eng_forms = collections.defaultdict(set)
        self.neutralized_targets = collections.Counter()

    def log(self, msg):
        if self.verbose:
            print(msg, flush=True)

    # -- reading / de-duplication ---------------------------------------
    def read(self):
        m = MDX(self.mdx_path)
        self.header = {k.decode("utf-8", "replace"): v.decode("utf-8", "replace")
                       for k, v in m.header.items()}
        by_key = collections.defaultdict(list)
        self.linked_css = []
        seen_css = set()
        for k, v in m.items():
            self.stats["records_in"] += 1
            by_key[k].append(v)
            kd = kind(v)
            if kd == "article":
                self.stats["article_records_in"] += 1
                if b"<link" in v.lower():
                    s = v.decode("utf-8", "replace")
                    for tag in RE_LINK_TAG.findall(s):
                        mm = RE_ATTR_HREF.search(tag)
                        if not mm:
                            continue
                        href = html.unescape(mm.group(1)).split("#", 1)[0]
                        if (href.lower().endswith(".css")
                                and not re.match(r"^[a-z][a-z0-9+.-]*:", href, re.I)):
                            href = href.lstrip("./")
                            if href and href not in seen_css:
                                seen_css.add(href)
                                self.linked_css.append(href)
            elif kd == "link":
                self.stats["link_records_in"] += 1
            elif kd in ("stubq", "stubr"):
                self.stats["stub_records_in"] += 1
            elif kd == "aux":
                self.stats["aux_records_in"] += 1
        self.by_key = by_key
        self.log(f"read {self.stats['records_in']} records, {len(by_key)} keys")

    def choose_records(self):
        """Pick at most one record per key.  article > link > other; stubs dropped."""
        self.records = {}          # key bytes -> value bytes
        self.article_keys = set()
        self.alias_raw = {}        # key bytes -> target str (stripped)
        self.multi_links = {}      # key bytes -> [target str, ...]
        self.stub_keys = set()
        for k, values in self.by_key.items():
            arts = [v for v in values if kind(v) == "article"]
            lnks = [v for v in values if kind(v) == "link"]
            auxes = [v for v in values if kind(v) == "aux"]
            if arts:
                # Keep all article records for a duplicate key: concatenate
                # them with an explicit separator instead of dropping extras.
                if len(arts) == 1:
                    self.records[k] = arts[0]
                else:
                    self.records[k] = MULTI_ARTICLE_SEP.join(arts)
                    self.stats["multi_article_keys"] += 1
                    self.stats["extra_articles_merged"] += len(arts) - 1
                self.article_keys.add(k)
            elif lnks:
                targets = []
                for v in lnks:
                    target = v[len(LINK_PREFIX):].decode("utf-8", "replace").strip()
                    if target.startswith("%"):
                        target = urllib.parse.unquote(target)
                    if target and target not in targets:
                        targets.append(target)
                if len(targets) == 1:
                    self.records[k] = (LINK_PREFIX + targets[0].encode("utf-8"))
                    self.alias_raw[k] = targets[0]
                elif targets:
                    self.multi_links[k] = targets
                    self.stats["multi_link_keys"] += 1
            elif auxes:
                # The advanced-search launcher (data-mk-dynamic-command) is
                # useless without JS.
                self.stats["aux_dropped"] += 1
            else:
                self.stats["stub_keys_dropped"] += 1
                self.stub_keys.add(k.decode("utf-8", "replace"))
        self.log(f"kept {len(self.records)} keys: "
                 f"articles={len(self.article_keys)} aliases={len(self.alias_raw)}")
        self.log(f"stub-only keys={len(self.stub_keys)}")

    def resolve_aliases(self):
        """Resolve alias chains and drop aliases whose target is missing/cyclic."""
        resolved = {}
        missing = []
        total_aliases = len(self.alias_raw)
        self.stats["aliases_in"] = total_aliases
        if not self.article_keys and total_aliases:
            raise RuntimeError(
                "refusing to process: no article records detected but "
                f"{total_aliases} aliases exist; article detection would "
                "delete every alias")
        for k, target in self.alias_raw.items():
            seen = set()
            t = target
            ok = False
            while True:
                tb = t.encode("utf-8")
                if tb in self.article_keys:
                    ok = True
                    break
                if tb not in self.alias_raw or tb in seen or len(seen) > 16:
                    break
                seen.add(tb)
                t = self.alias_raw[tb]
            if ok and t != target:
                self.stats["alias_chains_resolved"] += 1
            if not ok:
                self.stats["alias_missing_target"] += 1
                if len(self.missing_targets) < 50:
                    self.missing_targets[f"alias {k!r} -> {target!r}"] += 1
                missing.append(k)
                continue
            resolved[k] = t
            self.records[k] = (LINK_PREFIX + t.encode("utf-8"))
        if total_aliases and missing:
            ratio = len(missing) / total_aliases
            if len(missing) >= 10 and ratio > 0.5:
                sample = [k.decode("utf-8", "replace") for k in missing[:5]]
                raise RuntimeError(
                    "refusing to drop aliases: "
                    f"{len(missing)}/{total_aliases} ({ratio:.0%}) alias targets "
                    f"are missing (sample: {sample})")
        for k in missing:
            self.records.pop(k, None)
            self.alias_raw.pop(k, None)
        self.alias_raw = resolved
        self.log(f"aliases resolved: {len(resolved)}")

    def resolve_multi_links(self):
        out = {}
        for k, targets in self.multi_links.items():
            final = []
            for t in targets:
                f = self.resolve_target(t)
                if f and f not in final:
                    final.append(f)
            if final:
                out[k] = final
            else:
                self.stats["multi_link_missing"] += 1
        self.multi_links = out
        self.log(f"multi-target link keys: {len(out)}")

    # -- link aliases ----------------------------------------------------
    def link_alias_key(self, article_key):
        """Return a unique, reader-safe alias key for an unsafe target key.

        Readable look-alike aliases (for example ``Adam’s apple``) are
        preferred; keys that are too long still fall back to ``mk-ref-<hash>``.
        """
        if article_key in self.link_alias:
            return self.link_alias[article_key]
        if not hasattr(self, "_link_used"):
            self._link_used = set()
        if not self._link_used:
            self._link_used = (set(getattr(self, "by_key", {}).keys())
                               | set(getattr(self, "records", {}).keys()))
        candidate = None
        base = lookalike_alias(article_key)
        if base and len(base) <= MAX_ENTRY_KEY_LEN:
            candidate = base
            i = 2
            while candidate.encode("utf-8") in self._link_used:
                suffix = f"（{i}）"
                if len(base) + len(suffix) > MAX_ENTRY_KEY_LEN:
                    candidate = None
                    break
                candidate = base + suffix
                i += 1
        if candidate is None or is_unsafe_entry_target(candidate):
            base_hash = hash_alias(article_key)
            candidate = base_hash
            i = 2
            while candidate.encode("utf-8") in self._link_used:
                candidate = f"{base_hash}-{i}"
                i += 1
        self._link_used.add(candidate.encode("utf-8"))
        self.link_alias[article_key] = candidate
        return candidate

    def resolve_target(self, target):
        """Return final article key (str) or None."""
        tb = target.encode("utf-8")
        seen = set()
        while True:
            if tb in self.article_keys:
                return tb.decode("utf-8")
            if tb not in self.alias_raw or tb in seen or len(seen) > 16:
                return None
            seen.add(tb)
            target = self.alias_raw[tb]
            tb = target.encode("utf-8")

    def search_href(self, key):
        """Return a GoldenDict/MDict/EBWin4 compatible ``entry://`` href.

        Safe targets are emitted raw (HTML escaped with named entities only).
        Targets containing reader-hostile characters are redirected through a
        generated ``@@@LINK`` alias key.
        """
        if not key:
            return "#"
        if is_unsafe_entry_target(key):
            alias = self.link_alias_key(key)
            return "entry://" + escape_href_attr(alias)
        return "entry://" + escape_href_attr(key)

    def rewrite_href(self, raw):
        keep = 'href="' + raw + '"'
        text = html.unescape(raw)
        if not text.startswith("entry://"):
            return keep
        rest = text[len("entry://"):]
        if rest.startswith(":monokakido-search"):
            self.stats["href_search_launcher"] += 1
            return keep
        if rest.startswith("#"):
            # Same-page fragment link: ``entry://#index`` -> ``#index``.
            self.stats["href_fragment_rewritten"] += 1
            return 'href="' + escape_href_attr(rest) + '"'
        target = rest.partition("#")[0]
        target = urllib.parse.unquote(target)
        if not target:
            return keep
        final = self.resolve_target(target)
        if final is None:
            self.stats["href_missing"] += 1
            if len(self.missing_targets) < 50:
                self.missing_targets[f"href -> {target!r}"] += 1
            return keep
        self.stats["href_rewritten"] += 1
        if target != final:
            self.stats["href_via_alias"] += 1
        return 'href="' + self.search_href(final) + '"'

    def transform_article(self, s, clean_runtime=True, clean_css=True,
                          fix_links=True):
        if clean_runtime:
            s = RE_SCRIPT.sub("", s)
            s = RE_SCRIPT_SELF.sub("", s)
            s = RE_TOOLBAR.sub("", s)
            s = RE_TEMPLATE.sub("", s)
            s = RE_TEMPLATE_SELF.sub("", s)
            s = RE_PROBE.sub("", s)
        if not self.keep_fonts:
            s = re.sub(r"@font-face\s*\{[^}]*\}", "", s, flags=re.S)
        if clean_css:
            s = RE_LINK_TOOLBAR_CSS.sub("", s)
        if fix_links:
            def rewrite_file_url(m):
                new = normalize_file_url(m.group(2))
                if new == m.group(2):
                    return m.group(0)
                self.stats["file_urls_rewritten"] += 1
                return m.group(1) + new + m.group(3)

            s = RE_FILE_URL_ATTR.sub(rewrite_file_url, s)
            s = RE_HREF.sub(lambda m: self.rewrite_href(m.group(1)), s)
        return s

    def transform(self, clean_runtime=True, clean_css=True, fix_links=True):
        self.link_alias = {}
        self._link_used = set(self.by_key.keys())
        self.eng_forms = collections.defaultdict(set)
        out = {}
        for k, v in self.records.items():
            if kind(v) == "article":
                s = self.transform_article(
                    v.decode("utf-8", "replace"),
                    clean_runtime=clean_runtime,
                    clean_css=clean_css,
                    fix_links=fix_links,
                )
                out[k] = s
                key = k.decode("utf-8", "replace")
                for mm in RE_ENG.finditer(s):
                    t = clean_html_text(mm.group(1))
                    if not t or len(t) > 80 or not re.search(r"[A-Za-z]", t):
                        continue
                    n = norm_key(t)
                    if len(n) >= 2:
                        self.eng_forms[key].add(n)
                        self.eng_forms[key].add(compact_key(n))
            else:
                out[k] = v
        self.stats["eng_surface_articles"] = len(self.eng_forms)
        self.stats["eng_surface_forms"] = sum(len(v) for v in self.eng_forms.values())
        self.records = out
        self.log(f"transformed; link aliases={len(self.link_alias)} "
                 f"hrefs rewritten={self.stats['href_rewritten']} "
                 f"missing={self.stats['href_missing']}")

    def build_recovery_index(self):
        exact = collections.defaultdict(set)
        morph = collections.defaultdict(set)
        for kb in self.article_keys:
            key = kb.decode("utf-8", "replace")
            for form in surface_forms(key):
                exact[form].add(key)
                for v in latin_variants(form):
                    morph[v].add(key)
        for key, forms in self.eng_forms.items():
            for form in forms:
                exact[form].add(key)
                for v in latin_variants(form):
                    morph[v].add(key)
        self.exact_index = exact
        self.morph_index = morph
        self.ngram_index = None

    def _ensure_ngram_index(self):
        if self.ngram_index is not None:
            return
        idx = collections.defaultdict(set)
        norms = {}
        for kb in self.article_keys:
            s = kb.decode("utf-8", "replace")
            ns = norm_key(s)
            norms[kb] = ns
            for g in {ns[i:i + 2] for i in range(len(ns) - 1)}:
                idx[g].add(kb)
        self.ngram_index = idx
        self.norm_by_key = norms

    def recovery_candidates(self, q, allow_substring=True):
        """Article keys matching a query, by surface form then substring."""
        n = norm_key(q)
        if not n:
            return []
        cands = self.exact_index.get(n) or self.morph_index.get(n)
        if not cands:
            # Query-side loose matching: source links such as entry://육십-갑자
            # refer to the key 육십갑자.  surface_forms() already indexes the
            # compact form of article keys.
            compact = compact_key(n)
            if compact and compact != n:
                cands = (self.exact_index.get(compact)
                         or self.morph_index.get(compact))
        if cands:
            return sorted(cands, key=lambda x: (len(x), x))[:50]
        if (not allow_substring or len(n) < 2 or q == "@"
                or q.startswith("MONOKAKIDO:")):
            return []
        self._ensure_ngram_index()
        best = None
        for i in range(len(n) - 1):
            post = self.ngram_index.get(n[i:i + 2])
            if post is None:
                return []
            if best is None or len(post) < len(best):
                best = post
        found = [kb.decode("utf-8", "replace") for kb in best
                 if n in self.norm_by_key[kb]]
        return sorted(found, key=lambda x: (len(x), x))[:50]

    def recover_stubs(self):
        """Map pure search-stub keys back to article(s) using surface forms.

        One candidate -> tiny @@@LINK record.
        Several candidates -> a static result-list page.
        No candidate -> key is dropped (it was search-index noise).
        """
        self.build_recovery_index()
        one = page = 0
        for q in self.stub_keys:
            if not q or len(q) > 240:
                continue
            cands = self.recovery_candidates(q, allow_substring=False)
            if not cands:
                continue
            if len(cands) == 1:
                kb = q.encode("utf-8")
                if kb not in self.records:
                    self.records[kb] = LINK_PREFIX + cands[0].encode("utf-8")
                    one += 1
                continue
            kb = q.encode("utf-8")
            if kb in self.records:
                continue
            self.records[kb] = self.result_page(q, cands)
            page += 1
        self.stats["stub_recovered_alias"] = one
        self.stats["stub_recovered_page"] = page
        self.log(f"stub recovery: aliases={one} result_pages={page} "
                 f"unmatched={len(self.stub_keys) - one - page}")

    def result_key(self, query, cands):
        if not hasattr(self, "_result_keys"):
            self._result_keys = {}
            self._result_pages = {}
        rk = self._result_keys.get(query)
        if rk:
            return rk
        h = hashlib.blake2b(("result:" + query).encode("utf-8"),
                            digest_size=8).hexdigest()
        rk = f"mk-result-{h}"
        i = 2
        while rk.encode("utf-8") in self.records:
            rk = f"mk-result-{h}-{i}"
            i += 1
        self.records[rk.encode("utf-8")] = self.result_page(query, cands)
        self._result_keys[query] = rk
        self._result_pages[query] = cands
        return rk

    def page_key_for(self, query, cands):
        """Prefer a page record under the original query key."""
        qb = query.encode("utf-8")
        if qb not in self.records and query and len(query) <= 256:
            self.records[qb] = self.result_page(query, cands)
            return query
        rec = self.records.get(qb)
        if isinstance(rec, str) and not rec.startswith(LINK_PREFIX):
            return query
        return self.result_key(query, cands)

    def resolve_leftover_hrefs(self):
        """Give every remaining entry:// link a working target.

        Resolvable targets become standard ``entry://`` links; search-like
        targets become a local result page; anything else is turned into a
        plain span so it cannot produce a blank lookup.
        """
        if not hasattr(self, "exact_index"):
            self.build_recovery_index()

        alias = page = neutral = 0

        def span_of(pre, post, inner):
            attrs = re.sub(r"\s+", " ", pre + post)
            if attrs and not attrs.startswith(" "):
                attrs = " " + attrs
            return "<span" + attrs + ">" + inner + "</span>"

        def repl(m):
            nonlocal alias, page, neutral
            pre, raw, post, inner = m.groups()
            text = html.unescape(raw)
            if not text.startswith("entry://"):
                return m.group(0)
            rest = text[len("entry://"):]
            if rest.startswith("#"):
                self.stats["href_fragment_rewritten"] += 1
                return ('<a' + pre + 'href="' + escape_href_attr(rest) + '"' + post
                        + '>' + inner + '</a>')
            target = rest.partition("#")[0]
            target = urllib.parse.unquote(target)
            if (not target or target == "@" or target.startswith("MONOKAKIDO:")
                    or target.startswith(":monokakido-search")):
                neutral += 1
                return span_of(pre, post, inner)
            final = self.resolve_target(target)
            tb = target.encode("utf-8")
            if final is None and tb in self.records:
                rec = self.records[tb]
                if isinstance(rec, bytes) and rec.startswith(LINK_PREFIX):
                    t2 = rec[len(LINK_PREFIX):].decode("utf-8", "replace").strip()
                    final = self.resolve_target(t2) or t2
                else:
                    final = target
            elif final is None and tb in self.multi_links:
                final = target
            if final is not None:
                new = self.search_href(final)
                alias += 1
                return ('<a' + pre + 'href="' + new + '"' + post + '>'
                        + inner + '</a>')
            cands = self.recovery_candidates(target)
            if len(cands) == 1:
                new = self.search_href(cands[0])
                alias += 1
                return ('<a' + pre + 'href="' + new + '"' + post + '>'
                        + inner + '</a>')
            if cands:
                new = self.search_href(self.page_key_for(target, cands))
                page += 1
                return ('<a' + pre + 'href="' + new + '"' + post + '>'
                        + inner + '</a>')
            neutral += 1
            self.neutralized_targets[target] += 1
            return span_of(pre, post, inner)

        for k, v in list(self.records.items()):
            if not isinstance(v, str):
                continue
            if "entry://" not in v:
                continue
            self.records[k] = RE_A_ENTRY.sub(repl, v).encode("utf-8")
        self.stats["href_leftover_alias"] = alias
        self.stats["href_leftover_page"] = page
        self.stats["href_leftover_neutralized"] = neutral
        self.log(f"leftover hrefs: aliases={alias} pages={page} "
                 f"neutralized={neutral}")

    def result_page(self, query, targets):
        self._used_result_lists_css = True
        esc = html.escape
        rows = []
        for t in targets:
            rows.append(
                f'<li><a href="{self.search_href(t)}">{esc(t)}</a></li>'
            )
        return (
            '<link rel="stylesheet" type="text/css" href="style.css"/>'
            '<link rel="stylesheet" type="text/css" href="search-result-lists.css"/>'
            '<div class="monokakido mk-static-results">'
            '<div class="mk-search-results" lang="ja">'
            f'<h2><span class="mk-search-results-title">{esc(query)}</span>'
            f'<span class="mk-search-results-count">{len(rows)}</span></h2>'
            f'<ul>{"".join(rows)}</ul></div></div>'
        )

    def add_multi_link_pages(self):
        for kb, targets in self.multi_links.items():
            if kb in self.records:
                continue
            self.records[kb] = self.result_page(
                kb.decode("utf-8", "replace"), targets
            )
        self.stats["multi_link_pages"] = len(self.multi_links)

    def add_link_aliases(self):
        for article_key, alias in self.link_alias.items():
            self.records[alias.encode("utf-8")] = (
                LINK_PREFIX + article_key.encode("utf-8")
            )
        self.stats["link_alias_records"] = len(self.link_alias)

    # -- CSS / header ----------------------------------------------------
    def _read_css(self, path):
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return ""

    def build_css(self):
        src_dir = os.path.dirname(self.mdx_path)
        stem = os.path.splitext(os.path.basename(self.mdx_path))[0]
        seen = set()
        parts = []
        fallback_used = False

        def add_css(path):
            real = os.path.normcase(os.path.abspath(path))
            if real in seen or not os.path.exists(path):
                return ""
            seen.add(real)
            text = self._read_css(path)
            parts.append(text)
            return text

        main = os.path.join(src_dir, "style.css")
        if os.path.exists(main):
            self.main_css = add_css(main)
        else:
            self.main_css = ""
            self.log("WARNING: style.css not found; using source CSS fallback")
            # Fall back to <stem>.css, linked CSS files, or any source CSS
            # instead of writing an empty <stem>.css over the dictionary style.
            stem_css = os.path.join(src_dir, stem + ".css")
            fallback_texts = []
            if os.path.exists(stem_css):
                fallback_texts.append(add_css(stem_css))
                fallback_used = True
            for name in getattr(self, "linked_css", []):
                path = os.path.join(src_dir, name)
                if os.path.exists(path):
                    t = add_css(path)
                    if t:
                        fallback_texts.append(t)
                    fallback_used = True
            if not fallback_used:
                try:
                    css_names = sorted(
                        n for n in os.listdir(src_dir)
                        if n.lower().endswith(".css")
                        and os.path.isfile(os.path.join(src_dir, n)))
                except OSError:
                    css_names = []
                for name in css_names:
                    t = add_css(os.path.join(src_dir, name))
                    if t:
                        fallback_texts.append(t)
                    fallback_used = True
            if fallback_texts:
                self.main_css = "\n".join(fallback_texts)

        # If the source has both style.css and <stem>.css, preserve the latter
        # content too because link_resources() rewrites <stem>.css.
        stem_css = os.path.join(src_dir, stem + ".css")
        if os.path.exists(stem_css):
            add_css(stem_css)
        for name in self.css_extra:
            if os.path.exists(os.path.join(src_dir, name)):
                add_css(os.path.join(src_dir, name))
            else:
                self.log(f"WARNING: css_extra not found: {name}")
        css = "\n".join(parts)
        if not self.keep_fonts:
            css = re.sub(r"@font-face\s*\{[^}]*\}", "", css, flags=re.S)
            self.main_css = re.sub(r"@font-face\s*\{[^}]*\}", "",
                                   self.main_css, flags=re.S)
        self.css = css
        self.log(f"css {len(css.encode('utf-8'))} bytes")

    def write_mdx(self):
        stem = os.path.splitext(os.path.basename(self.mdx_path))[0]
        target = os.path.join(self.out_dir, stem + ".mdx")
        tmpdir = tempfile.mkdtemp(prefix="mkfix-")
        blob_path = os.path.join(tmpdir, "records.bin")
        items = []
        with open(blob_path, "wb") as f:
            for k, v in self.records.items():
                vb = v.encode("utf-8") if isinstance(v, str) else v
                pos = f.tell()
                f.write(vb)
                f.write(b"\0")
                items.append({"key": k.decode("utf-8"), "pos": pos,
                              "path": blob_path, "size": len(vb) + 1})
        writer = MDictWriter(
            items,
            title=self.header.get("Title", stem),
            description=self.header.get("Description", ""),
            encoding="UTF-8",
            version="2.0",
            key_size=self.key_size,
            record_size=self.record_size,
        )
        with open(target, "wb") as f:
            writer.write(f)
        shutil.rmtree(tmpdir, ignore_errors=True)
        # NOTE: the MDict StyleSheet header is a compact-HTML style table
        # (3 lines per entry), not a CSS slot.  Do not put CSS there.
        self.log(f"wrote {target} ({os.path.getsize(target)/1e6:.1f} MB)")
        return target

    def patch_header(self, path, css):
        with open(path, "rb") as f:
            n = struct.unpack(">I", f.read(4))[0]
            header = f.read(n).decode("utf-16-le")
            f.read(4)
            tail = f.read()
        escaped = xml_attr_escape(css)
        if 'StyleSheet="' not in header:
            raise RuntimeError("no StyleSheet field in header")
        new_header = re.sub(r'StyleSheet="[^"]*"',
                            lambda m: 'StyleSheet="' + escaped + '"',
                            header, count=1)
        hb = new_header.encode("utf-16-le")
        with open(path, "wb") as f:
            f.write(struct.pack(">I", len(hb)))
            f.write(hb)
            f.write(struct.pack("<I", zlib.adler32(hb) & 0xFFFFFFFF))
            f.write(tail)
        self.log(f"header stylesheet patched ({len(hb)/1e6:.2f} MB header)")

    # -- companion files -------------------------------------------------
    def link_resources(self):
        stem = os.path.splitext(os.path.basename(self.mdx_path))[0]
        src_dir = os.path.dirname(self.mdx_path)
        os.makedirs(self.out_dir, exist_ok=True)
        from .mdd import needs_header_normalize, repack_mdd

        src_style = os.path.join(src_dir, "style.css")
        src_stem_css = os.path.join(src_dir, stem + ".css")
        for name in sorted(os.listdir(src_dir)):
            lower = name.lower()
            src = os.path.join(src_dir, name)
            dst = os.path.join(self.out_dir, name)
            if os.path.exists(dst):
                continue
            if lower.endswith(".mdd") and name.startswith(stem):
                if needs_header_normalize(src):
                    repack_mdd(src, dst, lambda _key: False, force=True)
                    self.stats["mdd_headers_normalized"] += 1
                    self.extra_files.append(name)
                    continue
                try:
                    os.link(src, dst)
                except OSError:
                    shutil.copy2(src, dst)
                self.extra_files.append(name)
                continue
            if lower.endswith((".png", ".ini", ".css")) and (
                name.startswith(stem) or name == "settings.ini" or lower.endswith(".css")
            ):
                if name in ("style.css", stem + ".css"):
                    continue  # written below
                try:
                    os.link(src, dst)
                except OSError:
                    shutil.copy2(src, dst)
                self.extra_files.append(name)
        # Never overwrite a non-empty source CSS file with empty output.
        if (os.path.exists(src_style) and os.path.getsize(src_style) > 0
                and not self.main_css.strip()):
            raise RuntimeError(
                f"refusing to overwrite non-empty {src_style} with empty CSS")
        if (os.path.exists(src_stem_css) and os.path.getsize(src_stem_css) > 0
                and not self.css.strip()):
            raise RuntimeError(
                f"refusing to overwrite non-empty {src_stem_css} with empty CSS")
        if self.main_css or os.path.exists(src_style):
            with open(os.path.join(self.out_dir, "style.css"), "w",
                      encoding="utf-8") as f:
                f.write(self.main_css)
        if self.css or os.path.exists(src_stem_css):
            with open(os.path.join(self.out_dir, stem + ".css"), "w",
                      encoding="utf-8") as f:
                f.write(self.css)
        lists_css = os.path.join(self.out_dir, "search-result-lists.css")
        if getattr(self, "_used_result_lists_css", False) and not os.path.exists(lists_css):
            # Generated result pages reference this stylesheet; provide a
            # minimal fallback when the source dictionary does not ship one.
            with open(lists_css, "w", encoding="utf-8") as f:
                f.write(
                    ".mk-search-results{font-family:sans-serif;line-height:1.6}"
                    ".mk-search-results-title{font-weight:bold}"
                    ".mk-search-results-count{margin-left:.5em;color:#666}"
                    ".mk-search-results ul{margin:.5em 0 0 1.2em;padding:0}"
                    ".mk-search-results li{margin:.2em 0}\n")

    def run(self, mode="full"):
        if isinstance(mode, str):
            try:
                from .modes import get_mode
            except ImportError:  # direct script execution
                from modes import get_mode
            mode = get_mode(mode)
        if not mode.write:
            raise ValueError("mode %r does not write; use audit_mdx()" % mode.key)
        self.read()
        self.choose_records()
        self.resolve_aliases()
        self.resolve_multi_links()
        if mode.transform:
            self.transform(
                clean_runtime=mode.clean_runtime,
                clean_css=mode.clean_css,
                fix_links=mode.fix_links,
            )
        if mode.recover_stubs:
            self.recover_stubs()
        if mode.fix_links:
            self.resolve_leftover_hrefs()
        self.add_multi_link_pages()
        self.add_link_aliases()
        self.build_css()
        os.makedirs(self.out_dir, exist_ok=True)
        mdx = self.write_mdx()
        self.link_resources()
        self.stats["mode"] = mode.key
        self.report()
        return mdx

    def report(self):
        print("\n=== report:", os.path.basename(self.mdx_path))
        for k in sorted(self.stats):
            print(f"  {k}: {self.stats[k]}")
        if self.missing_targets:
            print("  missing targets (first 20):")
            for k, v in list(self.missing_targets.items())[:20]:
                print("   ", k)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mdx")
    ap.add_argument("out_dir")
    ap.add_argument("--mode", default="full",
                    choices=["full", "index", "blank", "links", "css"])
    ap.add_argument("--css-extra", nargs="*", default=[
        "monokakido-appendix-index.css",
    ])
    ap.add_argument("--strip-fonts", action="store_true")
    args = ap.parse_args()
    c = Converter(args.mdx, args.out_dir,
                  css_extra=args.css_extra, keep_fonts=not args.strip_fonts)
    c.run(args.mode)


if __name__ == "__main__":
    main()
