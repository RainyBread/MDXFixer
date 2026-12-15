"""Rename dictionary folders and companion files to the MDX title.

MONOKAKIDO exports use code names for directories and files (for example
``OKG11.J/OKG11.J.mdx``); the real dictionary title is stored in the MDX
header's ``Title`` attribute.  EBWin4 shows the MDX file stem as the
dictionary name and pairs MDD volumes / per-dictionary CSS / icons by that
stem, so folder and every stem-prefixed companion file must be renamed
together.

This module ports the rules used by the historical collection scripts:

* invalid Windows filename characters are replaced with full-width lookalikes;
* duplicate titles in one batch are disambiguated as ``标题（旧目录标签）``, where
  the tag is the part before ``--`` in the old folder name;
* output suffixes ``_fixed`` are dropped, while ``_slim`` / ``_无音频`` variant
  folders keep their suffix and their folder-named ``.css`` mirror is renamed;
* already-renamed folders (including already-disambiguated names) are left
  untouched so the command is idempotent;
* every rename is checked for target conflicts before anything is moved.
"""
import csv
import html
import os
import re
import shutil
import struct
import tempfile
import unicodedata
import urllib.parse
from pathlib import Path

from mdict_utils.base.readmdict import MDX
from mdict_utils.writer import MDictWriter

INVALID_FILENAME_CHARS = str.maketrans({
    "\\": "＼", "/": "／", ":": "：", "*": "＊", "?": "？",
    '"': "＂", "<": "＜", ">": "＞", "|": "｜",
})
RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
VARIANT_SUFFIXES = ("_无音频", "_slim")
IGNORED_DIRS = {
    "__pycache__", ".git", ".venv", "venv", "chm", "config_backup",
    "out", "probe", "ebwin4portable", "_fixtools",
}
MAX_NAME_LENGTH = 120


def sanitize_name(name):
    """Return a safe Windows folder/file name derived from a dictionary title."""
    name = html.unescape(name or "")
    name = unicodedata.normalize("NFC", name)
    name = "".join(ch for ch in name if ord(ch) >= 32)
    name = name.translate(INVALID_FILENAME_CHARS)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name:
        name = "dictionary"
    if name.split(".")[0].upper() in RESERVED_NAMES:
        name = "_" + name
    return name[:MAX_NAME_LENGTH].strip(" .") or "dictionary"


def strip_output_suffix(folder_name):
    """Split ``<core>_fixed`` / ``<core>_slim`` / ``<core>_无音频``.

    Returns ``(core, variant)``.  ``_fixed`` is dropped (it is not a variant
    in the final collection); ``_slim`` and ``_无音频`` are preserved as variant
    suffixes.  Multiple trailing ``_fixed`` markers are collapsed.
    """
    name = folder_name
    variant = ""
    for suffix in VARIANT_SUFFIXES:
        if name.endswith(suffix) and len(name) > len(suffix):
            name = name[:-len(suffix)]
            variant = suffix
            break
    while name.endswith("_fixed") and len(name) > len("_fixed"):
        name = name[:-len("_fixed")]
    return name, variant


def read_mdx_title(path):
    """Read the ``Title`` attribute from an MDX header without loading records."""
    with open(path, "rb") as f:
        raw_len = f.read(4)
        if len(raw_len) != 4:
            return ""
        size = struct.unpack(">I", raw_len)[0]
        data = f.read(size)
    text = data.decode("utf-16-le", "replace")
    attrs = dict(re.findall(r'(\w+)="(.*?)"', text, re.S))
    return html.unescape(attrs.get("Title", "")).strip()


def _is_already_disambiguated(core, base):
    low_core = core.lower()
    low_base = base.lower()
    return (low_core.startswith(low_base + "（")
            and core.endswith("）")
            and len(core) > len(base) + 2)


def _tag_from_folder(core_old):
    # ``Espanol--Espanol.ESJ`` -> ``Espanol`` (same rule as historical scripts)
    base = core_old.split("--", 1)[0] or core_old
    return sanitize_name(base)


def _ignored_dir(name):
    low = name.lower()
    return name.startswith((".", "_")) or low in IGNORED_DIRS


def _mdx_files(folder):
    try:
        return sorted(
            p for p in Path(folder).iterdir()
            if p.is_file() and p.suffix.lower() == ".mdx"
        )
    except OSError:
        return []


