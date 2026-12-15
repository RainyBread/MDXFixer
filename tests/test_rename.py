import csv
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mdict_utils.writer import MDictWriter

from mdxfix.rename import (read_mdx_title, rename_dictionaries,
                           sanitize_name, strip_output_suffix)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def write_test_mdx(path, title, key="word", value="<p>body</p>"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="mdxfix-rename-")
    blob = os.path.join(tmpdir, "records.bin")
    vb = value.encode("utf-8")
    with open(blob, "wb") as f:
        f.write(vb)
        f.write(b"\0")
    items = [{"key": key, "pos": 0, "path": blob, "size": len(vb) + 1}]
    writer = MDictWriter(
        items, title=title, description="", encoding="UTF-8", version="2.0",
        key_size=16 * 1024, record_size=32 * 1024)
    with open(path, "wb") as f:
        writer.write(f)


def make_dict(folder, stem, title, extra=()):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    write_test_mdx(folder / f"{stem}.mdx", title)
    for name in (f"{stem}.mdd", f"{stem}.1.mdd", f"{stem}.css",
                 f"{stem}.png", *extra):
        (folder / name).write_bytes(b"x")
    return folder


class SanitizeTests(unittest.TestCase):
    def test_invalid_and_reserved(self):
        self.assertEqual(sanitize_name("  A/B:C*?\"<>|. "),
                         "A／B：C＊？＂＜＞｜")
        self.assertEqual(sanitize_name("A\x01B   C"), "AB C")
        self.assertEqual(sanitize_name("CON"), "_CON")
        self.assertEqual(sanitize_name(" ... "), "dictionary")
        long = "あ" * 130
        self.assertEqual(len(sanitize_name(long)), 120)

    def test_strip_output_suffix(self):
        self.assertEqual(strip_output_suffix("OKG11.J_fixed"),
                         ("OKG11.J", ""))
        self.assertEqual(strip_output_suffix("Title_slim"),
                         ("Title", "_slim"))
        self.assertEqual(strip_output_suffix("Title_无音频"),
                         ("Title", "_无音频"))
        self.assertEqual(strip_output_suffix("Title_fixed_无音频"),
                         ("Title", "_无音频"))

    def test_read_title(self):
        tmp = Path(tempfile.mkdtemp(prefix="mdxfix-rename-"))
        mdx = tmp / "T.mdx"
        write_test_mdx(mdx, "旺文社古語辞典")
        self.assertEqual(read_mdx_title(mdx), "旺文社古語辞典")


class RenameTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mdxfix-rename-"))

    def test_batch_duplicates_and_idempotent(self):
        root = self.tmp / "root"
        root.mkdir()
        make_dict(root / "Espanol--Espanol.ESJ", "Espanol.ESJ", "西和中辞典")
        make_dict(root / "EspanolTodos--Espanol.ESJ", "Espanol.ESJ",
                  "西和中辞典", extra=("Espanol.ESJ.2.mdd",))
        make_dict(root / "ACE4.EJ", "ACE4.EJ", "エースクラウン英和辞典",
                  extra=("ACE4.EJ.2.mdd",))
        (root / "ACE4.EJ" / "style.css").write_text("body{}", encoding="utf-8")
        (root / "ACE4.EJ" / "settings.ini").write_text("x=1", encoding="utf-8")
        # Hidden/underscore helper folder must be ignored during recursion.
        make_dict(root / "_helper", "H", "ヘルプ")

        report = self.tmp / "report.csv"
        entries = rename_dictionaries([root], dry_run=True, report=report)
        self.assertTrue(all(e["status"] == "would_rename" for e in entries))
        self.assertEqual(len(entries), 3)
        self.assertTrue((root / "ACE4.EJ").is_dir())  # dry-run untouched
        self.assertTrue(report.is_file())

        entries = rename_dictionaries([root])
        self.assertTrue(all(e["status"] == "ok" for e in entries))
        self.assertFalse((root / "ACE4.EJ").exists())
        self.assertTrue((root / "エースクラウン英和辞典").is_dir())
        self.assertTrue((root / "西和中辞典（Espanol）").is_dir())
        self.assertTrue((root / "西和中辞典（EspanolTodos）").is_dir())
        self.assertTrue((root / "_helper").is_dir())

        ace = root / "エースクラウン英和辞典"
        for name in ("エースクラウン英和辞典.mdx", "エースクラウン英和辞典.mdd",
                     "エースクラウン英和辞典.1.mdd", "エースクラウン英和辞典.2.mdd",
                     "エースクラウン英和辞典.css", "エースクラウン英和辞典.png"):
            self.assertTrue((ace / name).is_file(), name)
        self.assertFalse((ace / "ACE4.EJ.mdx").exists())
        self.assertTrue((ace / "style.css").is_file())
        self.assertTrue((ace / "settings.ini").is_file())
        es = root / "西和中辞典（EspanolTodos）"
        self.assertTrue((es / "西和中辞典（EspanolTodos）.mdx").is_file())
        self.assertTrue((es / "西和中辞典（EspanolTodos）.2.mdd").is_file())

        with open(report, encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["status"], "would_rename")
        self.assertIn("->", rows[0]["files_renamed"])

        # Second run is a no-op, including already-disambiguated names.
        entries = rename_dictionaries([root])
        self.assertTrue(all(e["status"] == "already_named" for e in entries))
        self.assertTrue((root / "西和中辞典（Espanol）").is_dir())
        self.assertTrue((root / "西和中辞典（EspanolTodos）").is_dir())

    def test_variant_and_fixed_direct_folder(self):
        noaudio = make_dict(self.tmp / "OLD_无音频", "OLD", "テスト辞典",
                            extra=("OLD_无音频.css",))
        (noaudio / "style.css").write_text("body{}", encoding="utf-8")
        entries = rename_dictionaries([noaudio])
        self.assertEqual(entries[0]["status"], "ok")
        new_dir = self.tmp / "テスト辞典_无音频"
        self.assertTrue(new_dir.is_dir())
        for name in ("テスト辞典.mdx", "テスト辞典.mdd", "テスト辞典.css",
                     "テスト辞典_无音频.css", "style.css"):
            self.assertTrue((new_dir / name).is_file(), name)
        entries = rename_dictionaries([new_dir])
        self.assertEqual(entries[0]["status"], "already_named")

        fixed = make_dict(self.tmp / "CODE_fixed", "CODE", "固定辞書")
        entries = rename_dictionaries([fixed])
        self.assertEqual(entries[0]["status"], "ok")
        self.assertTrue((self.tmp / "固定辞書" / "固定辞書.mdx").is_file())
        self.assertFalse((self.tmp / "CODE_fixed").exists())

    def test_already_disambiguated_kept(self):
        folder = make_dict(self.tmp / "西和中辞典（Espanol）",
                           "西和中辞典（Espanol）", "西和中辞典")
        entries = rename_dictionaries([folder])
        self.assertEqual(entries[0]["status"], "already_named")
        self.assertEqual(entries[0]["new_dir"], str(folder.resolve()))

    def test_conflicts_and_multi_mdx(self):
        folder = make_dict(self.tmp / "OLD", "OLD", "Target")
        existing = self.tmp / "Target"
        existing.mkdir()
        (existing / "keep.txt").write_text("keep", encoding="utf-8")
        entries = rename_dictionaries([folder])
        self.assertEqual(entries[0]["status"], "target_exists")
        self.assertTrue((folder / "OLD.mdx").is_file())
        self.assertTrue((existing / "keep.txt").is_file())

        multi = self.tmp / "MULTI"
        multi.mkdir()
        write_test_mdx(multi / "a.mdx", "A")
        write_test_mdx(multi / "b.mdx", "B")
        entries = rename_dictionaries([multi])
        self.assertEqual(entries[0]["status"], "multi_mdx")
        self.assertTrue((multi / "a.mdx").is_file())

        # Target file conflict inside the dictionary folder leaves it untouched.
        bad = make_dict(self.tmp / "BAD", "BAD", "Good")
        (bad / "Good.css").write_bytes(b"unrelated")
        entries = rename_dictionaries([bad])
        self.assertTrue(entries[0]["status"].startswith("error:"))
        self.assertTrue((bad / "BAD.mdx").is_file())
        self.assertTrue((bad / "Good.css").is_file())

    def test_cli_rename(self):
        root = self.tmp / "cli"
        root.mkdir()
        make_dict(root / "CODE", "CODE", "辞書名")
        p = subprocess.run(
            [sys.executable, os.path.join(ROOT, "mdfix.py"), "rename",
             "--dry-run", str(root)],
            capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("辞書名", p.stdout)
        self.assertTrue((root / "CODE").is_dir())
        p = subprocess.run(
            [sys.executable, os.path.join(ROOT, "mdfix.py"), "rename",
             str(root)],
            capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((root / "辞書名" / "辞書名.mdx").is_file())


if __name__ == "__main__":
    unittest.main()
