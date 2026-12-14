#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Batch-convert all MONOKAKIDO dictionaries and audit the results.

Runs silently (no GUI): one `convert.py` subprocess per dictionary, then a
structural validation plus an MDD resource-reference audit.  Results are
appended to report.jsonl so an interrupted run can resume; report.csv is
rewritten after every dictionary.
"""
import argparse
import collections
import csv
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))

from _paths import FIXED_PILOT, FIXTOOLS, MOOPOINT, SURVEY
from mdict_utils.base.readmdict import MDX, MDD
from mdxfix.validator import validate

ROOT = MOOPOINT
PILOT_ROOT = FIXED_PILOT
PILOT_RELS = {
    "Japanese dictionaries/Kogo/OKG11.J/OKG11.J.mdx",
    "English dictionaries/Oxford University Press/OALD10.E/OALD10.E.mdx",
    "English-Japanese and Japanese-English dictionaries/English-Japanese and Japanese-English/CRJE.JE/CRJE.JE.mdx",
    "Japanese dictionaries/Pronunciation/NHKACCENT.J/NHKACCENT.J.mdx",
    "Other dictionaries for Japanese/Chinese-Japanese dictionary/CJ3.CNJ/CJ3.CNJ.mdx",
}
PILOT_RELS = {p.replace("/", os.sep) for p in PILOT_RELS}

RE_ATTR = re.compile(
    r'\b(?:src|href|poster|data-src|data-href|data-original|data-full|'
    r'xlink:href)\s*=\s*"([^"]*)"', re.I)
RE_CSS_URL = re.compile(r'url\(\s*["\']?([^"\')]+)["\']?\s*\)', re.I)
RE_MDD_PART = re.compile(r"^(?P<stem>.+?)(?:\.(?P<part>\d+))?\.mdd$", re.I)
SKIP_SCHEMES = ("entry:", "data:", "http:", "https:", "mailto:", "tel:",
                "javascript:", "about:", "blob:", "#")


def eprint(*a):
    print(*a, flush=True)


def source_path(rel):
    return os.path.join(ROOT, rel)


def out_dir_for(rel):
    # Mirror the source category tree so duplicate stems cannot collide.
    return os.path.join(OUT_ROOT, os.path.dirname(rel))


def link_tree(src, dst):
    os.makedirs(dst, exist_ok=True)
    linked = 0
    for name in os.listdir(src):
        s = os.path.join(src, name)
        d = os.path.join(dst, name)
        if os.path.exists(d):
            continue
        try:
            os.link(s, d)
            linked += 1
        except OSError:
            if os.path.isfile(s):
                shutil.copy2(s, d)
                linked += 1
    return linked


def load_mdd_keys(src_dir, stem):
    parts = []
    for name in os.listdir(src_dir):
        mm = RE_MDD_PART.match(name)
        if mm and mm.group("stem").lower() == stem.lower():
            parts.append(name)
    keys = set()
    for name in parts:
        m = MDD(os.path.join(src_dir, name))
        for k in m.keys():
            ks = k.decode("utf-8", "replace")
            keys.add(ks)
            keys.add(ks.lower())
    return keys, parts


def ref_paths(value):
    """Yield candidate local file paths encoded in one attribute/url value."""
    v = html.unescape(value).strip()
    if not v or v.startswith(SKIP_SCHEMES):
        return
    # MDict audio scheme: sound://audio/x.aac -> \audio\x.aac inside the MDD.
    m = re.match(r"^sound:[/\\]*(.+)$", v, re.I)
    if m:
        v = m.group(1)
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


def audit(fixed_mdx, src_dir, out_dir):
    stem = os.path.splitext(os.path.basename(fixed_mdx))[0]
    result = validate(fixed_mdx)
    mdd_keys, parts = load_mdd_keys(src_dir, stem)
    result["mdd_parts"] = parts

    refs = set()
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
            css = open(os.path.join(out_dir, name), encoding="utf-8",
                       errors="replace").read()
        except OSError:
            continue
        for mm in RE_CSS_URL.finditer(css):
            refs.update(ref_paths(mm.group(1)))

    missing = []
    external = 0
    for rel in sorted(refs):
        if rel.lower().endswith(".js") or rel.lower().startswith("monokakido-search\\"):
            continue  # scripts/search shim are intentionally not used
        if os.path.exists(os.path.join(out_dir, rel)):
            external += 1
            continue
        if mdd_has(mdd_keys, rel):
            continue
        missing.append(rel)
    result["resource_refs"] = len(refs)
    result["resource_external_files"] = external
    result["mdd_key_count"] = len(mdd_keys) // 2
    result["missing_resource_refs"] = len(missing)
    result["missing_resource_samples"] = missing[:10]
    return result


def summarize_error(result):
    probs = result.get("problems", {})
    return sum(v for v in probs.values() if isinstance(v, int))


def write_reports(rows):
    os.makedirs(OUT_ROOT, exist_ok=True)
    fields = [
        "relpath", "stem", "title", "status", "error",
        "source_mb", "fixed_mb", "source_records", "fixed_records",
        "stub_records_removed", "fixed_articles", "fixed_aliases",
        "duplicate_keys", "missing_alias_targets", "missing_entry_hrefs",
        "nonascii_entry_hrefs", "forbidden_tags", "missing_external_files",
        "resource_refs", "missing_resource_refs", "mdd_parts",
        "seconds_convert", "seconds_audit",
    ]
    path = os.path.join(OUT_ROOT, "report.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})
    return path


def row_from_entry(entry):
    v = entry.get("validation") or {}
    probs = v.get("problems") or {}
    forbidden = sum(c for k, c in probs.items() if k.startswith("forbidden:"))
    forbidden += probs.get("stub_record", 0)
    return {
        "relpath": entry["relpath"],
        "stem": entry["stem"],
        "title": entry.get("title", ""),
        "status": entry.get("status"),
        "error": entry.get("error", ""),
        "source_mb": entry.get("source_mb"),
        "fixed_mb": v.get("file_mb", ""),
        "source_records": entry.get("source_records"),
        "fixed_records": v.get("records", ""),
        "stub_records_removed": entry.get("stub_records_removed"),
        "fixed_articles": v.get("articles", ""),
        "fixed_aliases": v.get("aliases", ""),
        "duplicate_keys": v.get("duplicate_keys", ""),
        "missing_alias_targets": v.get("missing_alias_targets", ""),
        "missing_entry_hrefs": v.get("missing_entry_hrefs", ""),
        "nonascii_entry_hrefs": probs.get("nonascii_entry_href", 0),
        "forbidden_tags": forbidden,
        "missing_external_files": len(v.get("missing_external_files", [])),
        "resource_refs": v.get("resource_refs", ""),
        "missing_resource_refs": v.get("missing_resource_refs", ""),
        "mdd_parts": len(v.get("mdd_parts", [])),
        "seconds_convert": entry.get("seconds_convert"),
        "seconds_audit": entry.get("seconds_audit"),
    }


def load_done():
    done = {}
    path = os.path.join(OUT_ROOT, "report.jsonl")
    if not os.path.exists(path):
        return done
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            done[e["relpath"]] = e
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="substring filter on relpath")
    ap.add_argument("--stems", default="", help="comma-separated stems to redo")
    ap.add_argument("--force", action="store_true",
                    help="redo dictionaries already marked ok")
    ap.add_argument("--include-pilots", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    only_stems = {x for x in args.stems.split(",") if x}

    if not os.path.exists(SURVEY):
        eprint("missing survey:", SURVEY)
        return 2
    with open(SURVEY, encoding="utf-8-sig") as f:
        survey = list(csv.DictReader(f))

    done = load_done()
    rows = []
    todo = []
    for s in survey:
        rel = s["relpath"].replace("/", os.sep)
        stem0 = os.path.splitext(os.path.basename(rel))[0]
        if args.only and args.only not in rel:
            continue
        if only_stems and stem0 not in only_stems:
            continue
        is_pilot = rel.replace("/", os.sep) in PILOT_RELS
        if is_pilot and not args.include_pilots:
            continue
        if rel in done and done[rel].get("status") == "ok" and not args.force:
            rows.append(row_from_entry(done[rel]))
            continue
        todo.append((s, rel, is_pilot))
    if args.limit:
        todo = todo[:args.limit]
    eprint(f"survey={len(survey)} already_ok={len(rows)} todo={len(todo)}")

    jsonl = os.path.join(OUT_ROOT, "report.jsonl")
    os.makedirs(OUT_ROOT, exist_ok=True)
    t_start = time.time()
    for i, (s, rel, is_pilot) in enumerate(todo, 1):
        stem = os.path.splitext(os.path.basename(rel))[0]
        src = source_path(rel)
        outdir = out_dir_for(rel)
        logdir = os.path.join(OUT_ROOT, "_logs", os.path.dirname(rel))
        os.makedirs(logdir, exist_ok=True)
        logpath = os.path.join(logdir, stem + ".log")
        entry = {
            "relpath": rel,
            "stem": stem,
            "title": s.get("title", ""),
            "source_mb": round(int(s["mdx_bytes"]) / 1e6, 1),
            "source_records": int(s["records"]),
            "stub_records_removed": int(s["stubq"]) + int(s["stubr"]),
        }
        eprint(f"[{i}/{len(todo)}] {stem} ({entry['source_mb']} MB) ...")
        t0 = time.time()
        try:
            if is_pilot:
                src_pilot = os.path.join(PILOT_ROOT, stem)
                linked = link_tree(src_pilot, outdir)
                entry["status"] = "ok"
                entry["copied_from_pilot"] = linked
                entry["seconds_convert"] = 0
            else:
                os.makedirs(outdir, exist_ok=True)
                with open(logpath, "wb") as log:
                    p = subprocess.run(
                        [sys.executable, os.path.join(FIXTOOLS, "convert.py"),
                         src, outdir],
                        stdout=log, stderr=subprocess.STDOUT,
                        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                    )
                entry["seconds_convert"] = round(time.time() - t0, 1)
                if p.returncode != 0:
                    tail = open(logpath, "rb").read()[-3000:].decode(
                        "utf-8", "replace")
                    entry["status"] = "convert_error"
                    entry["error"] = f"exit={p.returncode}\n{tail}"
                    eprint(f"  CONVERT FAILED exit={p.returncode}")
                else:
                    entry["status"] = "ok"
            fixed = os.path.join(outdir, stem + ".mdx")
            if entry["status"] == "ok" and not os.path.exists(fixed):
                entry["status"] = "missing_output"
                entry["error"] = fixed
            if entry["status"] == "ok":
                t1 = time.time()
                entry["validation"] = audit(fixed, os.path.dirname(src), outdir)
                entry["seconds_audit"] = round(time.time() - t1, 1)
                v = entry["validation"]
                eprint(f"  ok {v['file_mb']} MB records={v['records']} "
                       f"articles={v['articles']} aliases={v['aliases']} "
                       f"dups={v['duplicate_keys']} "
                       f"missing_alias={v['missing_alias_targets']} "
                       f"missing_href={v['missing_entry_hrefs']} "
                       f"res_missing={v['missing_resource_refs']} "
                       f"({entry['seconds_convert']}s+{entry['seconds_audit']}s)")
        except Exception as e:  # keep the batch going
            entry["status"] = "error"
            entry["error"] = f"{type(e).__name__}: {e}"
            eprint(f"  ERROR {entry['error']}")
        with open(jsonl, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        done[rel] = entry
        rows.append(row_from_entry(entry))
        write_reports(rows)

    order = {s["relpath"].replace("/", os.sep): i
             for i, s in enumerate(survey)}
    final = [row_from_entry(e) for e in done.values()]
    final.sort(key=lambda r: order.get(r["relpath"], 10 ** 9))
    write_reports(final)
    bad = [r for r in final if r["status"] != "ok"]
    eprint(f"done: {len(final)} dictionaries, {len(bad)} not ok, "
           f"{round(time.time()-t_start)}s total")
    for r in bad[:20]:
        eprint("  NOT OK:", r["relpath"], r["status"], r["error"][:200])
    return 0


if __name__ == "__main__":
    OUT_ROOT = os.path.join(ROOT, "_fixed_all")
    main()
