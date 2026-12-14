import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mdxfix.modes import MODES, get_mode


class ModeTests(unittest.TestCase):
    def test_full(self):
        m = get_mode("full")
        self.assertTrue(all([m.transform, m.clean_runtime, m.clean_css,
                             m.fix_links, m.recover_stubs]))

    def test_blank(self):
        m = get_mode("blank")
        self.assertFalse(m.transform)
        self.assertFalse(m.fix_links)
        self.assertTrue(m.write)

    def test_index(self):
        m = get_mode("index")
        self.assertTrue(m.fix_links and m.recover_stubs)
        self.assertFalse(m.clean_runtime)

    def test_audit(self):
        self.assertFalse(get_mode("audit").write)

    def test_unknown(self):
        with self.assertRaises(ValueError):
            get_mode("nope")

    def test_all_keys(self):
        for key, m in MODES.items():
            self.assertEqual(key, m.key)


if __name__ == "__main__":
    unittest.main()
