import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mdict_utils.base.readmdict import MDD

from mdxfix.audit import audit_mdx
from mdxfix.mdd import write_mdd
from mdxfix.slim import slim_dictionary


def write_test_mdx(path, records, title="Test"):
    from mdict_utils.writer import MDictWriter
    tmpdir = tempfile.mkdtemp(prefix="mdxfix-testmdx-")
    blob = os.path.join(tmpdir, "records.bin")
    items = []
    with open(blob, "wb") as f:
        for key, value in records:
            vb = value.encode("utf-8") if isinstance(value, str) else value
            pos = f.tell()
            f.write(vb)
            f.write(b"\0")
            items.append({"key": key, "pos": pos, "path": blob,
                          "size": len(vb) + 1})
    w = MDictWriter(items, title=title, description="", encoding="UTF-8",
                    version="2.0", key_size=16 * 1024, record_size=32 * 1024)
    with open(path, "wb") as f:
        w.write(f)


def make_dict(root, name="Dict"):
    d = root / name
    d.mkdir()
    write_test_mdx(str(d / (name + ".mdx")), [("word", "<p>hello</p>")])
    (d / "style.css").write_text("body{}", encoding="utf-8")
    write_mdd(str(d / (name + ".mdd")), [
        ("\\fonts\\a.otf", b"fontdata"),
        ("\\monokakido-search\\fixed-a-0.js", b"deadjs"),
        ("\\monokakido-settings.js", b"js2"),
    ], title=name)
    write_mdd(str(d / (name + ".1.mdd")), [
        ("\\search-tabs.js", b"js3"),
    ], title=name)
    write_mdd(str(d / (name + ".2.mdd")), [
        ("\\graphics\\img.png", b"pngdata"),
    ], title=name)
    return d


def mdd_pairs(path):
    m = MDD(str(path))
    return {k.decode("utf-8"): v for k, v in m.items()}


class SlimTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mdxfix-slim-"))

    def test_plan_dry_run_no_write(self):
        d = make_dict(self.tmp)
        out = self.tmp / "Dict_slim"
        st = slim_dictionary(str(d), "Dict", out_dir=str(out), dry_run=True)
        self.assertFalse(out.exists())
        self.assertEqual(st["js_only_volumes_removed"], 1)
        self.assertEqual(st["js_entries_removed"], 3)
        self.assertTrue((d / "Dict.1.mdd").exists())

    def test_slim_to_output(self):
        d = make_dict(self.tmp)
        out = self.tmp / "Dict_slim"
        st = slim_dictionary(str(d), "Dict", out_dir=str(out), verbose=False)
        self.assertTrue((out / "Dict.mdx").exists())
        self.assertTrue((out / "style.css").exists())
        self.assertTrue((out / "Dict.mdd").exists())
        self.assertTrue((out / "Dict.1.mdd").exists())
        self.assertFalse((out / "Dict.2.mdd").exists())
        self.assertEqual(mdd_pairs(out / "Dict.mdd"),
                         {"\\fonts\\a.otf": b"fontdata"})
        self.assertEqual(mdd_pairs(out / "Dict.1.mdd"),
                         {"\\graphics\\img.png": b"pngdata"})
        # source untouched
        self.assertIn("\\monokakido-settings.js", mdd_pairs(d / "Dict.mdd"))
        self.assertTrue((d / "Dict.1.mdd").exists())
        self.assertEqual(st["js_entries_removed"], 3)
        res = audit_mdx(str(out / "Dict.mdx"), str(d), str(out))
        self.assertEqual(res["missing_resource_refs"], 0)
        self.assertEqual(res["mdd_js_entries"], 0)
        self.assertEqual(res["mdd_js_only_parts"], [])

    def test_slim_in_place(self):
        d = make_dict(self.tmp)
        st = slim_dictionary(str(d), "Dict", in_place=True, verbose=False)
        self.assertEqual(mdd_pairs(d / "Dict.mdd"),
                         {"\\fonts\\a.otf": b"fontdata"})
        self.assertEqual(mdd_pairs(d / "Dict.1.mdd"),
                         {"\\graphics\\img.png": b"pngdata"})
        self.assertFalse((d / "Dict.2.mdd").exists())
        self.assertGreater(st["saved_bytes"], 0)


if __name__ == "__main__":
    unittest.main()
