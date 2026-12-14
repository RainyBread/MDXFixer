#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Open every renamed dictionary through EBWin4's EBLibCLR and search a key.

This is a headless check: no EBWin4 window is created.  GetText() is avoided
(it crashes on some image/audio entries); loading + exact search is enough to
prove EBWin4 accepts the MDX and that its title is readable.
"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
FIXTOOLS = os.path.dirname(os.path.dirname(HERE))
MOOPOINT = os.path.dirname(FIXTOOLS)
OUT = os.path.join(MOOPOINT, "_fixed_all")
PS1 = os.path.join(HERE, "eblib_query.ps1")
PS = os.environ.get("SystemRoot", r"C:\Windows") + r"\System32\WindowsPowerShell\v1.0\powershell.exe"

sys.path.insert(0, HERE)
from mdict_utils.base.readmdict import MDX


def candidates(mdx, limit=3):
    m = MDX(mdx)
    out = []
    for k in m.keys():
        s = k.decode("utf-8", "replace")
        if not s or len(s) > 40 or "\n" in s or s.startswith("-"):
            continue
        if s.startswith("mk-link-") or s.startswith("@@@LINK="):
            continue
        out.append(s)
        if len(out) >= limit:
            break
    return out


def query(mdx, word):
    cmd = [PS, "-NoProfile", "-WindowStyle", "Hidden",
           "-ExecutionPolicy", "Bypass", "-File", PS1,
           "-Mdx", mdx, "-Word", word, "-Method", "2", "-Max", "1",
           "-TitlesOnly"]
    p = subprocess.run(cmd, capture_output=True, timeout=120)
    text = p.stdout.decode("utf-8", "replace").strip()
    data = None
    if text:
        try:
            data = json.loads(text.splitlines()[-1])
        except ValueError:
            data = None
    return p.returncode, data, text[-500:]


def expected_mdd():
    path = os.path.join(OUT, "report_renamed.csv")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8-sig") as f:
        return {r["stem"]: int(r["mdd_parts"] or 0) for r in csv.DictReader(f)}


def main():
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--root", default=OUT, help="directory containing <name>/<name>.mdx")
    args = ap.parse_args()
    OUT = os.path.abspath(args.root)
    path = os.path.join(OUT, "eblib_verify.csv")
    rows = []
    done = set()
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        done = {r["name"] for r in rows
                if r["status"] in ("ok", "opened_no_search")}

    def save():
        if not rows:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)

    want_mdd = expected_mdd()
    dirs = sorted(d for d in os.listdir(OUT)
                  if os.path.isdir(os.path.join(OUT, d))
                  and not d.startswith("_"))
    for i, name in enumerate(dirs, 1):
        mdx = os.path.join(OUT, name, name + ".mdx")
        if not os.path.exists(mdx):
            continue
        if args.only and args.only not in name:
            continue
        if name in done:
            continue
        t0 = time.time()
        status = "no_key"
        info = None
        used = ""
        mdd = [f for f in os.listdir(os.path.join(OUT, name))
               if re.fullmatch(re.escape(name) + r"(\.\d+)?\.mdd", f, re.I)]
        if name in want_mdd and len(mdd) != want_mdd[name]:
            rows.append({"name": name, "mdx": mdx, "status": "missing_mdd",
                         "word": "", "count": "", "dictionary": "",
                         "seconds": round(time.time() - t0, 1),
                         "detail": f"{len(mdd)}/{want_mdd[name]}"})
            save()
            print(f"[{i}/{len(dirs)}] missing_mdd        {name} "
                  f"{len(mdd)}/{want_mdd[name]}", flush=True)
            continue
        try:
            cands = candidates(mdx)
        except Exception as e:
            rows.append({"name": name, "mdx": mdx, "status": f"mdx_error:{e}",
                         "word": "", "count": "", "dictionary": "",
                         "seconds": round(time.time() - t0, 1),
                         "detail": str(e)[:200]})
            save()
            continue
        for word in cands:
            try:
                rc, data, tail = query(mdx, word)
            except subprocess.TimeoutExpired:
                status, info, used = "timeout", None, word
                break
            if data is None:
                status = f"crash:{rc}" if rc else "bad_output"
                info = tail
                used = word
                continue
            used = word
            info = data
            if data.get("count", 0) > 0:
                status = "ok"
                break
            status = "opened_no_search"
        rows.append({
            "name": name,
            "mdx": mdx,
            "status": status,
            "word": used,
            "count": (info or {}).get("count", ""),
            "dictionary": (info or {}).get("dictionary", "") if isinstance(info, dict) else "",
            "seconds": round(time.time() - t0, 1),
            "detail": "" if isinstance(info, dict) or info is None else str(info)[:200],
        })
        print(f"[{i}/{len(dirs)}] {status:18} {name} "
              f"({rows[-1]['dictionary']}) {rows[-1]['seconds']}s", flush=True)
        save()
    bad = [r for r in rows if r["status"] not in ("ok", "opened_no_search")]
    print(f"checked={len(rows)} ok={len(rows)-len(bad)} problems={len(bad)}")
    for r in bad:
        print("  ", r["status"], r["name"], r["detail"][:160])
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
