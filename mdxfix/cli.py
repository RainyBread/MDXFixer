"""Command-line interface for mdfix."""
import argparse
import csv
import os
import sys
import time
from pathlib import Path

from . import __version__
from .audit import audit_mdx
from .converter import Converter
from .discovery import default_output_dir, default_variant_dir, find_mdx
from .mddnorm import normalize_mdd_directory
from .modes import MODE_ORDER, MODES, get_mode
from .noaudio import make_noaudio_directory
from .rename import rename_dictionaries
from .slim import slim_dictionary

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BANNER = "MDX 词典修复工具 (mdfix)"


def _mode_help():
    lines = []
    for i, key in enumerate(MODE_ORDER, 1):
        m = MODES[key]
        lines.append(f"  {i}. {m.label:<8} ({key})")
        lines.append(f"     {m.description}")
    return "\n".join(lines)


def _summary(result):
    if not result:
        return ""
    return (
        f"records={result.get('records', '?')} "
        f"articles={result.get('articles', '?')} "
        f"aliases={result.get('aliases', '?')} "
        f"dup={result.get('duplicate_keys', '?')} "
        f"alias_miss={result.get('missing_alias_targets', '?')} "
        f"href_miss={result.get('missing_entry_hrefs', '?')} "
        f"unsafe_href={result.get('unsafe_entry_hrefs', 0)} "
        f"word_href={result.get('word_hrefs', 0)} "
        f"word_miss={result.get('missing_word_hrefs', 0)} "
        f"mk_link={result.get('mk_link_hrefs', 0)} "
        f"mdd_js={result.get('mdd_js_entries', 0)} "
        f"mdd_hdr={len(result.get('mdd_nonstandard_headers', []))} "
        f"res_miss={result.get('missing_resource_refs', '?')}"
    )


def _bad(result, mode_key=None):
    """Return True if the audit found something the selected mode must fix."""
    if result is None:
        return False
    problems = result.get("problems", {})
    forbidden = sum(v for k, v in problems.items()
                    if k.startswith("forbidden:")) + problems.get("stub_record", 0)
    bad = bool(
        result.get("duplicate_keys", 0)
        or result.get("missing_alias_targets", 0)
        or result.get("missing_resource_refs", 0)
        or result.get("mdd_nonstandard_headers", [])
    )
    if mode_key in ("full", "index", "links"):
        bad = bad or bool(result.get("missing_entry_hrefs", 0))
        bad = bad or bool(result.get("entry_fragment_hrefs", 0))
        bad = bad or bool(result.get("unsafe_entry_hrefs", 0))
        bad = bad or bool(result.get("word_hrefs", 0))
        bad = bad or bool(result.get("missing_word_hrefs", 0))
        bad = bad or bool(result.get("mk_link_hrefs", 0))
    if mode_key in ("full", "css"):
        bad = bad or bool(forbidden)
    return bad


def _run_fix(paths, mode_key, out_root=None, overwrite=False, dry_run=False,
             do_audit=True, quiet=False, css_extra=(), report_csv=None):
    mode = get_mode(mode_key)
    if mode.key == "audit":
        return _cmd_audit(argparse.Namespace(paths=paths))
    files = find_mdx(paths)
    if not files:
        print("未找到 .mdx 文件。", file=sys.stderr)
        return 1
    print(f"找到 {len(files)} 本词典；模式：{mode.label} ({mode.key})")
    ok = bad = skipped = 0
    used_out = set()
    report_rows = []
    for i, mdx in enumerate(files, 1):
        out_dir = default_output_dir(mdx, out_root)
        key = str(out_dir).lower()
        if key in used_out:
            out_dir = out_dir.with_name(out_dir.name + "_" + mdx.stem)
            key = str(out_dir).lower()
        used_out.add(key)
        print(f"\n[{i}/{len(files)}] {mdx}")
        print(f"  -> {out_dir}")
        if out_dir.exists() and not overwrite:
            print("  输出目录已存在，跳过（使用 --overwrite 覆盖）。")
            skipped += 1
            continue
        if dry_run:
            print("  dry-run：不写出。")
            ok += 1
            continue
        t0 = time.time()
        try:
            c = Converter(str(mdx), str(out_dir), css_extra=tuple(css_extra or ()),
                          verbose=not quiet)
            c.run(mode.key)
            out_mdx = out_dir / (mdx.stem + ".mdx")
            result = None
            if do_audit and mode.write:
                result = audit_mdx(str(out_mdx), str(mdx.parent), str(out_dir))
                print("  校验:", _summary(result))
            for target, count in sorted(c.neutralized_targets.items()):
                report_rows.append((str(mdx), "neutralized_entry_target",
                                    target, count))
            if result is not None:
                for target, count in sorted(
                        result.get("missing_resource_counts", {}).items()):
                    report_rows.append((str(mdx), "resource", target, count))
                for target, count in sorted(
                        result.get("missing_entry_href_counts", {}).items()):
                    report_rows.append((str(mdx), "entry_target", target, count))
            if _bad(result, mode.key):
                bad += 1
                print("  警告：校验发现该模式应修复但仍有遗留的问题，请查看上方计数。")
            else:
                ok += 1
            print(f"  用时 {time.time() - t0:.1f}s")
        except Exception as e:
            bad += 1
            print(f"  失败：{type(e).__name__}: {e}", file=sys.stderr)
    if report_csv:
        _write_report_csv(report_csv, report_rows)
        print(f"报告：{report_csv}（{len(report_rows)} 行）")
    print(f"\n完成：成功 {ok}，异常/警告 {bad}，跳过 {skipped}。")
    return 0 if bad == 0 else 1


