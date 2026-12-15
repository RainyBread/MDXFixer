import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mdxfix.discovery import default_output_dir, default_variant_dir, find_mdx


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mdxfix-disc-"))
        (self.tmp / "DictA").mkdir()
        (self.tmp / "DictA" / "DictA.mdx").write_bytes(b"")
        (self.tmp / "DictA_fixed").mkdir()
        (self.tmp / "DictA_fixed" / "DictA.mdx").write_bytes(b"")
        (self.tmp / "DictB").mkdir()
        (self.tmp / "DictB" / "one.mdx").write_bytes(b"")
        (self.tmp / "DictB" / "two.mdx").write_bytes(b"")
        for variant in ("DictA_slim", "DictA_无音频"):
            (self.tmp / variant).mkdir()
            (self.tmp / variant / "DictA.mdx").write_bytes(b"")

    def test_find_skips_fixed(self):
        files = find_mdx([self.tmp])
        names = sorted(p.name for p in files)
        self.assertEqual(names, ["DictA.mdx", "one.mdx", "two.mdx"])

    def test_default_output_single(self):
        out = default_output_dir(self.tmp / "DictA" / "DictA.mdx")
        self.assertEqual(out, self.tmp / "DictA_fixed")

    def test_default_output_multi(self):
        out = default_output_dir(self.tmp / "DictB" / "one.mdx")
        self.assertEqual(out, self.tmp / "DictB_one_fixed")

    def test_variant_dirs(self):
        self.assertEqual(
            default_variant_dir(self.tmp / "DictA" / "DictA.mdx", "_slim"),
            self.tmp / "DictA_slim")
        self.assertEqual(
            default_variant_dir(self.tmp / "DictA" / "DictA.mdx", "_无音频"),
            self.tmp / "DictA_无音频")
        self.assertEqual(
            default_variant_dir(self.tmp / "DictA" / "DictA.mdx", "_slim",
                                out_root=self.tmp / "out"),
            self.tmp / "out" / "DictA_slim")

    def test_default_output_root(self):
        out = default_output_dir(self.tmp / "DictA" / "DictA.mdx",
                                 out_root=self.tmp / "out")
        self.assertEqual(out, self.tmp / "out" / "DictA_fixed")


if __name__ == "__main__":
    unittest.main()
