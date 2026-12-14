"""Optional end-to-end smoke test on a real MDX.

Set MDFIX_TEST_MDX to a dictionary path, e.g.:
    set MDFIX_TEST_MDX=..\Japanese dictionaries\Thesaurus\BUREIGO.J\BUREIGO.J.mdx
    python -m unittest tests.smoke_real -v
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mdxfix.audit import audit_mdx
from mdxfix.converter import Converter


@unittest.skipUnless(os.environ.get("MDFIX_TEST_MDX"),
                     "MDFIX_TEST_MDX is not set")
class RealSmokeTest(unittest.TestCase):
    def test_full(self):
        src = Path(os.environ["MDFIX_TEST_MDX"]).resolve()
        out = Path(tempfile.mkdtemp(prefix="mdxfix-smoke-")) / (
            src.parent.name + "_fixed")
        Converter(str(src), str(out), verbose=False).run("full")
        result = audit_mdx(str(out / (src.stem + ".mdx")),
                           str(src.parent), str(out))
        self.assertEqual(result["duplicate_keys"], 0)
        self.assertEqual(result["missing_alias_targets"], 0)
        self.assertEqual(result["missing_entry_hrefs"], 0)
        self.assertEqual(result["missing_resource_refs"], 0)


if __name__ == "__main__":
    unittest.main()
