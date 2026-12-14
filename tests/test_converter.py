import os
import sys
import tempfile
import unittest
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mdxfix.converter import (ART_PREFIX, LINK_PREFIX, STUBQ, Converter,
                              ebwin4_search_path)


def make_converter():
    return Converter("dummy.mdx", tempfile.mkdtemp(prefix="mdxfix-test-"),
                     verbose=False)


class ChooseRecordsTests(unittest.TestCase):
    def test_priority_and_stub_drop(self):
        c = make_converter()
        c.by_key = {
            b"word": [ART_PREFIX + b"<p>real</p>",
                      STUBQ + b'>stub</div>',
                      LINK_PREFIX + b"Target"],
            b"alias": [LINK_PREFIX + b"word", STUBQ + b">stub</div>"],
            b"stubonly": [STUBQ + b">search</div>"],
            b"multi": [LINK_PREFIX + b"a", LINK_PREFIX + b"b"],
        }
        c.choose_records()
        self.assertTrue(c.records[b"word"].startswith(ART_PREFIX))
        self.assertEqual(c.records[b"alias"], LINK_PREFIX + b"word")
        self.assertNotIn(b"stubonly", c.records)
        self.assertIn("stubonly", c.stub_keys)
        self.assertEqual(c.multi_links[b"multi"], ["a", "b"])


class SearchPathTests(unittest.TestCase):
    def test_full_encoding(self):
        self.assertEqual(
            ebwin4_search_path("absorbing (52)"),
            "/word/%61%62%73%6F%72%62%69%6E%67%20%28%35%32%29",
        )
        self.assertTrue(ebwin4_search_path("あ").startswith("/word/%E3%81%82"))

    def test_long_target_fallback(self):
        c = make_converter()
        c.records = {}
        c.link_alias = {}
        href = c.search_href("x" * 257)
        self.assertTrue(href.startswith("entry://mk-link-"))


class TransformTests(unittest.TestCase):
    def test_clean_and_rewrite(self):
        c = make_converter()
        c.article_keys = {b"\xe3\x81\x82"}
        c.records = {}
        c.link_alias = {}
        s = ('<script>x()</script><div class="mk-article-search">t</div>'
             '<a href="entry://%E3%81%82">x</a>')
        out = c.transform_article(s, clean_runtime=True, clean_css=True,
                                  fix_links=True)
        self.assertNotIn("<script", out)
        self.assertNotIn("mk-article-search", out)
        self.assertIn('href="/word/%E3%81%82"', out)
        self.assertEqual(urllib.parse.unquote("/word/%E3%81%82"[6:]), "あ")

    def test_minimal_transform(self):
        c = make_converter()
        c.article_keys = {b"\xe3\x81\x82"}
        c.records = {}
        c.link_alias = {}
        s = '<script>x()</script><a href="entry://%E3%81%82">x</a>'
        out = c.transform_article(s, clean_runtime=False, clean_css=False,
                                  fix_links=False)
        self.assertIn("<script", out)
        self.assertIn("entry://%E3%81%82", out)


if __name__ == "__main__":
    unittest.main()