def _write_report_csv(report_csv, rows):
    path = Path(report_csv)
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["mdx", "kind", "target", "count"])
        for row in rows:
            w.writerow(row)


def _fmt_mb(n):
    return f"{n / 1e6:.2f}MB"


def _run_slim(paths, out_root=None, in_place=False, overwrite=False,
              dry_run=False, quiet=False):
    files = find_mdx(paths)
    if not files:
        print("未找到 .mdx 文件。", file=sys.stderr)
        return 1
    print(f"找到 {len(files)} 本词典；功能：词典瘦身 (slim)")
    ok = bad = skipped = 0
    used_out = set()
    for i, mdx in enumerate(files, 1):
        out_dir = None if in_place else default_variant_dir(mdx, "_slim", out_root)
        print(f"\n[{i}/{len(files)}] {mdx}")
        if in_place:
            print("  原地瘦身：直接修改源目录中的 MDD 分卷")
        else:
            key = str(out_dir).lower()
            if key in used_out:
                out_dir = out_dir.with_name(out_dir.name + "_" + mdx.stem)
                key = str(out_dir).lower()
            used_out.add(key)
            print(f"  -> {out_dir}")
            if out_dir.exists() and not overwrite:
                print("  输出目录已存在，跳过（使用 --overwrite 覆盖）。")
                skipped += 1
                continue
        if dry_run:
            print("  dry-run：不写出。")
        try:
            st = slim_dictionary(
                str(mdx.parent), mdx.stem,
                out_dir=None if in_place else str(out_dir),
                in_place=in_place, overwrite=overwrite,
                dry_run=dry_run, verbose=not quiet)
            if dry_run:
                print("  计划: 当前 %s；将删除 JS 分卷 %d 个，剔除 JS 条目 %d 个"
                      % (_fmt_mb(st["old_size"]),
                         st["js_only_volumes_removed"],
                         st["js_entries_removed"]))
            else:
                print("  结果: %s -> %s，节省 %s；JS 分卷删除 %d 个，JS 条目剔除 %d 个"
                      % (_fmt_mb(st["old_size"]), _fmt_mb(st["new_size"]),
                         _fmt_mb(st["saved_bytes"]),
                         st["js_only_volumes_removed"],
                         st["js_entries_removed"]))
            for v in st.get("volumes", []):
                if v["orig"] != v["final"]:
                    print(f"  重编号: {v['orig']} -> {v['final']}")
            ok += 1
        except Exception as e:
            bad += 1
            print(f"  失败：{type(e).__name__}: {e}", file=sys.stderr)
    print(f"\n完成：成功 {ok}，异常/警告 {bad}，跳过 {skipped}。")
    return 0 if bad == 0 else 1


def _cmd_slim(args):
    return _run_slim(args.paths, args.out, args.in_place, args.overwrite,
                     args.dry_run, args.quiet)


