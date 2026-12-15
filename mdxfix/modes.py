"""Repair mode definitions.

A mode is a preset over the conversion pipeline.  Every writing mode starts
with key de-duplication and removal of JS search stubs; the flags decide what
else is rebuilt or cleaned.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Mode:
    key: str
    label: str
    description: str
    write: bool = True
    transform: bool = False
    clean_runtime: bool = False
    clean_css: bool = False
    fix_links: bool = False
    recover_stubs: bool = False


MODES = {
    "full": Mode(
        "full", "全面修复",
        "去重、丢弃 JS 占位、内部链接改为 GoldenDict/MDict/EBWin4 兼容的 entry://、恢复占位词、清理脚本/工具栏与 CSS。",
        transform=True, clean_runtime=True, clean_css=True,
        fix_links=True, recover_stubs=True,
    ),
    "index": Mode(
        "index", "修索引",
        "去重、丢弃 JS 占位、内部链接改为兼容 entry:// 并恢复占位词；保留原页面脚本与样式。",
        transform=True, fix_links=True, recover_stubs=True,
    ),
    "blank": Mode(
        "blank", "修空白",
        "只去重并丢弃 JS 搜索占位记录，正文 HTML 原样保留。",
        transform=False,
    ),
    "links": Mode(
        "links", "仅修内部链接",
        "去重后把 entry:// 跳转改写为 GoldenDict/MDict/EBWin4 兼容的 entry:// 链接，不做占位词恢复和页面清理。",
        transform=True, fix_links=True,
    ),
    "css": Mode(
        "css", "仅修样式",
        "去重后清理脚本、工具栏和 shortcut.css 引用，不改写内部链接。",
        transform=True, clean_runtime=True, clean_css=True,
    ),
    "audit": Mode(
        "audit", "仅校验",
        "只检查 MDX 结构、链接和 MDD 资源引用，不写出文件。",
        write=False,
    ),
}

MODE_ORDER = ["full", "index", "blank", "links", "css", "audit"]


def get_mode(name):
    try:
        return MODES[name]
    except KeyError:
        raise ValueError(
            "unknown mode %r; choose one of: %s" % (name, ", ".join(MODE_ORDER))
        )