def find_dictionary_dirs(paths):
    """Return sorted, de-duplicated dictionary folders for the given inputs.

    Unlike :func:`mdxfix.discovery.find_mdx`, this deliberately includes
    ``*_fixed`` / ``*_slim`` / ``*_无音频`` directories because those are the
    main inputs of ``rename``.  Names starting with ``_`` or ``.`` are skipped
    during recursive discovery, unless explicitly passed as a path.
    """
    found = []
    seen = set()

    def add(folder):
        folder = Path(folder).expanduser().resolve()
        key = os.path.normcase(str(folder))
        if key not in seen:
            seen.add(key)
            found.append(folder)

    for raw in paths:
        p = Path(raw).expanduser()
        if p.is_file():
            if p.suffix.lower() == ".mdx":
                add(p.parent)
            continue
        if not p.is_dir():
            continue
        if _mdx_files(p):
            add(p)
            continue
        for root, dirs, files in os.walk(p):
            dirs[:] = sorted(d for d in dirs if not _ignored_dir(d))
            if any(name.lower().endswith(".mdx") for name in files):
                add(root)
                dirs[:] = []
    return found


RE_LINK_HREF_ATTR = re.compile(
    r'(<link\b[^>]*?\bhref\s*=\s*)(["\'])([^"\']*)\2', re.I | re.S)


def rewrite_css_references_in_text(text, old_stem, new_stem):
    """Rewrite ``<link href="<old_stem>.css">`` in one HTML record."""
    if old_stem == new_stem:
        return text, 0
    old_css = (old_stem + ".css").lower()
    new_css = new_stem + ".css"
    changed = 0

    def repl(m):
        nonlocal changed
        quote = m.group(2)
        raw = m.group(3)
        value = html.unescape(raw)
        compare = value[2:] if value.startswith("./") else value
        if compare.lower() != old_css:
            return m.group(0)
        prefix = "./" if value.startswith("./") else ""
        if "%" in raw:
            new_value = prefix + urllib.parse.quote(new_css, safe="")
        else:
            new_value = prefix + new_css
        if new_value == raw:
            return m.group(0)
        changed += 1
        return m.group(1) + quote + new_value + quote

    out = RE_LINK_HREF_ATTR.sub(repl, text)
    return out, changed


def rewrite_mdx_css_links(mdx_path, old_stem, new_stem):
    """Update CSS <link> references in *mdx_path* when the file stem changes.

    Returns the number of rewritten links.  The MDX is only rewritten when at
    least one reference matched; records are copied otherwise unchanged.
    """
    if old_stem == new_stem:
        return 0
    m = MDX(str(mdx_path))
    header = {k.decode("utf-8", "replace"): v.decode("utf-8", "replace")
              for k, v in m.header.items()}
    tmpdir = tempfile.mkdtemp(prefix="mdxfix-rename-mdx-")
    blob = os.path.join(tmpdir, "records.bin")
    items = []
    changed = 0
    try:
        with open(blob, "wb") as f:
            for k, v in m.items():
                vb = v
                if not vb.startswith(b"@@@LINK=") and b"<link" in vb.lower():
                    try:
                        text = vb.decode("utf-8")
                    except UnicodeDecodeError:
                        text = None
                    if text is not None and "<link" in text.lower():
                        new_text, c = rewrite_css_references_in_text(
                            text, old_stem, new_stem)
                        if c:
                            changed += c
                            vb = new_text.encode("utf-8")
                pos = f.tell()
                f.write(vb)
                f.write(b"\0")
                items.append({"key": k.decode("utf-8"), "pos": pos,
                              "path": blob, "size": len(vb) + 1})
        if not changed:
            return 0
        writer = MDictWriter(
            items,
            title=header.get("Title", mdx_path.stem),
            description=header.get("Description", ""),
            encoding="UTF-8",
            version="2.0",
            key_size=128 * 1024,
            record_size=512 * 1024,
        )
        tmp_out = str(mdx_path) + ".mdxfix.tmp"
        try:
            with open(tmp_out, "wb") as f:
                writer.write(f)
            os.replace(tmp_out, mdx_path)
        finally:
            if os.path.exists(tmp_out):
                try:
                    os.remove(tmp_out)
                except OSError:
                    pass
        return changed
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def plan_file_renames(folder, old_folder_name, old_stem, new_folder_name,
                      new_stem):
    """Return ``[(old_filename, new_filename), ...]`` for one dictionary.

    Files named ``<old_stem>.*`` (MDX, MDD, numbered MDD, CSS, icon, ...) and
    files named exactly ``<old_folder_name>.<ext>`` (EBWin4 folder CSS mirror)
    are renamed.  Shared files such as ``style.css`` stay untouched.
    """
    folder = Path(folder)
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    file_names = [n for n in names if (folder / n).is_file()]
    files_lower = {n.lower() for n in file_names}
    renames = []
    for name in file_names:
        target = None
        if name == old_stem or name.startswith(old_stem + "."):
            target = new_stem + name[len(old_stem):]
        else:
            root, ext = os.path.splitext(name)
            if ext and root == old_folder_name:
                target = new_folder_name + ext
        if target is not None and target != name:
            renames.append((name, target))

    source_lower = {src.lower() for src, _dst in renames}
    target_seen = {}
    for src, dst in renames:
        low = dst.lower()
        if low in target_seen:
            raise ValueError(
                f"rename conflict in {folder}: {src!r} and "
                f"{target_seen[low]!r} both map to {dst!r}")
        target_seen[low] = src
        if (folder / dst).exists() and low not in source_lower:
            raise ValueError(f"rename target already exists: {folder / dst}")
        if (folder / dst).is_dir():
            raise ValueError(f"rename target is a directory: {folder / dst}")
    return renames


