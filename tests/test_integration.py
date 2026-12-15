import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mdict_utils.base.readmdict import MDX

from mdxfix.audit import audit_mdx
from mdxfix.converter import Converter
from mdxfix.mdd import write_mdd


def write_test_mdx(path, records, title="Test"):
    from mdict_utils.writer import MDictWriter
    tmpdir = tempfile.mkdtemp(prefix="mdxfix-testmdx-")
    blob = os.path.join(tmpdir, "records.bin")
    items = []
    with open(blob, "wb") as f:
        for key, value in records:
            vb = value.encode("utf-8")
            pos = f.tell()
            f.write(vb)
            f.write(b"\0")
            items.append({"key": key, "pos": pos, "path": blob,
                          "size": len(vb) + 1})
    w = MDictWriter(items, title=title, description="", encoding="UTF-8",
                    version="2.0", key_size=16 * 1024, record_size=32 * 1024)
    with open(path, "wb") as f:
        w.write(f)


class FullPipelineTests(unittest.TestCase):
    def test_full_mode_outputs_cross_reader_links(self):
        tmp = Path(tempfile.mkdtemp(prefix="mdxfix-integ-"))
        src = tmp / "Dict"
        src.mkdir()
        art = ('<link rel="stylesheet" href="monokakido-search/shortcut.css" '
               'type="text/css"/>'
               '<link rel="stylesheet" type="text/css" href="style.css"/>')
        records = [
            ("word",
             art + '<script>x()</script>'
             '<a href="entry://target">t</a>'
             '<a href="entry://Adam%27s%20apple">a</a>'
             '<a href="entry://A%20%26%20B">amp</a>'),
            ("target", art + "<p>target</p>"),
            ("Adam's apple", art + "<p>adam</p>"),
            ("A & B", art + "<p>amp</p>"),
        ]
        write_test_mdx(str(src / "Dict.mdx"), records, title="Dict")
        (src / "style.css").write_text("body{}", encoding="utf-8")
        write_mdd(str(src / "Dict.mdd"),
                  [("\\fonts\\a.otf", b"font")], title="Dict")
        out = tmp / "Dict_fixed"
        Converter(str(src / "Dict.mdx"), str(out), verbose=False).run("full")
        res = audit_mdx(str(out / "Dict.mdx"), str(src), str(out))
        self.assertEqual(res["duplicate_keys"], 0)
        self.assertEqual(res["missing_alias_targets"], 0)
        self.assertEqual(res["missing_entry_hrefs"], 0)
        self.assertEqual(res["unsafe_entry_hrefs"], 0)
        self.assertEqual(res["word_hrefs"], 0)
        self.assertEqual(res["missing_resource_refs"], 0)
        self.assertEqual(res["missing_external_files"], [])
        values = {k.decode("utf-8"): v.decode("utf-8")
                  for k, v in MDX(str(out / "Dict.mdx")).items()}
        self.assertIn('href="entry://target"', values["word"])
        self.assertIn('href="entry://Adam\u2019s apple"', values["word"])
        self.assertIn('href="entry://A &amp; B"', values["word"])
        self.assertEqual(values["Adam\u2019s apple"],
                         "@@@LINK=Adam's apple")


if __name__ == "__main__":
    unittest.main()