def _run_noaudio(paths, out_root=None, overwrite=False, dry_run=False,
                 quiet=False):
    files = find_mdx(paths)
    if not files:
        print("未找到 .mdx 文件。", file=sys.stderr)
        return 1
    print(f"找到 {len(files)} 本词典；功能：生成无音频版本 (noaudio)")
    ok = bad = skipped = 0
    used_out = set()
    for i, mdx in enumerate(files, 1):
        out_dir = default_variant_dir(mdx, "_无音频", out_root)
        key = str(out_dir).lower()
        if key in used_out:
            out_dir = out_dir.with_name(out_dir.name + "_" + mdx.stem)
            key = str(out_dir).lower()
        used_out.add(key)
        print(f"\n[{i}/{len(files)}] {mdx}")
        print(f"  -> {out_dir}")
        if out_dir.exists() and not overwrite:
            print("  输出目录已存在，跳过（使用 --overwrite 覆盖）。")
            skipped += 1
            continue
        if dry_run:
            print("  dry-run：不写出。")
        try:
            st = make_noaudio_directory(
                str(mdx.parent), mdx.stem, out_dir=str(out_dir),
                overwrite=overwrite, dry_run=dry_run, verbose=not quiet)
            if dry_run:
                print("  计划: 记录 %d，将修改 %d，移除音频锚点 %d；音频分卷删除 %d 个"
                      % (st.get("records", 0), st.get("records_modified", 0),
                         st.get("audio_anchors_removed", 0),
                         st.get("audio_only_volumes_removed", 0)))
            else:
                print("  结果: 记录 %d，修改 %d，移除音频锚点 %d；音频分卷删除 %d 个，"
                      "输出 %s"
                      % (st.get("records", 0), st.get("records_modified", 0),
                         st.get("audio_anchors_removed", 0),
                         st.get("audio_only_volumes_removed", 0),
                         _fmt_mb(st.get("new_size", 0))))
            ok += 1
        except Exception as e:
            bad += 1
            print(f"  失败：{type(e).__name__}: {e}", file=sys.stderr)
    print(f"\n完成：成功 {ok}，异常/警告 {bad}，跳过 {skipped}。")
    return 0 if bad == 0 else 1


def _cmd_noaudio(args):
    return _run_noaudio(args.paths, args.out, args.overwrite,
                        args.dry_run, args.quiet)


def _run_mdd_normalize(paths, out_root=None, in_place=False, overwrite=False,
                       dry_run=False, quiet=False):
    files = find_mdx(paths)
    if not files:
        print("未找到 .mdx 文件。", file=sys.stderr)
        return 1
    print(f"找到 {len(files)} 本词典；功能：规范化 MDD 头 (mdd-normalize)")
    ok = bad = skipped = 0
    used_out = set()
    for i, mdx in enumerate(files, 1):
        out_dir = None if in_place else default_variant_dir(mdx, "_mdd", out_root)
        print(f"\n[{i}/{len(files)}] {mdx}")
        if in_place:
            print("  原地规范化：直接重写源目录中头部不标准的 MDD")
        else:
            key = str(out_dir).lower()
            if key in used_out:
                out_dir = out_dir.with_name(out_dir.name + "_" + mdx.stem)
                key = str(out_dir).lower()
            used_out.add(key)
            print(f"  -> {out_dir}")
            if out_dir.exists() and not overwrite:
                print("  输出目录已存在，跳过（使用 --overwrite 覆盖）。")
                skipped += 1
                continue
        if dry_run:
            print("  dry-run：不写出。")
        try:
            st = normalize_mdd_directory(
                str(mdx.parent), mdx.stem,
                out_dir=None if in_place else str(out_dir),
                in_place=in_place, overwrite=overwrite,
                dry_run=dry_run, verbose=not quiet)
            if dry_run:
                print("  计划: MDD %d 个，非标准头 %d 个（%s）"
                      % (st["parts"], len(st["nonstandard_parts"]),
                         ", ".join(st["nonstandard_parts"]) or "无"))
            else:
                print("  结果: MDD %d 个，规范化 %d 个（%s），%s -> %s"
                      % (st["parts"], len(st["normalized_parts"]),
                         ", ".join(st["normalized_parts"]) or "无",
                         _fmt_mb(st["old_size"]), _fmt_mb(st["new_size"])))
            ok += 1
        except Exception as e:
            bad += 1
            print(f"  失败：{type(e).__name__}: {e}", file=sys.stderr)
    print(f"\n完成：成功 {ok}，异常/警告 {bad}，跳过 {skipped}。")
    return 0 if bad == 0 else 1


def _cmd_mdd_normalize(args):
    return _run_mdd_normalize(args.paths, args.out, args.in_place,
                              args.overwrite, args.dry_run, args.quiet)


def _cmd_fix(args):
    return _run_fix(args.paths, args.mode, args.out, args.overwrite,
                    args.dry_run, not args.no_audit, args.quiet,
                    getattr(args, "css_extra", None) or (),
                    getattr(args, "report_csv", None))


