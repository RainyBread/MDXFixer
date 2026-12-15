"""MDD volume helpers: discovery, classification, repacking and writing.

MDD numbering convention: the unnumbered ``<stem>.mdd`` is the main volume and
``<stem>.1.mdd``, ``<stem>.2.mdd`` ... are numbered resource volumes.  Readers
load numbered volumes sequentially, so after deleting a volume the remaining
ones must stay contiguous starting at 1.
"""
import contextlib
import hashlib
import os
import re
import shutil
import struct
import tempfile

from mdict_utils.base.readmdict import MDD
from mdict_utils.writer import MDictWriter
import mdict_utils.writer as _writer_mod

RE_MDD_PART = re.compile(r"^(?P<stem>.+?)(?:\.(?P<part>\d+))?\.mdd$", re.I)

AUDIO_EXTS = frozenset({
    ".aac", ".m4a", ".mp3", ".ogg", ".oga", ".opus", ".wav", ".spx",
    ".flac", ".wma", ".ape",
})


def is_js_key(key):
    return key.replace("\\", "/").lower().endswith(".js")


def is_audio_key(key):
    path = key.replace("\\", "/").lstrip("/")
    return os.path.splitext(path)[1].lower() in AUDIO_EXTS


STANDARD_ENCRYPTED_VALUES = frozenset({"", "no", "0"})


def read_mdd_header_attrs(path):
    """Read the UTF-16LE XML-ish header attributes of an MDD/MDX file."""
    with open(path, "rb") as f:
        raw = f.read(4)
        if len(raw) != 4:
            return {}
        size = struct.unpack(">I", raw)[0]
        data = f.read(size)
    text = data.decode("utf-16-le", "replace")
    attrs = dict(re.findall(r'(\w+)="(.*?)"', text, re.S))
    return attrs


def mdd_encrypted_value(path):
    attrs = read_mdd_header_attrs(path)
    # Some MDX headers use a Dictionary root without Encrypted; MDD uses
    # Library_Data.  Missing value means unencrypted/standard.
    return attrs.get("Encrypted", "")


def is_standard_encrypted(value):
    return str(value or "").strip().lower() in STANDARD_ENCRYPTED_VALUES


def needs_header_normalize(path):
    return not is_standard_encrypted(mdd_encrypted_value(path))


def mdd_part_number(filename, stem):
    """Return 0 for the main MDD, int part for numbered volumes, else None."""
    mm = RE_MDD_PART.match(filename)
    if not mm or mm.group("stem").lower() != stem.lower():
        return None
    part = mm.group("part")
    return int(part) if part is not None else 0


def list_mdd_parts(directory, stem):
    """Return sorted ``[(part_number, filename), ...]`` for one dictionary."""
    out = []
    try:
        names = os.listdir(directory)
    except OSError:
        return out
    for name in names:
        if not os.path.isfile(os.path.join(directory, name)):
            continue
        part = mdd_part_number(name, stem)
        if part is not None:
            out.append((part, name))
    out.sort(key=lambda x: (x[0], x[1]))
    return out


def mdd_key_stats(path):
    """Return (entries, js_entries, audio_entries) without decompressing data."""
    m = MDD(path)
    entries = js = audio = 0
    for _off, kb in m._key_list:
        entries += 1
        key = kb.decode("utf-8", "replace")
        if is_js_key(key):
            js += 1
        if is_audio_key(key):
            audio += 1
    return entries, js, audio


def _mdd_header(path):
    m = MDD(path)
    return {k.decode("utf-8", "replace"): v.decode("utf-8", "replace")
            for k, v in m.header.items()}


@contextlib.contextmanager
def _fast_mdd_writer():
    """Work around mdict-utils' O(n^2) MDD blob reader.

    mdict_utils' writer reads the whole ``path`` file for every MDD item when
    building record blocks.  Our items share one temporary blob and carry
    ``pos``/``size``; serve those slices directly instead.
    """
    original = _writer_mod.get_record_null
    handles = {}

    def fast_get_record_null(mdict_file, key, pos, size, encoding, is_mdd):
        if not is_mdd:
            return original(mdict_file, key, pos, size, encoding, is_mdd)
        fh = handles.get(mdict_file)
        if fh is None:
            fh = open(mdict_file, "rb")
            handles[mdict_file] = fh
        fh.seek(pos)
        return fh.read(size)

    _writer_mod.get_record_null = fast_get_record_null
    try:
        yield
    finally:
        _writer_mod.get_record_null = original
        for fh in handles.values():
            try:
                fh.close()
            except OSError:
                pass


