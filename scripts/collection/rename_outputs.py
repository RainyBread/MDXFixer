#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Rename _fixed_all dictionaries to their real titles.

Each dictionary directory is moved to _fixed_all/<title>/ and every companion
file (<title>.mdx, <title>.mdd, <title>.N.mdd, <title>.css, <title>.png) is
renamed to the same stem, which is what EBWin4 pairs by.  Shared files
(style.css, search-result-lists.css, settings.ini, ...) are left untouched.
"""
import argparse
import csv
import html
import os
import re
import sys
import unicodedata

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _paths import FIXED_ALL

OUT = FIXED_ALL
REPORT = os.path.join(OUT, "report.csv")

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


def tag_for(row):
    parent = os.path.basename(os.path.dirname(row["relpath"]))
    # Espanol--Espanol.ESJ -> Espanol ; EspanolTodos--... -> EspanolTodos
    return sanitize(parent.split("--", 1)[0] or parent)


def build_plan():
    with open(REPORT, encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if r["status"] == "ok"]
    plan = []
    for r in rows:
        title = r["title"] or r["stem"]
        plan.append({
            "row": r,
            "title": title,
            "name": sanitize(title),
            "old_dir": os.path.join(OUT, os.path.dirname(r["relpath"])),
            "old_stem": r["stem"],
        })
    # Unique names within one flat output directory (Windows is case-insensitive).
    seen = {}
    for p in plan:
        seen.setdefault(p["name"].lower(), []).append(p)
    used = set(seen)
    for key, group in seen.items():
        if len(group) > 1:
            for p in group:
                tag = tag_for(p["row"])
                cand = sanitize(f"{p['name']}（{tag}）")
                n = 2
                while cand.lower() in used and n < 100:
                    cand = sanitize(f"{p['name']}（{tag}{n}）")
                    n += 1
                p["name"] = cand
                used.add(cand.lower())
    for p in plan:
        p["new_dir"] = os.path.join(OUT, p["name"])
    return plan


def rename_files(new_dir, old_stem, new_name):
    changed = []
    for f in sorted(os.listdir(new_dir)):
        if f == old_stem or f.startswith(old_stem + "."):
            target = new_name + f[len(old_stem):]
            if f == target:
                continue
            src = os.path.join(new_dir, f)
            dst = os.path.join(new_dir, target)
            if os.path.exists(dst):
                raise RuntimeError(f"target exists: {dst}")
            os.rename(src, dst)
            changed.append((f, target))
    return changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    plan = build_plan()
    mapping = []
    errors = []
    for p in plan:
        old_dir = p["old_dir"]
        new_dir = p["new_dir"]
        status = "ok"
        if os.path.normcase(old_dir) == os.path.normcase(new_dir):
            status = "already_named"
        elif not os.path.isdir(old_dir):
            if os.path.exists(os.path.join(new_dir, p["name"] + ".mdx")):
                status = "already_renamed"
            else:
                status = "missing_source"
        elif os.path.exists(new_dir):
            status = "target_exists"
        elif args.dry_run:
            status = "would_rename"
        else:
            try:
                os.rename(old_dir, new_dir)
                changed = rename_files(new_dir, p["old_stem"], p["name"])
                p["changed"] = changed
            except Exception as e:
                status = f"error: {type(e).__name__}: {e}"
                errors.append(p)
        mdx = os.path.join(new_dir, p["name"] + ".mdx")
        if status in ("ok", "already_renamed", "already_named") \
                and not os.path.exists(mdx):
            status = "missing_output_mdx"
        mapping.append({
            "old_relpath": p["row"]["relpath"],
            "old_stem": p["old_stem"],
            "title": p["title"],
            "new_name": p["name"],
            "new_relpath": os.path.join(p["name"], p["name"] + ".mdx"),
            "status": status,
        })
        print(f"{status:16} {p['old_stem']:16} -> {p['name']}", flush=True)
    # Drop category directories left empty after the flat move.
    if not args.dry_run:
        for root, dirs, files in os.walk(OUT, topdown=False):
            if os.path.normcase(root) == os.path.normcase(OUT):
                continue
            if os.path.basename(root).startswith("_"):
                continue
            if not os.listdir(root):
                try:
                    os.rmdir(root)
                except OSError:
                    pass
    with open(os.path.join(OUT, "rename_map.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(mapping[0]))
        w.writeheader()
        w.writerows(mapping)
    # Rewrite the per-dictionary report with the new paths.
    by_old = {m["old_relpath"]: m for m in mapping}
    with open(REPORT, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        m = by_old.get(r["relpath"])
        if m and m["status"] in ("ok", "already_renamed", "already_named",
                                 "would_rename"):
            r["relpath"] = m["new_relpath"]
            r["stem"] = m["new_name"]
    with open(os.path.join(OUT, "report_renamed.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    bad = [m for m in mapping if m["status"] not in
           ("ok", "already_renamed", "already_named")]
    print(f"renamed={len(mapping)-len(bad)} problems={len(bad)}")
    for m in bad[:20]:
        print("  ", m["status"], m["old_relpath"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
