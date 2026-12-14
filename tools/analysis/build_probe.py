#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Build a tiny MDX/MDD probe dictionary to characterize EBWin4 behavior."""
import base64
import os
import shutil
import struct
import sys
import zlib

sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "probe")
os.makedirs(OUT, exist_ok=True)
MDX = os.path.join(OUT, "Probe.mdx")
MDD = os.path.join(OUT, "Probe.mdd")

from mdict_utils import writer

# 1x1 red PNG
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAFgwJ/lK3Q6wAAAABJRU5ErkJggg=="
)

records = [
    ("plain", '<div class="test">PLAIN_OK</div>'),
    ("styled", '<div class="styler">STYLE_OK</div>'),
    ("style_tag", '<style>.inline{color:red}</style><div class="inline">INLINE_STYLE_OK</div>'),
    ("css_link", '<link rel="stylesheet" href="probe.css"><div class="probe">CSS_LINK_OK</div>'),
    ("css_link_slash", '<link rel="stylesheet" href="monokakido-search/shortcut.css"><div class="mk-probe">CSS_SLASH_OK</div>'),
    ("img_mdd", '<img src="graphics/probe.png" alt="IMG_MDD"><span>IMG_MDD_OK</span>'),
    ("img_mdd_bs", '<img src="graphics\\probe.png" alt="IMG_MDD_BS"><span>IMG_MDD_BS_OK</span>'),
    ("日本語", '<div class="jp">JP_TARGET_OK</div>'),
    ("alias_nl", "@@@LINK=日本語\r\n"),
    ("alias_clean", "@@@LINK=日本語"),
    ("link_jp", '<a href="entry://日本語">GO_JP_LINK</a>'),
    ("link_jp_enc", '<a href="entry://%E6%97%A5%E6%9C%AC%E8%AA%9E">GO_JP_ENC_LINK</a>'),
    ("ascii_target", '<div>ASCII_TARGET_OK</div>'),
    ("link_ascii", '<a href="entry://ascii_target">GO_ASCII_LINK</a>'),
    ("script_inline", "<script>document.write('JS_INLINE_OK')</script>"),
    ("script_mdd", '<script src="probe.js"></script><div id="jso">JS_MDD_END</div>'),
    ("dup", '<div data-mk-search-query="dup"><script src="monokakido-search.js"></script></div>'),
    ("dup", '<div>DUP_ARTICLE_OK</div>'),
    ("trailing: key", '<div>TRAIL_COLON_KEY_OK</div>'),
    ("こころ【心】 名", '<div>SPACE_BRACKET_OK</div>'),
    ("こころ【心】", '<div>BRACKET_OK</div>'),
    ("alias_space_clean", "@@@LINK=こころ【心】 名"),
    ("alias_space_nl", "@@@LINK=こころ【心】 名\r\n"),
    ("alias_bracket", "@@@LINK=こころ【心】"),
    ("a b", '<div>SPACE_OK</div>'),
    ("alias_space_only", "@@@LINK=a b"),
    ("alias_space_only_nl", "@@@LINK=a b\r\n"),
    ("link_data", '<link rel="stylesheet" href="data:text/css,.x{color:red}"><div class="x">LINK_DATA_OK</div>'),
    ("link_missing", '<link rel="stylesheet" href="nope.css"><div>LINK_MISSING_OK</div>'),
    ("link_hash", '<link rel="stylesheet" href="#x"><div>LINK_HASH_OK</div>'),
    ("style_import", '<style>@import url("probe.css");</style><div class="probe">STYLE_IMPORT_OK</div>'),
    ("img_data", '<img src="data:image/png;base64,' + base64.b64encode(PNG).decode() + '"><span>IMG_DATA_OK</span>'),
    ("img_missing", '<img src="graphics/nope.png"><span>IMG_MISSING_OK</span>'),
]

txt = os.path.join(OUT, "Probe.txt")
with open(txt, "w", encoding="utf-8", newline="\n") as f:
    for k, v in records:
        f.write(k + "\n")
        f.write(v + "\n")
        f.write("</>\n")

writer.pack(MDX, writer.pack_mdx_txt(txt), title="Probe", description="EBWin4 behavior probe")

# patch StyleSheet header
HEADER_CSS = ".styler { color: rgb(1, 2, 3); } .probe { color: rgb(4, 5, 6); }"
with open(MDX, "rb") as f:
    n = struct.unpack(">I", f.read(4))[0]
    header = f.read(n).decode("utf-16-le")
    f.read(4)
    tail = f.read()
header = header.replace('StyleSheet=""', 'StyleSheet="' + HEADER_CSS.replace('"', "&quot;") + '"')
new_header = header.encode("utf-16-le")
with open(MDX, "wb") as f:
    f.write(struct.pack(">I", len(new_header)))
    f.write(new_header)
    f.write(struct.pack("<I", zlib.adler32(new_header) & 0xFFFFFFFF))
    f.write(tail)

# MDD resources
res = os.path.join(OUT, "res")
os.makedirs(os.path.join(res, "graphics"), exist_ok=True)
os.makedirs(os.path.join(res, "monokakido-search"), exist_ok=True)
with open(os.path.join(res, "graphics", "probe.png"), "wb") as f:
    f.write(PNG)
with open(os.path.join(res, "probe.css"), "w", encoding="utf-8") as f:
    f.write(".probe { color: rgb(7, 8, 9); }")
with open(os.path.join(res, "monokakido-search", "shortcut.css"), "w", encoding="utf-8") as f:
    f.write(".mk-probe { color: rgb(10, 11, 12); }")
with open(os.path.join(res, "probe.js"), "w", encoding="utf-8") as f:
    f.write("document.getElementById('jso').textContent = 'JS_MDD_OK';")
writer.pack(MDD, writer.pack_mdd_file(res), title="Probe", description="probe resources", is_mdd=True)

print("built", MDX, MDD)