def write_mdd(path, pairs, title="", description="",
              key_size=128 * 1024, record_size=512 * 1024):
    """Write ``(key, bytes)`` pairs into an MDD file (MDict v2, UTF-16 keys)."""
    tmpdir = tempfile.mkdtemp(prefix="mdxfix-mdd-")
    try:
        blob = os.path.join(tmpdir, "records.bin")
        items = []
        with open(blob, "wb") as f:
            for key, value in pairs:
                pos = f.tell()
                f.write(value)
                items.append({"key": key, "pos": pos, "path": blob,
                              "size": len(value)})
        w = MDictWriter(items, title=title, description=description,
                        encoding="UTF-16", version="2.0",
                        key_size=key_size, record_size=record_size,
                        is_mdd=True)
        with _fast_mdd_writer():
            with open(path, "wb") as f:
                w.write(f)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def repack_mdd(src_path, dst_path, drop_fn, verbose=False, force=False):
    """Copy an MDD to *dst_path*, dropping entries where ``drop_fn(key)``.

    Returns a stats dict.  If nothing is dropped no destination file is
    written and ``kept`` equals all entries, unless ``force=True`` (used to
    rewrite a non-standard ``Encrypted`` header).  Written files are verified
    by reading them back and comparing every kept entry's MD5.
    """
    header = _mdd_header(src_path)
    tmpdir = tempfile.mkdtemp(prefix="mdxfix-repack-")
    try:
        blob = os.path.join(tmpdir, "records.bin")
        items = []
        digests = {}
        dropped = 0
        dropped_uncomp = 0
        with open(blob, "wb") as f:
            for k, v in MDD(src_path).items():
                key = k.decode("utf-8", "replace")
                if drop_fn(key):
                    dropped += 1
                    dropped_uncomp += len(v)
                    continue
                digests[key] = hashlib.md5(v).hexdigest()
                pos = f.tell()
                f.write(v)
                items.append({"key": key, "pos": pos, "path": blob,
                              "size": len(v)})
        stats = {
            "src": os.path.basename(src_path),
            "entries": dropped + len(items),
            "kept": len(items),
            "dropped": dropped,
            "dropped_uncompressed": dropped_uncomp,
            "old_size": os.path.getsize(src_path),
            "new_size": os.path.getsize(src_path),
            "written": False,
        }
        if (dropped == 0 and not force) or not items:
            if dropped and not items:
                stats["new_size"] = 0
            return stats
        out_tmp = dst_path + ".tmp"
        w = MDictWriter(items, title=header.get("Title", ""),
                        description=header.get("Description", ""),
                        encoding="UTF-16", version="2.0",
                        key_size=128 * 1024, record_size=512 * 1024,
                        is_mdd=True)
        with _fast_mdd_writer():
            with open(out_tmp, "wb") as f:
                w.write(f)
        try:
            mm = MDD(out_tmp)
            keys2 = [kb.decode("utf-8", "replace") for _off, kb in mm._key_list]
            if len(keys2) != len(digests) or set(keys2) != set(digests):
                raise RuntimeError("MDD key mismatch after repack: %s" % src_path)
            for k2, v2 in mm.items():
                key = k2.decode("utf-8", "replace")
                if hashlib.md5(v2).hexdigest() != digests[key]:
                    raise RuntimeError("MDD value mismatch after repack: %s (%s)"
                                       % (src_path, key))
            if os.path.exists(dst_path):
                os.remove(dst_path)
            os.replace(out_tmp, dst_path)
        finally:
            if os.path.exists(out_tmp):
                try:
                    os.remove(out_tmp)
                except OSError:
                    pass
        stats["new_size"] = os.path.getsize(dst_path)
        stats["written"] = True
        if verbose:
            print("    repack %s: %.2fMB -> %.2fMB, dropped %d entries"
                  % (os.path.basename(src_path), stats["old_size"] / 1e6,
                     stats["new_size"] / 1e6, dropped), flush=True)
        return stats
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def link_or_copy(src, dst):
    """Hardlink *src* to *dst* when possible, otherwise copy it."""
    if os.path.exists(dst):
        os.remove(dst)
    try:
        os.link(src, dst)
        return "link"
    except OSError:
        shutil.copy2(src, dst)
        return "copy"
