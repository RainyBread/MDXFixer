import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mdxfix.converter import (ART_PREFIX, LINK_PREFIX, STUBQ, Converter)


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


class SearchHrefTests(unittest.TestCase):
    def test_safe_targets_use_entry_scheme(self):
        c = make_converter()
        c.records = {}
        c.link_alias = {}
        self.assertEqual(c.search_href("absorbing (52)"), "entry://absorbing (52)")
        self.assertEqual(c.search_href("あ"), "entry://あ")
        self.assertEqual(c.search_href("A & B"), "entry://A &amp; B")
        self.assertEqual(c.search_href('A "B"'), "entry://A &quot;B&quot;")
        self.assertEqual(c.search_href("x<y>"), "entry://x&lt;y&gt;")
        self.assertFalse(c.search_href("あ").startswith("/word/"))

    def test_unsafe_targets_get_lookalike_alias(self):
        c = make_converter()
        c.records = {}
        c.link_alias = {}
        href = c.search_href("Adam's apple")
        self.assertEqual(href, "entry://Adam\u2019s apple")
        c.add_link_aliases()
        self.assertEqual(c.records["Adam\u2019s apple".encode("utf-8")],
                         b"@@@LINK=Adam's apple")
        self.assertEqual(c.search_href("100%"), "entry://100\uff05")
        self.assertEqual(c.search_href("a#b"), "entry://a\uff03b")
        self.assertEqual(c.search_href("q?z"), "entry://q\uff1fz")
        self.assertEqual(c.search_href("a\\b"), "entry://a\uff3cb")

    def test_alias_collision_gets_suffix(self):
        c = make_converter()
        c.records = {"Adam\u2019s apple".encode("utf-8"): b"existing"}
        c.link_alias = {}
        href = c.search_href("Adam's apple")
        self.assertEqual(href, "entry://Adam\u2019s apple（2）")

    def test_long_target_fallback(self):
        c = make_converter()
        c.records = {}
        c.link_alias = {}
        target = "x" * 257
        href = c.search_href(target)
        self.assertTrue(href.startswith("entry://mk-ref-"))
        alias = href[len("entry://"):]
        c.add_link_aliases()
        self.assertEqual(c.records[alias.encode("utf-8")],
                         b"@@@LINK=" + target.encode("utf-8"))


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
        self.assertIn('href="entry://あ"', out)
        self.assertNotIn("/word/", out)

    def test_unsafe_rewrite_creates_alias(self):
        c = make_converter()
        c.article_keys = {"Adam's apple".encode("utf-8")}
        c.records = {}
        c.link_alias = {}
        s = '<a href="entry://Adam%27s%20apple">x</a>'
        out = c.transform_article(s, clean_runtime=True, clean_css=True,
                                  fix_links=True)
        self.assertIn('href="entry://Adam\u2019s apple"', out)
        self.assertEqual(c.link_alias["Adam's apple"], "Adam\u2019s apple")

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
