"""Create a no-audio copy of a dictionary (``<词典名>_无音频``).

The original dictionary is never modified.  The no-audio output contains:

* the MDX with audio anchors / audio placeholders removed from articles
  (all other records stay byte-for-byte identical);
* no audio-only MDD volumes and no audio entries in kept volumes;
* the remaining numbered MDD volumes renumbered contiguously;
* companion files (CSS/icon/settings) hardlinked or copied, plus a
  ``<output folder>.css`` mirror for EBWin4's per-directory CSS hook.
"""
import collections
import os
import re
import shutil
import tempfile

from mdict_utils.base.readmdict import MDX, MDD
from mdict_utils.writer import MDictWriter

from .mdd import (is_audio_key, link_or_copy, list_mdd_parts, mdd_key_stats,
                  needs_header_normalize, repack_mdd)

RE_AUDIO_ANCHOR = re.compile(
    r'<a\b[^>]*href=["\']sound://[^"\']*["\'][^>]*>.*?</a\s*>', re.S | re.I)
RE_AUDIO_TAG = re.compile(r'<audio\b[^>]*>.*?</audio\s*>', re.S | re.I)
RE_AUDIO_STOP = re.compile(
    r'<span\b[^>]*class="[^"]*\baudio-stop-button\b[^"]*"[^>]*>.*?</span\s*>',
    re.S | re.I)
# Audio fallback placeholder: span with "unavailable" title containing an <img>
# (not ordinary unavailable-text spans without an image).
RE_AUDIO_UNAVAIL = re.compile(
    r'<span\b[^>]*title="Referenced target unavailable in the source package"'
    r'[^>]*>(?:(?!</?span\b).)*?<img\b[^>]*>(?:(?!</?span\b).)*?</span\s*>',
    re.S | re.I)
RE_AUDIO_WRAP_EMPTY = re.compile(
    r'<span\b[^>]*class="[^"]*\bmk-audio\b[^"]*"[^>]*>\s*</span\s*>',
    re.S | re.I)
RE_AUDIO_PLAY_WRAP = re.compile(
    r'<span\b[^>]*class="[^"]*\baudio-play-button\b[^"]*"[^>]*>\s*</span\s*>',
    re.S | re.I)

AUDIO_TOKENS = (b"sound://", b"mk-audio", b"audio-stop-button",
                b"audio-play-button", b"<audio")
FORBIDDEN_TEXT = ("sound://", "mk-audio", "audio-stop-button",
                  "audio-play-button")


def strip_audio_markup(s):
    """Remove audio controls from one HTML record; return (new_s, stats)."""
    st = collections.Counter()
    n = len(RE_AUDIO_ANCHOR.findall(s))
    st["anchors"] = n
    s = RE_AUDIO_ANCHOR.sub("", s)
    n2 = len(RE_AUDIO_TAG.findall(s))
    st["audio_tags"] = n2
    s = RE_AUDIO_TAG.sub("", s)
    s = RE_AUDIO_STOP.sub("", s)
    s = RE_AUDIO_UNAVAIL.sub("", s)
    s = RE_AUDIO_WRAP_EMPTY.sub("", s)
    s = RE_AUDIO_PLAY_WRAP.sub("", s)
    return s, st


def _scan_mdx(mdx_path):
    m = MDX(mdx_path)
    stats = collections.Counter()
    for _k, v in m.items():
        stats["records"] += 1
        if any(tok in v for tok in AUDIO_TOKENS):
            s, st = strip_audio_markup(v.decode("utf-8", "replace"))
            stats["records_modified"] += 1
            stats["audio_anchors_removed"] += st["anchors"] + st["audio_tags"]
            if any(tok in s for tok in FORBIDDEN_TEXT):
                stats["residual_audio_records"] += 1
        else:
            stats["records_unchanged"] += 1
    return stats


