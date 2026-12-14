#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Rename a tree of <source folder>_fixed outputs to MDX Title names."""
import argparse
import csv
import html
import os
import re
import struct
import sys
import unicodedata

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

INVALID = str.maketrans({
    "\\": "＼", "/": "／", ":": "：", "*": "＊", "?": "？",
    '"': "＂", "<": "＜", ">": "＞", "|": "｜",
})
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
            *(f"LPT{i}" for i in range(1, 10))}


def sanitize(name):
    name = html.unescape(name or "")
    name = unicodedata.normalize("NFC", name)
    name = "".join(ch for ch in name if ord(ch) >= 32)
    name = name.translate(INVALID)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name:
        name = "dictionary"
    if name.split(".")[0].upper() in RESERVED:
        name = "_" + name
    return name[:120].strip(" .")


def read_title(path):
    with open(path, "rb") as f:
        n = struct.unpack(">I", f.read(4))[0]
        data = f.read(n)
    text = data.decode("utf-16-le", "replace")
    attrs = dict(re.findall(r'(\w+)="(.*?)"', text, re.S))
    return html.unescape(attrs.get("Title", "")).strip()


def rename_files(folder, old_stem, new_name):
    changed = []
    for f in sorted(os.listdir(folder)):
        if f == old_stem or f.startswith(old_stem + "."):
            target = new_name + f[len(old_stem):]
            if f != target:
                src, dst = os.path.join(folder, f), os.path.join(folder, target)
                if os.path.exists(dst):
                    raise RuntimeError(f"target exists: {dst}")
                os.rename(src, dst)
                changed.append((f, target))
    return changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    entries = []
    for d in sorted(os.listdir(root)):
        folder = os.path.join(root, d)
        if not os.path.isdir(folder) or d.startswith("_"):
            continue
        mdxs = [f for f in os.listdir(folder) if f.lower().endswith(".mdx")]
        if len(mdxs) != 1:
            continue
        old_stem = os.path.splitext(mdxs[0])[0]
        title = read_title(os.path.join(folder, mdxs[0])) or old_stem
        entries.append({
            "old_dir": folder,
            "old_name": d,
            "old_stem": old_stem,
            "title": title,
            "name": sanitize(title),
        })
    used = {e["name"].lower() for e in entries}
    groups = {}
    for e in entries:
        groups.setdefault(e["name"].lower(), []).append(e)
    for group in groups.values():
        if len(group) < 2:
            continue
        for e in group:
            base = e["old_name"]
            if base.endswith("_fixed"):
                base = base[:-6]
            tag = sanitize(base.split("--", 1)[0] or base)
            cand = sanitize(f"{e['name']}（{tag}）")
            n = 2
            while cand.lower() in used:
                cand = sanitize(f"{e['name']}（{tag}{n}）")
                n += 1
            e["name"] = cand
            used.add(cand.lower())
    mapping = []
    bad = 0
    for e in entries:
        new_dir = os.path.join(root, e["name"])
        status = "ok"
        if os.path.normcase(e["old_dir"]) == os.path.normcase(new_dir):
            status = "already_named"
        elif os.path.exists(new_dir):
            status = "target_exists"
        elif args.dry_run:
            status = "would_rename"
        else:
            try:
                os.rename(e["old_dir"], new_dir)
                rename_files(new_dir, e["old_stem"], e["name"])
            except Exception as ex:
                status = f"error: {type(ex).__name__}: {ex}"
                bad += 1
        if status in ("ok", "already_named") and not os.path.exists(
                os.path.join(new_dir, e["name"] + ".mdx")):
            status = "missing_mdx"
            bad += 1
        mapping.append({
            "old_name": e["old_name"],
            "old_stem": e["old_stem"],
            "title": e["title"],
            "new_name": e["name"],
            "status": status,
        })
        print(f"{status:14} {e['old_name']} -> {e['name']}", flush=True)
    with open(os.path.join(root, "rename_map.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(mapping[0]))
        w.writeheader()
        w.writerows(mapping)
    print(f"entries={len(mapping)} problems={bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