def _run_rename(paths, dry_run=False, report=None):
    print("功能：按 MDX 标题重命名词典文件夹与配套文件 (rename)")
    entries = rename_dictionaries(paths, dry_run=dry_run, report=report)
    if not entries:
        print("未找到 .mdx 文件。", file=sys.stderr)
        return 1
    print(f"发现 {len(entries)} 本词典")
    counts = {"ok": 0, "already_named": 0, "would_rename": 0, "problem": 0}
    for i, entry in enumerate(entries, 1):
        status = entry["status"]
        problem = bool(entry.get("problem"))
        print(f"\n[{i}/{len(entries)}] {entry['old_dir']}")
        if status == "already_named":
            counts["already_named"] += 1
            print("  已是词典原名，无需修改。")
        elif status == "would_rename":
            counts["would_rename"] += 1
            print(f"  dry-run：将重命名为 {entry['new_dir']}")
            print(f"  将重命名文件 {len(entry['files'])} 个：")
            for src, dst in entry["files"]:
                print(f"    {src} -> {dst}")
        elif status == "ok":
            counts["ok"] += 1
            print(f"  -> {entry['new_dir']}")
            print(f"  重命名文件 {len(entry['files'])} 个：")
            for src, dst in entry["files"]:
                print(f"    {src} -> {dst}")
        elif status == "multi_mdx":
            print("  跳过：目录内有多个 .mdx 文件，无法确定唯一词典名。")
        elif status == "target_exists":
            print(f"  跳过：目标目录已存在 {entry['new_dir']}")
        elif status == "read_error":
            print(f"  失败：无法读取 MDX 头部：{entry.get('error', '')}")
        else:
            print(f"  失败：{status}")
        if problem:
            counts["problem"] += 1
    print(
        f"\n完成：重命名 {counts['ok']}，已符合 {counts['already_named']}，"
        f"计划 {counts['would_rename']}，问题 {counts['problem']}。"
    )
    if report:
        print(f"对照表：{report}")
    return 0 if counts["problem"] == 0 else 1


def _cmd_rename(args):
    return _run_rename(args.paths, args.dry_run, args.report)


def _cmd_audit(args):
    files = find_mdx(args.paths)
    if not files:
        print("未找到 .mdx 文件。", file=sys.stderr)
        return 1
    problems = 0
    report_rows = []
    for mdx in files:
        try:
            result = audit_mdx(str(mdx), str(mdx.parent), str(mdx.parent))
            bad = _bad(result, "full") if getattr(args, "strict", False) else _bad(result)
            problems += 1 if bad else 0
            print(f"{'!!' if bad else 'ok'} {mdx}")
            print("   ", _summary(result))
            for target, count in sorted(
                    result.get("missing_resource_counts", {}).items()):
                report_rows.append((str(mdx), "resource", target, count))
            for target, count in sorted(
                    result.get("missing_entry_href_counts", {}).items()):
                report_rows.append((str(mdx), "entry_target", target, count))
            for name in result.get("mdd_nonstandard_headers", []):
                report_rows.append((str(mdx), "mdd_header",
                                    name, result.get("mdd_encrypted_values", {}).get(name, "")))
        except Exception as e:
            problems += 1
            print(f"!! {mdx}: {type(e).__name__}: {e}", file=sys.stderr)
    report_csv = getattr(args, "report_csv", None)
    if report_csv:
        _write_report_csv(report_csv, report_rows)
        print(f"报告：{report_csv}（{len(report_rows)} 行）")
    return 0 if problems == 0 else 1


def _cmd_modes(args):
    print(_mode_help())
    return 0


def _interactive():
    print(BANNER)
    print("=" * 50)
    print("提示：词典瘦身请用 `mdfix.py slim`，无音频版本请用 `mdfix.py noaudio`，"
          "按 MDX 标题重命名请用 `mdfix.py rename`，MDD 头规范化请用 "
          "`mdfix.py mdd-normalize`。")
    raw = input("词典位置（.mdx 文件或包含词典的目录，可输入多个用 ; 分隔）：").strip()
    if not raw:
        print("未输入路径。")
        return 1
    paths = [p.strip().strip('"') for p in raw.split(";") if p.strip()]
    print("\n修复模式：")
    print(_mode_help())
    choice = input(f"选择模式 [1={MODES['full'].label}]：").strip() or "1"
    try:
        mode_key = MODE_ORDER[int(choice) - 1]
    except (ValueError, IndexError):
        print("无效选择。")
        return 1
    if mode_key == "audit":
        return _cmd_audit(argparse.Namespace(paths=paths))
    out_raw = input("输出根目录（回车则输出到各词典目录旁）：").strip().strip('"')
    out_root = out_raw or None
    answer = input("开始处理？[Y/n]：").strip().lower()
    if answer not in ("", "y", "yes"):
        print("已取消。")
        return 0
    return _run_fix(paths, mode_key, out_root)