def _write_noaudio_mdx(src_mdx, dst_mdx):
    m = MDX(src_mdx)
    header = {k.decode("utf-8", "replace"): v.decode("utf-8", "replace")
              for k, v in m.header.items()}
    stats = collections.Counter()
    tmpdir = tempfile.mkdtemp(prefix="mdxfix-noaudio-")
    try:
        blob = os.path.join(tmpdir, "records.bin")
        items = []
        with open(blob, "wb") as f:
            for k, v in m.items():
                vb = v if isinstance(v, bytes) else v.encode("utf-8")
                stats["records"] += 1
                if any(tok in vb for tok in AUDIO_TOKENS):
                    s, st = strip_audio_markup(vb.decode("utf-8"))
                    stats["records_modified"] += 1
                    stats["audio_anchors_removed"] += st["anchors"] + st["audio_tags"]
                    if any(tok in s for tok in FORBIDDEN_TEXT):
                        stats["residual_audio_records"] += 1
                    vb = s.encode("utf-8")
                else:
                    stats["records_unchanged"] += 1
                pos = f.tell()
                f.write(vb)
                f.write(b"\0")
                items.append({"key": k.decode("utf-8"), "pos": pos,
                              "path": blob, "size": len(vb) + 1})
        w = MDictWriter(
            items,
            title=header.get("Title", os.path.splitext(os.path.basename(src_mdx))[0]),
            description=header.get("Description", ""),
            encoding="UTF-8", version="2.0",
            key_size=128 * 1024, record_size=512 * 1024)
        with open(dst_mdx, "wb") as f:
            w.write(f)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return stats


def _audio_plan(src_dir, stem):
    kept = []
    removed = []
    next_part = 1
    for part, name in list_mdd_parts(src_dir, stem):
        path = os.path.join(src_dir, name)
        entries, _js, audio = mdd_key_stats(path)
        size = os.path.getsize(path)
        if entries and audio == entries:
            removed.append({"filename": name, "part": part, "entries": entries,
                            "size": size, "reason": "audio-only",
                            "audio_entries": audio})
            continue
        if part == 0:
            final_name = stem + ".mdd"
        else:
            final_name = "%s.%d.mdd" % (stem, next_part)
            next_part += 1
        needs_norm = needs_header_normalize(path)
        kept.append({
            "orig_name": name,
            "final_name": final_name,
            "part": part,
            "src_path": path,
            "entries": entries,
            "audio_entries": audio,
            "header_normalize": needs_norm,
            "action": "repack" if (audio or needs_norm) else "keep",
            "old_size": size,
            "new_size": size,
        })
    return kept, removed


def _dir_size(directory):
    total = 0
    for name in os.listdir(directory):
        p = os.path.join(directory, name)
        if os.path.isfile(p):
            total += os.path.getsize(p)
    return total


def _verify_noaudio_output(out_dir, stem):
    problem = collections.Counter()
    for _part, name in list_mdd_parts(out_dir, stem):
        entries, _js, audio = mdd_key_stats(os.path.join(out_dir, name))
        if entries and audio == entries:
            problem["audio_only_volumes"] += 1
        problem["audio_entries"] += audio
    return problem


