#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Summarise _fixed_all/report_renamed.csv into VALIDATION.md and summary.json."""
import collections
import csv
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _paths import FIXED_ALL

OUT = FIXED_ALL


def intval(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


def main():
    renamed = os.path.exists(os.path.join(OUT, "report_renamed.csv"))
    report = "report_renamed.csv" if renamed else "report.csv"
    with open(os.path.join(OUT, report), encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    ok = [r for r in rows if r["status"] == "ok"]
    bad = [r for r in rows if r["status"] != "ok"]
    cats = collections.Counter(r["relpath"].split("\\")[0] for r in rows)
    totals = {
        "dictionaries": len(rows),
        "ok": len(ok),
        "not_ok": len(bad),
        "source_mb": round(sum(float(r["source_mb"] or 0) for r in rows), 1),
        "fixed_mb": round(sum(float(r["fixed_mb"] or 0) for r in ok), 1),
        "articles": sum(intval(r["fixed_articles"]) for r in ok),
        "aliases": sum(intval(r["fixed_aliases"]) for r in ok),
        "stubs_removed": sum(intval(r["stub_records_removed"]) for r in ok),
        "duplicate_keys": sum(intval(r["duplicate_keys"]) for r in ok),
        "missing_alias_targets": sum(intval(r["missing_alias_targets"]) for r in ok),
        "missing_entry_hrefs": sum(intval(r["missing_entry_hrefs"]) for r in ok),
        "nonascii_entry_hrefs": sum(intval(r["nonascii_entry_hrefs"]) for r in ok),
        "forbidden_tags": sum(intval(r["forbidden_tags"]) for r in ok),
        "missing_external_files": sum(intval(r["missing_external_files"]) for r in ok),
        "missing_resource_refs": sum(intval(r["missing_resource_refs"]) for r in ok),
        "resource_refs": sum(intval(r["resource_refs"]) for r in ok),
    }
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({"totals": totals,
                   "categories": dict(cats),
                   "not_ok": bad}, f, ensure_ascii=False, indent=2)

    lines = []
    lines.append("# MONOKAKIDO 词典批量修复结果（_fixed_all）\n")
    lines.append(f"共处理 **{totals['dictionaries']}** 本词典，成功 **{totals['ok']}** 本，"
                 f"异常 **{totals['not_ok']}** 本。\n")
    if renamed:
        lines.append("输出目录已按词典原名重命名：`_fixed_all\\<词典原名>\\<词典原名>.mdx`；"
                     "原词典未修改。MDD 资源文件均以硬链接方式复用，不额外占用空间。"
                     "新旧名称对照见 `rename_map.csv`。\n")
    else:
        lines.append("输出目录结构与原目录一致；原词典未修改。"
                     "MDD 资源文件均以硬链接方式复用，不额外占用空间。\n")
    lines.append("## 汇总\n")
    lines.append("| 项目 | 数值 |")
    lines.append("|---|---:|")
    lines.append(f"| 源 MDX 总大小 | {totals['source_mb']} MB |")
    lines.append(f"| 修复后 MDX 总大小 | {totals['fixed_mb']} MB |")
    lines.append(f"| 删除的搜索占位记录 | {totals['stubs_removed']:,} |")
    lines.append(f"| 保留正文/结果页 | {totals['articles']:,} |")
    lines.append(f"| 别名记录 | {totals['aliases']:,} |")
    lines.append(f"| 重复 key | {totals['duplicate_keys']:,} |")
    lines.append(f"| 悬空别名 | {totals['missing_alias_targets']:,} |")
    lines.append(f"| 悬空内部链接 | {totals['missing_entry_hrefs']:,} |")
    lines.append(f"| 非 ASCII 内部链接 | {totals['nonascii_entry_hrefs']:,} |")
    lines.append(f"| 残留脚本/占位/工具栏 | {totals['forbidden_tags']:,} |")
    lines.append(f"| 缺失外部 CSS/资源文件 | {totals['missing_external_files']:,} |")
    lines.append(f"| 引用的 MDD 资源（去重） | {totals['resource_refs']:,} |")
    lines.append(f"| 缺失 MDD 资源 | {totals['missing_resource_refs']:,} |")
    lines.append("")
    if not renamed:
        lines.append("## 分类统计\n")
        lines.append("| 分类 | 词典数 |")
        lines.append("|---|---:|")
        for c, n in cats.most_common():
            lines.append(f"| {c} | {n} |")
        lines.append("")
    if bad:
        lines.append("## 异常词典\n")
        lines.append("| 词典 | 状态 | 错误 |")
        lines.append("|---|---|---|")
        for r in bad:
            err = (r["error"] or "").replace("\n", " ")[:160]
            lines.append(f"| {r['relpath']} | {r['status']} | {err} |")
        lines.append("")
    else:
        lines.append("所有词典的结构校验与资源引用检查均无异常。\n")
    eb_path = os.path.join(OUT, "eblib_verify.csv")
    if os.path.exists(eb_path):
        with open(eb_path, encoding="utf-8-sig") as f:
            eb = list(csv.DictReader(f))
        eb_ok = [r for r in eb if r["status"] in ("ok", "opened_no_search")]
        lines.append("## EBWin4 打开验证\n")
        lines.append(f"用 EBWin4 的 EBLibCLR（无窗口）逐本打开并精确检索："
                     f"**{len(eb_ok)}/{len(eb)}** 本成功打开，"
                     f"其中 **{sum(1 for r in eb if r['status'] == 'ok')}** 本检索到条目。"
                     f"明细见 `eblib_verify.csv`。\n")
        bad_eb = [r for r in eb if r["status"] not in ("ok", "opened_no_search")]
        if bad_eb:
            lines.append("| 词典 | 状态 | 说明 |")
            lines.append("|---|---|---|")
            for r in bad_eb:
                lines.append(f"| {r['name']} | {r['status']} | {r['detail'][:120]} |")
            lines.append("")
    lines.append("## 使用与验收\n")
    lines.append("1. 在 EBWin4 中用 `ファイル(F)` → `辞書の追加` 添加 `_fixed_all` 下各词典的 `.mdx`。")
    lines.append("2. `style.css`、`search-result-lists.css`、`.mdd` 等必须与 `.mdx` 同目录（已自动放好）。")
    lines.append("3. 逐本明细见同目录 `report_renamed.csv`；统计数据见 `summary.json`。")
    lines.append("4. 验收重点：常用词不再空白；样式生效；图片/音频正常；正文交叉引用可跳转。")
    lines.append("")
    lines.append("## 已知限制\n")
    lines.append("- 原有动态全文/例句搜索没有完整移植；可静态恢复的已转为别名或结果页，极少数纯搜索索引词会提示无结果而非空白。")
    lines.append("- 竖排 JS 已移除，部分竖排词典可能显示为横排。")
    lines.append("- 附录中少量非 ASCII 锚点保持原样，个别可能定位不到。")
    lines.append("")
    with open(os.path.join(OUT, "VALIDATION.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(json.dumps(totals, ensure_ascii=False, indent=2))
    print("not_ok:", len(bad))


if __name__ == "__main__":
    main()
