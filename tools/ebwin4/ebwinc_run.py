#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Run the portable ebwinc against a set of MDX files without touching the
user's EBWin4 configuration.

Usage:
    python -I ebwinc_run.py WORD MDX1 [MDX2 ...] [-- method] [-- n N]
    echo WORD | python -I ebwinc_run.py - MDX1 ...
"""
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
PORTABLE = os.path.join(HERE, "ebwin4portable")
EBWINC = os.path.join(PORTABLE, "ebwinc.exe")
GRP = os.path.join(PORTABLE, "EBPOCKET.GRP")


def run(word, mdx_paths, method="e", count=1, index=0):
    lines = ["%%UTF-8=1"]
    for p in mdx_paths:
        stem = os.path.splitext(os.path.basename(p))[0]
        lines.append(f"{os.path.abspath(p)}|0|_|{stem}|{stem}|_|")
    lines.append("")
    with open(GRP, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    cmd = [EBWINC, "-G=1", f"-#={index}", f"-M={method}", "-O=html", "-8",
           f"-N={count}", word]
    env = dict(os.environ)
    env["APPDATA"] = os.path.join(PORTABLE, "appdata")
    env["LOCALAPPDATA"] = os.path.join(PORTABLE, "localappdata")
    os.makedirs(env["APPDATA"], exist_ok=True)
    os.makedirs(env["LOCALAPPDATA"], exist_ok=True)
    return subprocess.run(cmd, cwd=PORTABLE, env=env, capture_output=True,
                          timeout=120).stdout.decode("utf-8", "replace")


if __name__ == "__main__":
    args = sys.argv[1:]
    method = "e"
    count = 1
    index = 0
    rest = []
    i = 0
    while i < len(args):
        if args[i] == "--method":
            method = args[i + 1]
            i += 2
        elif args[i] == "--n":
            count = int(args[i + 1])
            i += 2
        elif args[i] == "--index":
            index = int(args[i + 1])
            i += 2
        else:
            rest.append(args[i])
            i += 1
    word = rest[0]
    print(run(word, rest[1:], method, count, index))