def _apply_file_renames(folder, renames):
    """Two-phase rename (temporary names) so case-only/chain renames work."""
    folder = Path(folder)
    staged = []
    try:
        for idx, (src, dst) in enumerate(renames):
            src_p = folder / src
            dst_p = folder / dst
            if src == dst:
                continue
            tmp_name = f".__mdfix_rename_{os.getpid()}_{idx}_{src}"
            while (folder / tmp_name).exists():
                tmp_name = "." + tmp_name
            tmp_p = folder / tmp_name
            os.rename(src_p, tmp_p)
            staged.append({"src": src_p, "tmp": tmp_p, "dst": dst_p,
                           "done": False})
        for item in staged:
            os.rename(item["tmp"], item["dst"])
            item["done"] = True
    except Exception:
        for item in reversed(staged):
            try:
                if item["done"] and item["dst"].exists():
                    os.rename(item["dst"], item["src"])
                elif item["tmp"].exists():
                    os.rename(item["tmp"], item["src"])
            except OSError:
                pass
        raise


def _rename_dir(src, dst):
    src = Path(src)
    dst = Path(dst)
    if src == dst:
        return
    if os.path.normcase(str(src)) == os.path.normcase(str(dst)):
        # Case-only rename on a case-insensitive filesystem.
        tmp = src.with_name(f".__mdfix_rename_dir_{os.getpid()}_{src.name}")
        while tmp.exists():
            tmp = tmp.with_name("." + tmp.name)
        os.rename(src, tmp)
        try:
            os.rename(tmp, dst)
        except Exception:
            try:
                os.rename(tmp, src)
            except OSError:
                pass
            raise
        return
    if dst.exists():
        raise FileExistsError(str(dst))
    os.rename(src, dst)


def _make_entries(folders):
    entries = []
    for folder in folders:
        folder = Path(folder)
        old_name = folder.name
        mdxs = _mdx_files(folder)
        if len(mdxs) != 1:
            entries.append({
                "old_dir": str(folder),
                "old_name": old_name,
                "old_stem": "",
                "title": "",
                "base": "",
                "old_core": "",
                "variant": "",
                "new_core": "",
                "new_folder": "",
                "new_stem": "",
                "new_dir": "",
                "files": [],
                "mdx_css_refs": 0,
                "status": "multi_mdx" if len(mdxs) > 1 else "no_mdx",
                "problem": True,
            })
            continue
        mdx = mdxs[0]
        old_stem = mdx.stem
        try:
            title = read_mdx_title(mdx)
            read_error = None
        except Exception as exc:  # corrupt/unreadable MDX
            title = ""
            read_error = f"{type(exc).__name__}: {exc}"
        base = sanitize_name(title or old_stem)
        old_core, variant = strip_output_suffix(old_name)
        if _is_already_disambiguated(old_core, base):
            new_core = old_core
        else:
            new_core = base
        entries.append({
            "old_dir": str(folder),
            "old_name": old_name,
            "old_stem": old_stem,
            "title": title,
            "base": base,
            "old_core": old_core,
            "variant": variant,
            "new_core": new_core,
            "new_folder": new_core + variant,
            "new_stem": new_core,
            "new_dir": str(folder.parent / (new_core + variant)),
            "files": [],
            "mdx_css_refs": 0,
            "status": "read_error" if read_error else "",
            "problem": bool(read_error),
            "error": read_error,
        })
    return entries


