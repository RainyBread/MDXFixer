"""Cross-reader ``entry://`` link helpers.

The standard MDict ``entry://`` scheme works in GoldenDict, MDict-compatible
readers and EBWin4, provided the link text is written carefully:

* EBWin4 rewrites ``href="entry://X"`` with the regex
  ``href=["']entry://(.*?)["']`` and does **not** percent-decode ``X``.
  Therefore targets must be stored raw, never percent-encoded.
* EBWin4's regex stops at either quote character and injects X into a
  single-quoted JavaScript string.  Targets containing ``'`` are therefore
  unsafe; ``"``, ``&``, ``<`` and ``>`` are safe when escaped as named HTML
  entities.
* GoldenDict's regex stops at ``#`` and treats ``?`` / ``%`` as URL syntax,
  so those characters are unsafe without encoding.
* Target keys longer than 256 characters exceed EBWin4's search limit.

Unsafe target keys are mapped to a safe, visually similar look-alike alias
key backed by an ``@@@LINK=`` record (or a short ``mk-ref-<hash>`` key when no
readable alias can be produced).
"""
import hashlib

UNSAFE_ENTRY_CHARS = frozenset("'#?%\\")
ALIAS_LOOKALIKES = {
    "'": "’",   # ’
    "#": "＃",   # ＃
    "?": "？",   # ？
    "%": "％",   # ％
    "\\": "＼",  # ＼
}
MAX_ENTRY_KEY_LEN = 256


def is_unsafe_entry_target(key):
    """Return True if *key* cannot be used raw inside ``entry://``."""
    if not key or len(key) > MAX_ENTRY_KEY_LEN:
        return True
    return any(ch in UNSAFE_ENTRY_CHARS or ord(ch) < 32 or ord(ch) == 127
               for ch in key)


def escape_href_attr(value):
    """Escape a raw href target with named entities only.

    Numeric entities (``&#...;``) are avoided because GoldenDict's
    ``entry://`` regex stops at ``#``.
    """
    return (value.replace("&", "&amp;")
                 .replace('"', "&quot;")
                 .replace("<", "&lt;")
                 .replace(">", "&gt;"))


def lookalike_alias(key):
    """Create a readable safe alias candidate by replacing unsafe chars."""
    out = []
    for ch in key:
        if ch in ALIAS_LOOKALIKES:
            out.append(ALIAS_LOOKALIKES[ch])
        elif ord(ch) < 32 or ord(ch) == 127:
            out.append(" ")
        else:
            out.append(ch)
    return "".join(out)


def hash_alias(key, prefix="mk-ref-"):
    """Return a short ASCII alias for keys that cannot get a readable one."""
    digest = hashlib.blake2b(key.encode("utf-8"), digest_size=8).hexdigest()
    return prefix + digest


def entry_href(key, alias_factory=None):
    """Return the full href value (including ``entry://``) for a target key.

    ``alias_factory`` is called only for unsafe keys and must return a unique
    safe alias key for the given target.
    """
    if not key:
        return "#"
    if is_unsafe_entry_target(key):
        if alias_factory is None:
            raise ValueError("unsafe entry target requires an alias factory: %r"
                             % (key,))
        key = alias_factory(key)
        if is_unsafe_entry_target(key):
            raise ValueError("alias factory returned an unsafe key: %r" % (key,))
    return "entry://" + escape_href_attr(key)
