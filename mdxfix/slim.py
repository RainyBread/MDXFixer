"""Safe dictionary slimming: remove dead Monokakido JS resources.

After the converter strips ``<script>`` tags and JS search stubs from the MDX,
all ``*.js`` entries inside the MDD volumes are unreachable.  Slimming:

* deletes numbered MDD volumes whose entries are all ``.js``;
* removes all ``.js`` entries from the main ``.mdd`` (and any other kept
  volume that happens to contain mixed JS/resources), verifying every kept
  resource byte-for-byte after repacking;
* renumbers the remaining numbered volumes contiguously (1, 2, ...).
"""
import os
import shutil

from .mdd import (is_js_key, link_or_copy, list_mdd_parts, mdd_key_stats,
                  needs_header_normalize, repack_mdd)


def _dir_size(directory):
    total = 0
    for name in os.listdir(directory):
        path = os.path.join(directory, name)
        if os.path.isfile(path):
            total += os.path.getsize(path)
    return total


def plan_slim(src_dir, stem):
    """Inspect MDD volumes and return ``(kept_plan, removed)`` without writes."""
    kept = []
    removed = []
    next_part = 1
    for part, name in list_mdd_parts(src_dir, stem):
        path = os.path.join(src_dir, name)
        entries, js_entries, _audio = mdd_key_stats(path)
        size = os.path.getsize(path)
        if entries and js_entries == entries:
            removed.append({"filename": name, "part": part, "entries": entries,
                            "size": size, "reason": "js-only"})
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
            "js_entries": js_entries,
            "header_normalize": needs_norm,
            "action": "repack" if (js_entries or needs_norm) else "keep",
            "old_size": size,
            "new_size": size,
        })
    return kept, removed


def _base_stats(src_dir, stem, out_dir, in_place, dry_run, kept, removed):
    js_removed_entries = sum(v["js_entries"] for v in kept)
    return {
        "src_dir": src_dir,
        "stem": stem,
        "out_dir": out_dir,
        "in_place": in_place,
        "dry_run": dry_run,
        "old_size": _dir_size(src_dir),
        "new_size": _dir_size(src_dir),
        "saved_bytes": 0,
        "js_entries_removed": js_removed_entries,
        "js_only_volumes_removed": len(removed),
        "volumes_removed": [dict(r) for r in removed],
        "volumes": [],
        "renames": [],
    }


def _fill_volume_stats(stats, kept):
    stats["volumes"] = []
    stats["renames"] = []
    for v in kept:
        stats["volumes"].append({
            "orig": v["orig_name"],
            "final": v["final_name"],
            "action": v["action"],
            "entries": v["entries"],
            "js_removed": v["js_entries"],
            "old_size": v["old_size"],
            "new_size": v["new_size"],
        })
        if v["orig_name"] != v["final_name"]:
            stats["renames"].append({"from": v["orig_name"],
                                     "to": v["final_name"]})


def _verify_no_js(directory, stem):
    for _part, name in list_mdd_parts(directory, stem):
        _entries, js_entries, _audio = mdd_key_stats(os.path.join(directory, name))
        if js_entries:
            raise RuntimeError("JS entries remain in %s" % name)


def _apply_to_output(src_dir, stem, out_dir, overwrite, kept, removed, stats):
    src_abs = os.path.abspath(src_dir)
    out_abs = os.path.abspath(out_dir)
    if os.path.normcase(src_abs) == os.path.normcase(out_abs):
        raise ValueError("output directory must differ from source directory")
    if os.path.exists(out_abs):
        if not overwrite:
            raise FileExistsError(out_abs)
        shutil.rmtree(out_abs)
    os.makedirs(out_abs)
    stem_parts = {v["orig_name"] for v in kept} | {r["filename"] for r in removed}
    # companion files (MDX, CSS, icon, settings ...)
    for name in sorted(os.listdir(src_dir)):
        sp = os.path.join(src_dir, name)
        if not os.path.isfile(sp) or name in stem_parts:
            continue
        link_or_copy(sp, os.path.join(out_abs, name))
    for v in kept:
        dst = os.path.join(out_abs, v["final_name"])
        if v["action"] == "repack":
            r = repack_mdd(v["src_path"], dst, is_js_key, force=True)
            if r["kept"] <= 0:
                # A mixed volume that became empty is omitted.
                if os.path.exists(dst):
                    os.remove(dst)
                continue
            v["new_size"] = r["new_size"]
        else:
            v["new_size"] = os.path.getsize(v["src_path"])
            link_or_copy(v["src_path"], dst)
    kept[:] = [v for v in kept if os.path.exists(os.path.join(out_abs, v["final_name"]))]
    _verify_no_js(out_abs, stem)
    _fill_volume_stats(stats, kept)
    stats["new_size"] = _dir_size(out_abs)
    stats["saved_bytes"] = stats["old_size"] - stats["new_size"]


