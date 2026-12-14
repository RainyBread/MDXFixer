#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Re-run structural + MDD resource validation over existing _fixed_all output."""
import json
import os
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from _paths import FIXED_ALL, MOOPOINT
import batch_convert as bc

OUT = FIXED_ALL
ROOT = MOOPOINT
bc.OUT_ROOT = OUT


def main():
    entries = {}
    with open(os.path.join(OUT, "report.jsonl"), encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            entries[e["relpath"]] = e
    survey = []
    import csv
    with open(bc.SURVEY, encoding="utf-8-sig") as f:
        survey = list(csv.DictReader(f))
    order = {s["relpath"].replace("/", os.sep): i for i, s in enumerate(survey)}
    for i, (rel, e) in enumerate(sorted(entries.items(),
                                        key=lambda kv: order.get(kv[0], 10 ** 9)), 1):
        if e.get("status") != "ok":
            continue
        stem = e["stem"]
        outdir = os.path.join(OUT, os.path.dirname(rel))
        fixed = os.path.join(outdir, stem + ".mdx")
        src = os.path.join(ROOT, rel)
        t0 = time.time()
        try:
            e["validation"] = bc.audit(fixed, os.path.dirname(src), outdir)
            e["seconds_audit"] = round(time.time() - t0, 1)
            v = e["validation"]
            print(f"[{i}/{len(entries)}] {stem} res_missing="
                  f"{v['missing_resource_refs']} href_missing="
                  f"{v['missing_entry_hrefs']} {e['seconds_audit']}s",
                  flush=True)
        except Exception as ex:
            e["status"] = "audit_error"
            e["error"] = f"{type(ex).__name__}: {ex}"
            print(f"[{i}/{len(entries)}] {stem} ERROR {e['error']}", flush=True)
    with open(os.path.join(OUT, "report.jsonl"), "w", encoding="utf-8") as f:
        for rel in sorted(entries, key=lambda r: order.get(r, 10 ** 9)):
            f.write(json.dumps(entries[rel], ensure_ascii=False) + "\n")
    rows = [bc.row_from_entry(e) for e in entries.values()]
    rows.sort(key=lambda r: order.get(r["relpath"], 10 ** 9))
    bc.write_reports(rows)
    bad = [r for r in rows if r["status"] != "ok"]
    print(f"reaudited={len(rows)} bad={len(bad)}")
    for r in bad[:10]:
        print("  ", r["status"], r["stem"], (r["error"] or "")[:200])


if __name__ == "__main__":
    main()
