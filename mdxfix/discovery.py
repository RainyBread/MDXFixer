"""Find MDX files and decide where repaired dictionaries are written."""
import os
from pathlib import Path

SKIP_DIRS = {
    "__pycache__", ".git", ".venv", "venv", "chm", "config_backup",
    "out", "probe", "ebwin4portable", "_fixtools",
}


def _skip_dir(path):
    name = path.name.lower()
    if name in SKIP_DIRS:
        return True
    if name == "fixed" or name.endswith(("_fixed", "_slim", "_无音频")):
        return True
    if name.startswith("_fixed_"):
        return True
    return False


def find_mdx(paths, recursive=True):
    """Return a de-duplicated list of MDX paths under the given inputs."""
    found = []
    for raw in paths:
        p = Path(raw).expanduser()
        if p.is_file():
            if p.suffix.lower() == ".mdx":
                found.append(p)
            continue
        if not p.is_dir():
            continue
        if recursive:
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs
                                 if not _skip_dir(Path(root) / d))
                for name in sorted(files):
                    if name.lower().endswith(".mdx"):
                        found.append(Path(root) / name)
        else:
            for name in sorted(os.listdir(p)):
                q = p / name
                if q.is_file() and q.suffix.lower() == ".mdx":
                    found.append(q)
    seen = set()
    out = []
    for p in found:
        key = str(p.resolve()).lower()
        if key not in seen:
            seen.add(key)
            out.append(p.resolve())
    return out


def count_mdx_in(folder):
    try:
        return sum(1 for p in Path(folder).iterdir()
                   if p.is_file() and p.suffix.lower() == ".mdx")
    except OSError:
        return 0


def default_output_dir(mdx, out_root=None):
    """Default: parent/<dictionary folder>_fixed.

    If the dictionary folder contains several MDX files, include the stem to
    avoid collisions.  ``out_root`` turns the result into a subdirectory of
    that root (for batch runs).
    """
    mdx = Path(mdx)
    parent = mdx.parent
    if count_mdx_in(parent) > 1:
        base = f"{parent.name}_{mdx.stem}_fixed"
    else:
        base = f"{parent.name}_fixed"
    if not parent.name:
        base = f"{mdx.stem}_fixed"
    if out_root:
        return Path(out_root).expanduser() / base
    return parent.parent / base


def default_variant_dir(mdx, suffix, out_root=None):
    """Default sibling output directory for ``slim`` / ``noaudio`` commands.

    Examples: ``Dict`` -> ``Dict_slim`` or ``Dict_无音频``.  With several MDX
    files in the same folder the stem is included to avoid collisions.
    """
    mdx = Path(mdx)
    parent = mdx.parent
    if count_mdx_in(parent) > 1:
        base = f"{parent.name}_{mdx.stem}{suffix}"
    else:
        base = f"{parent.name}{suffix}" if parent.name else f"{mdx.stem}{suffix}"
    if out_root:
        return Path(out_root).expanduser() / base
    return parent.parent / base