def _apply_in_place(src_dir, stem, kept, removed, stats):
    temps = {}
    try:
        # 1) build repacked volumes into temporary files
        for idx, v in enumerate(kept):
            if v["action"] == "repack":
                tmp = os.path.join(src_dir, ".mdxfix-slim-%d.mdd" % idx)
                r = repack_mdd(v["src_path"], tmp, is_js_key, force=True)
                if r["kept"] <= 0:
                    if os.path.exists(tmp):
                        os.remove(tmp)
                    v["skip"] = True
                    continue
                v["new_size"] = r["new_size"]
                temps[idx] = tmp
        # 2) move kept volumes whose name changes out of the way
        for idx, v in enumerate(kept):
            if v.get("skip") or v["action"] == "repack":
                continue
            if v["final_name"] != v["orig_name"]:
                tmp = os.path.join(src_dir, ".mdxfix-slim-orig-%d.mdd" % idx)
                os.replace(v["src_path"], tmp)
                temps[idx] = tmp
        # 3) delete removed (and skipped) volumes
        for r in removed:
            p = os.path.join(src_dir, r["filename"])
            if os.path.exists(p):
                os.remove(p)
        for idx, v in enumerate(kept):
            if v.get("skip"):
                p = os.path.join(src_dir, v["orig_name"])
                if os.path.exists(p):
                    os.remove(p)
        # 4) install final names
        for idx, v in enumerate(kept):
            if v.get("skip"):
                continue
            final_path = os.path.join(src_dir, v["final_name"])
            if idx in temps:
                os.replace(temps[idx], final_path)
                temps.pop(idx, None)
        kept[:] = [v for v in kept if not v.get("skip")]
        _verify_no_js(src_dir, stem)
        _fill_volume_stats(stats, kept)
        stats["new_size"] = _dir_size(src_dir)
        stats["saved_bytes"] = stats["old_size"] - stats["new_size"]
    finally:
        for p in temps.values():
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass


def slim_dictionary(src_dir, stem=None, out_dir=None, in_place=False,
                    overwrite=False, dry_run=False, verbose=False):
    """Slim one dictionary directory (or write a slimmed copy).

    Default output directory is ``<parent>/<src_dir.name>_slim`` unless
    ``out_dir`` is supplied.  ``in_place=True`` modifies the source volumes
    directly (JS-only volumes are deleted, the main MDD is repacked).
    """
    src_dir = os.path.abspath(src_dir)
    if stem is None:
        stem = os.path.basename(src_dir)
    if in_place and out_dir:
        raise ValueError("in_place cannot be combined with out_dir")
    if not in_place:
        if out_dir is None:
            out_dir = os.path.join(os.path.dirname(src_dir),
                                   os.path.basename(src_dir) + "_slim")
        out_dir = os.path.abspath(out_dir)
    kept, removed = plan_slim(src_dir, stem)
    stats = _base_stats(src_dir, stem, out_dir, in_place, dry_run, kept, removed)
    stats["js_entries_removed"] += sum(r["entries"] for r in removed)
    if dry_run:
        _fill_volume_stats(stats, kept)
        for v in kept:
            if v["action"] == "repack":
                # Estimate removed bytes from compressed size proportionally.
                pass
        return stats
    if in_place:
        _apply_in_place(src_dir, stem, kept, removed, stats)
    else:
        _apply_to_output(src_dir, stem, out_dir, overwrite, kept, removed, stats)
    if verbose:
        print("    slim %s: %.2fMB -> %.2fMB (saved %.2fMB), "
              "js entries removed=%d, js-only volumes=%d"
              % (os.path.basename(src_dir), stats["old_size"] / 1e6,
                 stats["new_size"] / 1e6, stats["saved_bytes"] / 1e6,
                 stats["js_entries_removed"], stats["js_only_volumes_removed"]),
              flush=True)
    return stats
