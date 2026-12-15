import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, os.path.join(ROOT, "mdfix.py"), *args],
            capture_output=True, text=True, encoding="utf-8", cwd=ROOT,
        )

    def test_help(self):
        p = self.run_cli("--help")
        self.assertEqual(p.returncode, 0)
        self.assertIn("fix", p.stdout)

    def test_modes(self):
        p = self.run_cli("modes")
        self.assertEqual(p.returncode, 0)
        self.assertIn("full", p.stdout)
        self.assertIn("blank", p.stdout)

    def test_new_features_visible(self):
        p = self.run_cli("--help")
        self.assertEqual(p.returncode, 0)
        self.assertIn("slim", p.stdout)
        self.assertIn("noaudio", p.stdout)
        self.assertIn("rename", p.stdout)
        self.assertIn("mdd-normalize", p.stdout)

    def test_version(self):
        p = self.run_cli("--version")
        self.assertEqual(p.returncode, 0)
        self.assertIn("0.5.0", p.stdout)


if __name__ == "__main__":
    unittest.main()