def make_noaudio_directory(src_dir, stem=None, out_dir=None, out_root=None,
                           overwrite=False, dry_run=False, verbose=False,
                           verify=True):
    """Create ``<词典名>_无音频`` from *src_dir* without modifying the source."""
    src_dir = os.path.abspath(src_dir)
    if stem is None:
        stem = os.path.basename(src_dir)
    if out_dir is None:
        base = os.path.basename(src_dir) + "_无音频"
        out_dir = os.path.join(out_root or os.path.dirname(src_dir), base)
    out_dir = os.path.abspath(out_dir)
    if os.path.normcase(src_dir) == os.path.normcase(out_dir):
        raise ValueError("no-audio output must differ from source directory")
    src_mdx = os.path.join(src_dir, stem + ".mdx")
    if not os.path.isfile(src_mdx):
        raise FileNotFoundError(src_mdx)
    kept, removed = _audio_plan(src_dir, stem)
    stats = {
        "src_dir": src_dir,
        "out_dir": out_dir,
        "stem": stem,
        "old_size": _dir_size(src_dir),
        "audio_only_volumes_removed": len(removed),
        "volumes_removed": [dict(r) for r in removed],
        "audio_entries_in_kept_volumes": sum(v["audio_entries"] for v in kept),
        "volumes": [{
            "orig": v["orig_name"], "final": v["final_name"],
            "action": v["action"], "entries": v["entries"],
            "audio_entries": v["audio_entries"],
        } for v in kept],
        "records": 0, "records_modified": 0, "records_unchanged": 0,
        "audio_anchors_removed": 0, "residual_audio_records": 0,
    }
    if dry_run:
        md = _scan_mdx(src_mdx)
        stats.update(dict(md))
        return stats
    if os.path.exists(out_dir):
        if not overwrite:
            raise FileExistsError(out_dir)
        shutil.rmtree(out_dir)
    os.makedirs(out_dir)
    stats.update(dict(_write_noaudio_mdx(src_mdx, os.path.join(out_dir, stem + ".mdx"))))

    stem_parts = {v["orig_name"] for v in kept} | {r["filename"] for r in removed}
    for name in sorted(os.listdir(src_dir)):
        sp = os.path.join(src_dir, name)
        if not os.path.isfile(sp) or name == stem + ".mdx" or name in stem_parts:
            continue
        link_or_copy(sp, os.path.join(out_dir, name))
    for v in kept:
        dst = os.path.join(out_dir, v["final_name"])
        if v["action"] == "repack":
            r = repack_mdd(v["src_path"], dst, is_audio_key, force=True)
            if r["kept"] <= 0:
                if os.path.exists(dst):
                    os.remove(dst)
                v["skip"] = True
                continue
            v["new_size"] = r["new_size"]
        else:
            v["new_size"] = os.path.getsize(v["src_path"])
            link_or_copy(v["src_path"], dst)
    kept = [v for v in kept if not v.get("skip")]
    stats["volumes"] = [{
        "orig": v["orig_name"], "final": v["final_name"],
        "action": v["action"], "entries": v["entries"],
        "audio_entries": v["audio_entries"],
    } for v in kept]
    # EBWin4 per-directory CSS hook: mirror <stem>.css as <folder>.css
    stem_css = os.path.join(out_dir, stem + ".css")
    folder_css = os.path.join(out_dir, os.path.basename(out_dir) + ".css")
    if os.path.isfile(stem_css) and not os.path.exists(folder_css):
        link_or_copy(stem_css, folder_css)
        stats["folder_css_added"] = True
    problem = _verify_noaudio_output(out_dir, stem)
    stats["output_audio_entries"] = problem.get("audio_entries", 0)
    stats["output_audio_only_volumes"] = problem.get("audio_only_volumes", 0)
    if verify:
        md = _scan_mdx(os.path.join(out_dir, stem + ".mdx"))
        stats["output_residual_audio_records"] = md.get("residual_audio_records", 0)
        if md.get("residual_audio_records", 0):
            raise RuntimeError("audio markup remains in no-audio MDX")
    if stats.get("residual_audio_records", 0):
        raise RuntimeError("audio markup remains in no-audio MDX")
    stats["new_size"] = _dir_size(out_dir)
    stats["saved_bytes"] = stats["old_size"] - stats["new_size"]
    if verbose:
        print("    noaudio %s -> %s: anchors removed=%d, records modified=%d, "
              "audio volumes removed=%d, output %.2fMB"
              % (os.path.basename(src_dir), os.path.basename(out_dir),
                 stats["audio_anchors_removed"], stats["records_modified"],
                 stats["audio_only_volumes_removed"], stats["new_size"] / 1e6),
              flush=True)
    return stats
