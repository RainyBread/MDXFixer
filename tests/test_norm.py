import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mdxfix.converter import (compact_key, latin_variants, norm_key,
                              surface_forms)


class NormTests(unittest.TestCase):
    def test_norm_key(self):
        self.assertEqual(norm_key("ＡＢＣ　テスト"), "abc てすと")
        self.assertEqual(norm_key("ヴァイオリン"), "ゔぁいおりん")

    def test_compact_key(self):
        self.assertEqual(compact_key("a-b c・d"), "abcd")

    def test_surface_forms(self):
        forms = surface_forms("こころ【心】 名")
        self.assertIn("こころ【心】", forms)
        self.assertIn("心", forms)
        self.assertIn("こころ名", forms)

    def test_latin_variants(self):
        self.assertIn("loved", latin_variants("love"))
        self.assertIn("studies", latin_variants("study"))
        self.assertEqual(latin_variants("日本語"), set())


if __name__ == "__main__":
    unittest.main()
