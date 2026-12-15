"""Structural validation plus MDD resource-reference auditing."""
import collections
import html
import os
import re
import urllib.parse

from mdict_utils.base.readmdict import MDX, MDD

from .mdd import (is_js_key, is_standard_encrypted, list_mdd_parts,
                  read_mdd_header_attrs)
from .validator import validate

RE_ATTR = re.compile(
    r'\b(?:src|href|poster|data-src|data-href|data-original|data-full|'
    r'xlink:href)\s*=\s*"([^"]*)"', re.I)
RE_CSS_URL = re.compile(r'url\(\s*["\']?([^"\')]+)["\']?\s*\)', re.I)
RE_MDD_PART = re.compile(r"^(?P<stem>.+?)(?:\.(?P<part>\d+))?\.mdd$", re.I)
SKIP_SCHEMES = ("entry:", "data:", "http:", "https:", "mailto:", "tel:",
                "javascript:", "about:", "blob:", "#")


def load_mdd_keys(src_dir, stem):
    """Return (normalized key set, MDD part filenames) for one dictionary."""
    parts = [name for _part, name in list_mdd_parts(src_dir, stem)]
    keys = set()
    for name in parts:
        m = MDD(os.path.join(src_dir, name))
        for k in m.keys():
            ks = k.decode("utf-8", "replace")
            keys.add(ks)
            keys.add(ks.lower())
    return keys, parts


def mdd_part_flags(src_dir, stem):
    """Return (total_js_entries, js_only_part_filenames) for one dictionary."""
    js_entries = 0
    js_only = []
    for _part, name in list_mdd_parts(src_dir, stem):
        m = MDD(os.path.join(src_dir, name))
        keys = [k.decode("utf-8", "replace") for _off, k in m._key_list]
        n_js = sum(1 for k in keys if is_js_key(k))
        js_entries += n_js
        if keys and n_js == len(keys):
            js_only.append(name)
    return js_entries, js_only


def ref_paths(value):
    """Yield candidate local file paths encoded in one attribute/url value."""
    v = html.unescape(value).strip()
    if not v:
        return
    # Some converters write file://images/foo.png instead of images/foo.png.
    if re.match(r"^file:", v, re.I):
        v = re.sub(r"^file:(?://+)?", "", v, flags=re.I)
    if not v or v.startswith(SKIP_SCHEMES):
        return
    # MDict audio scheme: sound://audio/x.aac -> \audio\x.aac inside the MDD.
    m = re.match(r"^sound:[/\\]*(.+)$", v, re.I)
    if m:
        v = m.group(1)
    if v.startswith("/word/"):
        return  # legacy EBWin4 search pseudo-link, not a resource
    v = v.split("#", 1)[0].split("?", 1)[0]
    if not v:
        return
    v = urllib.parse.unquote(v)
    v = v.replace("/", "\\")
    while v.startswith(".\\") or v.startswith("..\\"):
        v = v[2:] if v.startswith(".\\") else v[3:]
    if v.startswith("\\"):
        v = v[1:]
    if v:
        yield v


def mdd_has(keys, rel):
    if "\\" + rel in keys:
        return True
    return ("\\" + rel).lower() in keys


def audit_mdx(fixed_mdx, src_dir, out_dir):
    """Validate one fixed MDX and check every referenced resource."""
    stem = os.path.splitext(os.path.basename(fixed_mdx))[0]
    result = validate(fixed_mdx)
    mdd_dir = out_dir if list_mdd_parts(out_dir, stem) else src_dir
    mdd_keys, parts = load_mdd_keys(mdd_dir, stem)
    result["mdd_parts"] = parts
    js_entries, js_only = mdd_part_flags(mdd_dir, stem)
    result["mdd_js_entries"] = js_entries
    result["mdd_js_only_parts"] = js_only
    encrypted_values = {}
    nonstandard_headers = []
    for name in parts:
        attrs = read_mdd_header_attrs(os.path.join(mdd_dir, name))
        enc = attrs.get("Encrypted", "")
        encrypted_values[name] = enc
        if not is_standard_encrypted(enc):
            nonstandard_headers.append(name)
    result["mdd_encrypted_values"] = encrypted_values
    result["mdd_nonstandard_headers"] = nonstandard_headers

    refs = collections.Counter()
    m = MDX(fixed_mdx)
    for k, v in m.items():
        if v.startswith(b"@@@LINK="):
            continue
        s = v.decode("utf-8", "replace")
        for mm in RE_ATTR.finditer(s):
            refs.update(ref_paths(mm.group(1)))
        for mm in RE_CSS_URL.finditer(s):
            refs.update(ref_paths(mm.group(1)))
    # CSS files shipped next to the MDX (font/image URLs are relative to them).
    for name in os.listdir(out_dir):
        if not name.lower().endswith(".css"):
            continue
        try:
            with open(os.path.join(out_dir, name), encoding="utf-8",
                      errors="replace") as fh:
                css = fh.read()
        except OSError:
            continue
        for mm in RE_CSS_URL.finditer(css):
            refs.update(ref_paths(mm.group(1)))

    missing = collections.Counter()
    external = 0
    for rel in sorted(refs):
        if rel.lower().endswith(".js") or rel.lower().startswith("monokakido-search\\"):
            continue  # scripts/search shim are intentionally not used
        if os.path.exists(os.path.join(out_dir, rel)):
            external += 1
            continue
        if mdd_has(mdd_keys, rel):
            continue
        missing[rel] = refs[rel]
    result["resource_refs"] = len(refs)
    result["resource_external_files"] = external
    result["mdd_key_count"] = len(mdd_keys) // 2
    result["missing_resource_refs"] = len(missing)
    result["missing_resource_occurrences"] = sum(missing.values())
    result["missing_resource_counts"] = dict(sorted(missing.items()))
    result["missing_resource_samples"] = sorted(missing)[:10]
    return result
