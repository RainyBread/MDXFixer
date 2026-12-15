"""Normalize non-standard MDD headers (for example ``Encrypted="2"``).

EBWin4 refuses to load MDD files whose header declares ``Encrypted="2"``
(key-info block encryption) even when all entries are plain images/audio.
Repacking the MDD with ``mdict_utils`` writes a standard
``Encrypted="No"`` header while preserving every entry byte-for-byte (each
kept entry is verified by MD5 in :func:`mdxfix.mdd.repack_mdd`).
"""
import os
import shutil

from .mdd import (is_standard_encrypted, link_or_copy, list_mdd_parts,
                  mdd_encrypted_value, needs_header_normalize, repack_mdd)


def _dir_size(directory):
    total = 0
    for name in os.listdir(directory):
        path = os.path.join(directory, name)
        if os.path.isfile(path):
            total += os.path.getsize(path)
    return total


def plan_mdd_normalize(src_dir, stem):
    """Return per-volume header inspection and the subset needing rewrite."""
    parts = []
    nonstandard = []
    for part, name in list_mdd_parts(src_dir, stem):
        path = os.path.join(src_dir, name)
        enc = mdd_encrypted_value(path)
        need = not is_standard_encrypted(enc)
        parts.append({
            "filename": name,
            "part": part,
            "path": path,
            "encrypted": enc,
            "normalize": need,
            "size": os.path.getsize(path),
        })
        if need:
            nonstandard.append(name)
    return parts, nonstandard


def normalize_mdd_directory(src_dir, stem=None, out_dir=None, in_place=False,
                            overwrite=False, dry_run=False, verbose=False):
    """Rewrite non-standard MDD headers in one dictionary directory.

    Default output is ``<src_dir>_mdd``; ``in_place=True`` rewrites the source
    volumes atomically through temporary files.  Standard volumes are linked
    or copied unchanged when producing an output directory.
    """
    src_dir = os.path.abspath(src_dir)
    if stem is None:
        stem = os.path.basename(src_dir)
    if in_place and out_dir:
        raise ValueError("in_place cannot be combined with out_dir")
    parts, nonstandard = plan_mdd_normalize(src_dir, stem)
    if not in_place:
        if out_dir is None:
            out_dir = os.path.join(os.path.dirname(src_dir),
                                   os.path.basename(src_dir) + "_mdd")
        out_dir = os.path.abspath(out_dir)
        if os.path.normcase(src_dir) == os.path.normcase(out_dir):
            raise ValueError("output directory must differ from source directory")
    else:
        out_dir = src_dir
    stats = {
        "src_dir": src_dir,
        "out_dir": out_dir,
        "stem": stem,
        "in_place": in_place,
        "dry_run": dry_run,
        "old_size": _dir_size(src_dir),
        "new_size": _dir_size(src_dir),
        "parts": len(parts),
        "nonstandard_parts": list(nonstandard),
        "normalized_parts": [],
        "volumes": [{
            "filename": p["filename"],
            "encrypted": p["encrypted"],
            "normalize": p["normalize"],
            "old_size": p["size"],
            "new_size": p["size"],
        } for p in parts],
    }
    if dry_run:
        return stats
    if in_place:
        for p in parts:
            if not p["normalize"]:
                continue
            tmp = p["path"] + ".mddnorm.tmp"
            if os.path.exists(tmp):
                os.remove(tmp)
            try:
                repack_mdd(p["path"], tmp, lambda _key: False, force=True)
                os.replace(tmp, p["path"])
            finally:
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
            stats["normalized_parts"].append(p["filename"])
            new_size = os.path.getsize(p["path"])
            for v in stats["volumes"]:
                if v["filename"] == p["filename"]:
                    v["new_size"] = new_size
            if needs_header_normalize(p["path"]):
                raise RuntimeError(
                    "MDD header still non-standard after repack: %s" % p["path"])
        stats["new_size"] = _dir_size(src_dir)
    else:
        if os.path.exists(out_dir):
            if not overwrite:
                raise FileExistsError(out_dir)
            shutil.rmtree(out_dir)
        os.makedirs(out_dir)
        mdd_names = {p["filename"] for p in parts}
        for name in sorted(os.listdir(src_dir)):
            src_path = os.path.join(src_dir, name)
            if not os.path.isfile(src_path) or name in mdd_names:
                continue
            link_or_copy(src_path, os.path.join(out_dir, name))
        for p in parts:
            dst = os.path.join(out_dir, p["filename"])
            if p["normalize"]:
                repack_mdd(p["path"], dst, lambda _key: False, force=True)
                stats["normalized_parts"].append(p["filename"])
                if needs_header_normalize(dst):
                    raise RuntimeError(
                        "MDD header still non-standard after repack: %s" % dst)
            else:
                link_or_copy(p["path"], dst)
            new_size = os.path.getsize(dst)
            for v in stats["volumes"]:
                if v["filename"] == p["filename"]:
                    v["new_size"] = new_size
        stats["new_size"] = _dir_size(out_dir)
    if verbose:
        print("    mdd-normalize %s: %d volumes, normalized %d (%s)"
              % (os.path.basename(src_dir), len(parts),
                 len(stats["normalized_parts"]),
                 ", ".join(stats["normalized_parts"]) or "none"),
              flush=True)
    return stats