def build_parser():
    ap = argparse.ArgumentParser(
        prog="mdfix",
        description="批量修复 MDX 词典的索引、空白查询、内部链接与样式问题。",
    )
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="command")

    p = sub.add_parser("fix", help="修复 MDX 词典")
    p.add_argument("paths", nargs="+", help=".mdx 文件或包含词典的目录")
    p.add_argument("--mode", default="full", choices=MODE_ORDER,
                   help="修复模式（默认 full）")
    p.add_argument("--out", default=None, help="批量输出根目录")
    p.add_argument("--overwrite", action="store_true", help="覆盖已存在的输出目录")
    p.add_argument("--dry-run", action="store_true", help="只显示计划，不写出")
    p.add_argument("--no-audit", action="store_true", help="转换后不做校验")
    p.add_argument("--css-extra", nargs="*", default=None,
                   help="额外合并进 <词典名>.css 的源目录 CSS 文件名")
    p.add_argument("--report-csv", default=None,
                   help="输出未解析/被转成纯文本的链接及缺失资源报告 CSV")
    p.add_argument("--quiet", action="store_true", help="减少转换日志")
    p.set_defaults(func=_cmd_fix)

    p = sub.add_parser("audit", help="校验 MDX（不写出）")
    p.add_argument("paths", nargs="+", help=".mdx 文件或目录")
    p.add_argument("--strict", action="store_true",
                   help="按 full 模式标准检查 unsafe/遗留 /word/ 与 mk-link 链接")
    p.add_argument("--report-csv", default=None,
                   help="把缺失资源、缺失 entry 目标、非标准 MDD 头写入 CSV")
    p.set_defaults(func=_cmd_audit)

    p = sub.add_parser(
        "slim", help="词典瘦身：删除纯 JS 分卷并剔除主 MDD 中的全部 .js 条目")
    p.add_argument("paths", nargs="+", help=".mdx 文件或包含词典的目录")
    p.add_argument("--out", default=None,
                   help="输出根目录（默认在词典旁生成 <词典名>_slim）")
    p.add_argument("--in-place", action="store_true",
                   help="原地修改源词典目录的 MDD 分卷")
    p.add_argument("--overwrite", action="store_true",
                   help="覆盖已存在的输出目录")
    p.add_argument("--dry-run", action="store_true", help="只显示计划，不写出")
    p.add_argument("--quiet", action="store_true", help="减少处理日志")
    p.set_defaults(func=_cmd_slim)

    p = sub.add_parser(
        "noaudio", help="无音频版本：生成 <词典名>_无音频（移除音频分卷与音频锚点）")
    p.add_argument("paths", nargs="+", help=".mdx 文件或包含词典的目录")
    p.add_argument("--out", default=None,
                   help="输出根目录（默认在词典旁生成 <词典名>_无音频）")
    p.add_argument("--overwrite", action="store_true",
                   help="覆盖已存在的输出目录")
    p.add_argument("--dry-run", action="store_true", help="只显示计划，不写出")
    p.add_argument("--quiet", action="store_true", help="减少处理日志")
    p.set_defaults(func=_cmd_noaudio)

    p = sub.add_parser(
        "mdd-normalize",
        help="规范化 MDD 头：把 Encrypted 非 No/0 的 MDD 重打包为标准头")
    p.add_argument("paths", nargs="+", help=".mdx 文件或包含词典的目录")
    p.add_argument("--out", default=None,
                   help="输出根目录（默认在词典旁生成 <词典名>_mdd）")
    p.add_argument("--in-place", action="store_true",
                   help="原地重写源词典目录中的非标准 MDD")
    p.add_argument("--overwrite", action="store_true",
                   help="覆盖已存在的输出目录")
    p.add_argument("--dry-run", action="store_true", help="只显示计划，不写出")
    p.add_argument("--quiet", action="store_true", help="减少处理日志")
    p.set_defaults(func=_cmd_mdd_normalize)

    p = sub.add_parser(
        "rename", help="按 MDX 标题重命名词典文件夹与配套文件（MDX/MDD/CSS/图标）")
    p.add_argument("paths", nargs="+",
                   help=".mdx 文件、词典目录或包含多本词典的目录")
    p.add_argument("--dry-run", action="store_true",
                   help="只显示计划，不修改文件")
    p.add_argument("--report", default=None,
                   help="写出重命名对照 CSV（UTF-8-SIG）")
    p.set_defaults(func=_cmd_rename)

    p = sub.add_parser("modes", help="列出修复模式")
    p.set_defaults(func=_cmd_modes)
    return ap


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        return _interactive()
    args = build_parser().parse_args(argv)
    if not getattr(args, "func", None):
        build_parser().print_help()
        return 1
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