def _resolve_duplicates(entries):
    """Disambiguate entries whose final folder names collide (case-insensitive).

    Collisions are scoped to the parent directory: identically named
    dictionaries in different folders/trees do not need a tag.
    """
    groups = {}
    for entry in entries:
        if entry["problem"]:
            continue
        parent_key = os.path.normcase(str(Path(entry["old_dir"]).parent))
        key = (parent_key, entry["new_folder"].lower())
        groups.setdefault(key, []).append(entry)

    used = set()
    duplicates = []
    for key, group in groups.items():
        if len(group) == 1:
            used.add(key)
        else:
            duplicates.append((key[0], group))

    for parent_key, group in duplicates:
        # Reserve names of already-disambiguated entries first so raw entries
        # do not steal their names.
        pending = []
        for entry in group:
            name = (parent_key, entry["new_folder"].lower())
            if (_is_already_disambiguated(entry["old_core"], entry["base"])
                    and name not in used):
                used.add(name)
                continue
            pending.append(entry)
        for entry in pending:
            base = entry["base"]
            variant = entry["variant"]
            tag = _tag_from_folder(entry["old_core"])
            cand_core = sanitize_name(f"{base}（{tag}）")
            cand = cand_core + variant
            n = 2
            while (parent_key, cand.lower()) in used:
                cand_core = sanitize_name(f"{base}（{tag}{n}）")
                cand = cand_core + variant
                n += 1
            used.add((parent_key, cand.lower()))
            entry["new_core"] = cand_core
            entry["new_folder"] = cand
            entry["new_stem"] = cand_core
            entry["new_dir"] = str(
                Path(entry["old_dir"]).parent / cand)


def rename_dictionaries(paths, dry_run=False, report=None):
    """Rename all dictionaries found under *paths*; return result entries.

    Each entry is a dict with ``old_dir``, ``new_dir``, ``status``,
    ``files`` and other metadata.  ``status`` is one of ``ok``,
    ``already_named``, ``would_rename`` (dry run), ``multi_mdx``,
    ``target_exists``, ``read_error`` or ``error: ...``.
    """
    folders = find_dictionary_dirs(paths)
    entries = _make_entries(folders)
    _resolve_duplicates(entries)

    for entry in entries:
        if entry["problem"]:
            continue
        old_dir = Path(entry["old_dir"])
        new_dir = Path(entry["new_dir"])
        old_folder_name = old_dir.name
        new_folder_name = new_dir.name
        same_dir = os.path.normcase(str(old_dir)) == os.path.normcase(str(new_dir))
        if not same_dir and new_dir.exists():
            entry["status"] = "target_exists"
            entry["problem"] = True
            continue
        try:
            renames = plan_file_renames(
                old_dir, old_folder_name, entry["old_stem"],
                new_folder_name, entry["new_stem"])
        except Exception as exc:
            entry["status"] = f"error: {exc}"
            entry["problem"] = True
            continue
        entry["files"] = renames
        folder_unchanged = (old_dir.name == new_dir.name
                            and os.path.normcase(str(old_dir.parent))
                            == os.path.normcase(str(new_dir.parent)))
        if folder_unchanged and not renames:
            entry["status"] = "already_named"
            continue
        if dry_run:
            entry["status"] = "would_rename"
            continue
        folder_moved = False
        files_moved = False
        try:
            if not folder_unchanged:
                _rename_dir(old_dir, new_dir)
                folder_moved = True
            if renames:
                _apply_file_renames(new_dir, renames)
                files_moved = True
            old_css = entry["old_stem"] + ".css"
            if any(src == old_css for src, _dst in renames):
                new_mdx = new_dir / (entry["new_stem"] + ".mdx")
                entry["mdx_css_refs"] = rewrite_mdx_css_links(
                    new_mdx, entry["old_stem"], entry["new_stem"])
            entry["status"] = "ok"
            entry["problem"] = False
        except Exception as exc:
            if files_moved:
                try:
                    _apply_file_renames(new_dir,
                                        [(dst, src) for src, dst in renames])
                except Exception:
                    pass
            if folder_moved:
                try:
                    _rename_dir(new_dir, old_dir)
                except Exception:
                    pass
            entry["status"] = f"error: {exc}"
            entry["problem"] = True
    if report:
        write_report(report, entries)
    return entries


def write_report(path, entries):
    path = Path(path)
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["old_dir", "old_name", "old_stem", "title", "new_name",
              "new_stem", "status", "files_renamed", "mdx_css_refs"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for entry in entries:
            writer.writerow({
                "old_dir": entry["old_dir"],
                "old_name": entry["old_name"],
                "old_stem": entry["old_stem"],
                "title": entry["title"],
                "new_name": Path(entry["new_dir"]).name if entry["new_dir"] else "",
                "new_stem": entry["new_stem"],
                "status": entry["status"],
                "files_renamed": ";".join(
                    f"{src}->{dst}" for src, dst in entry.get("files", [])),
                "mdx_css_refs": entry.get("mdx_css_refs", 0),
            })
