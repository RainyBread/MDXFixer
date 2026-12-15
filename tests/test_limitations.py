import csv
import hashlib
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mdict_utils.base.readmdict import MDD, MDX
from mdict_utils.writer import MDictWriter

from mdxfix.audit import audit_mdx
from mdxfix.converter import Converter
from mdxfix.mdd import (mdd_encrypted_value, needs_header_normalize, write_mdd)
from mdxfix.mddnorm import normalize_mdd_directory
from mdxfix.noaudio import make_noaudio_directory
from mdxfix.rename import rename_dictionaries
from mdxfix.slim import slim_dictionary
from mdxfix.validator import validate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def write_test_mdx(path, records, title="Test"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="mdxfix-lim-")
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


def mark_mdd_encrypted(path, value="00"):
    path = Path(path)
    data = path.read_bytes()
    n = struct.unpack(">I", data[:4])[0]
    hdr = data[4:4 + n].decode("utf-16-le")
    assert 'Encrypted="No"' in hdr
    new_hdr_text = hdr.replace('Encrypted="No"', f'Encrypted="{value}"', 1)
    new_hdr = new_hdr_text.encode("utf-16-le")
    adler = zlib.adler32(new_hdr) & 0xFFFFFFFF
    path.write_bytes(struct.pack(">I", len(new_hdr)) + new_hdr
                     + struct.pack("<I", adler) + data[4 + n + 4:])


def mdd_pairs(path):
    return {k.decode("utf-8"): hashlib.md5(v).hexdigest()
            for k, v in MDD(str(path)).items()}


def mdx_records(path):
    return {k.decode("utf-8"): v.decode("utf-8") for k, v in MDX(str(path)).items()}


class GenericArticleAndCssTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mdxfix-lim-"))
        self.src = self.tmp / "Generic"
        self.src.mkdir()

    def test_non_monokakido_articles_aliases_css_fileurls_fragments_compact(self):
        css = "body { color: red; }"
        (self.src / "Generic.css").write_text(css, encoding="utf-8")
        art = ('<link rel="stylesheet" type="text/css" href="Generic.css">'
               '<script src="kobo.js"></script>'
               '<p>word</p>'
               '<img src="file://images/pic.png"/>'
               '<a href="entry://#index">frag</a>'
               '<a href="entry://%EC%9C%A1%EC%8B%AD-%EA%B0%91%EC%9E%90">hyphen</a>')
        records = [
            ("word", art),
            ("alias", "@@@LINK=word"),
            ("alias2", "@@@LINK=alias"),
            ("육십갑자", "<p>korean key</p>"),
            ("dup", "<p>first</p>"),
            ("dup", "<p>second</p>"),
            ("missinglink", '<a href="entry://-없는키">x</a>'),
        ]
        write_test_mdx(self.src / "Generic.mdx", records, title="Generic")
        write_mdd(str(self.src / "Generic.mdd"), [
            ("\\images\\pic.png", b"PNGDATA"),
        ], title="Generic")
        out = self.tmp / "Generic_fixed"
        Converter(str(self.src / "Generic.mdx"), str(out), verbose=False).run("full")

        recs = mdx_records(out / "Generic.mdx")
        self.assertIn("word", recs)
        self.assertIn("alias", recs)
        self.assertIn("alias2", recs)
        self.assertEqual(recs["alias2"], "@@@LINK=word")
        self.assertNotIn("<script", recs["word"])
        self.assertIn('src="images/pic.png"', recs["word"])
        self.assertIn('href="#index"', recs["word"])
        self.assertIn('href="entry://육십갑자"', recs["word"])
        self.assertIn("first", recs["dup"])
        self.assertIn("second", recs["dup"])
        self.assertIn("mdxfix-multi-article-sep", recs["dup"])
        self.assertNotIn("entry://-없는키", recs["missinglink"])
        # Missing style.css must not wipe the dictionary CSS.
        self.assertEqual((out / "Generic.css").read_text(encoding="utf-8"), css)
        self.assertEqual((out / "style.css").read_text(encoding="utf-8"), css)
        res = audit_mdx(str(out / "Generic.mdx"), str(self.src), str(out))
        self.assertEqual(res["missing_resource_refs"], 0)
        self.assertEqual(res["missing_entry_hrefs"], 0)
        self.assertEqual(res["entry_fragment_hrefs"], 0)
        self.assertEqual(res["missing_alias_targets"], 0)
        self.assertEqual(res["alias_chains_resolved"], 0)

    def test_alias_chain_validator_and_article_safety(self):
        mdx = self.tmp / "chain.mdx"
        write_test_mdx(mdx, [
            ("a", "<p>article</p>"),
            ("b", "@@@LINK=a"),
            ("c", "@@@LINK=b"),
        ])
        res = validate(str(mdx))
        self.assertEqual(res["missing_alias_targets"], 0)
        self.assertEqual(res["alias_chains_resolved"], 1)

        only_alias = self.tmp / "onlyalias.mdx"
        write_test_mdx(only_alias, [("x", "@@@LINK=missing")])
        c = Converter(str(only_alias), str(self.tmp / "onlyalias_out"),
                      verbose=False)
        c.read()
        c.choose_records()
        with self.assertRaises(RuntimeError):
            c.resolve_aliases()

    def test_style_css_missing_but_style_and_custom_preserved(self):
        d = self.tmp / "Styled"
        d.mkdir()
        (d / "Styled.css").write_text("STEMCSS", encoding="utf-8")
        write_test_mdx(d / "Styled.mdx",
                       [("w", '<link rel="stylesheet" href="Styled.css"><p>x</p>')])
        out = self.tmp / "Styled_fixed"
        Converter(str(d / "Styled.mdx"), str(out), verbose=False).run("full")
        self.assertIn("STEMCSS", (out / "Styled.css").read_text(encoding="utf-8"))
        self.assertIn("STEMCSS", (out / "style.css").read_text(encoding="utf-8"))


class MddNormalizeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mdxfix-lim-"))
        self.src = self.tmp / "Enc"
        self.src.mkdir()
        write_test_mdx(self.src / "Enc.mdx", [("w", "<p>hello</p>")])
        write_mdd(str(self.src / "Enc.mdd"), [
            ("\\images\\a.png", b"AAA"),
            ("\\images\\b.png", b"BBB"),
        ], title="Enc")
        mark_mdd_encrypted(self.src / "Enc.mdd")
        self.assertTrue(needs_header_normalize(self.src / "Enc.mdd"))
        self.assertEqual(mdd_encrypted_value(self.src / "Enc.mdd"), "00")

    def test_audit_normalize_and_fix(self):
        res = audit_mdx(str(self.src / "Enc.mdx"), str(self.src), str(self.src))
        self.assertEqual(res["mdd_nonstandard_headers"], ["Enc.mdd"])
        before = mdd_pairs(self.src / "Enc.mdd")

        out = self.tmp / "Enc_mdd"
        st = normalize_mdd_directory(str(self.src), "Enc", out_dir=str(out))
        self.assertEqual(st["normalized_parts"], ["Enc.mdd"])
        self.assertFalse(needs_header_normalize(out / "Enc.mdd"))
        self.assertEqual(mdd_pairs(out / "Enc.mdd"), before)

        fix_out = self.tmp / "Enc_fixed"
        Converter(str(self.src / "Enc.mdx"), str(fix_out),
                  verbose=False).run("full")
        self.assertFalse(needs_header_normalize(fix_out / "Enc.mdd"))
        self.assertEqual(mdd_pairs(fix_out / "Enc.mdd"), before)
        res2 = audit_mdx(str(fix_out / "Enc.mdx"), str(self.src), str(fix_out))
        self.assertEqual(res2["mdd_nonstandard_headers"], [])

    def test_in_place_normalize(self):
        normalize_mdd_directory(str(self.src), "Enc", in_place=True)
        self.assertFalse(needs_header_normalize(self.src / "Enc.mdd"))
        self.assertEqual(mdd_pairs(self.src / "Enc.mdd"),
                         {"\\images\\a.png": hashlib.md5(b"AAA").hexdigest(),
                          "\\images\\b.png": hashlib.md5(b"BBB").hexdigest()})

    def test_slim_noaudio_normalize_headers(self):
        before = mdd_pairs(self.src / "Enc.mdd")
        slim_out = self.tmp / "Enc_slim"
        slim_dictionary(str(self.src), "Enc", out_dir=str(slim_out))
        self.assertFalse(needs_header_normalize(slim_out / "Enc.mdd"))
        self.assertEqual(mdd_pairs(slim_out / "Enc.mdd"), before)

        na_out = self.tmp / "Enc_noaudio"
        make_noaudio_directory(str(self.src), "Enc", out_dir=str(na_out))
        self.assertFalse(needs_header_normalize(na_out / "Enc.mdd"))
        self.assertEqual(mdd_pairs(na_out / "Enc.mdd"), before)
        # Source is untouched (still encrypted header).
        self.assertTrue(needs_header_normalize(self.src / "Enc.mdd"))

    def test_cli_mdd_normalize(self):
        p = subprocess.run(
            [sys.executable, os.path.join(ROOT, "mdfix.py"), "mdd-normalize",
             "--dry-run", str(self.src)],
            capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("非标准头 1 个", p.stdout)
        self.assertTrue(needs_header_normalize(self.src / "Enc.mdd"))


class CliReportTests(unittest.TestCase):
    def test_fix_report_csv_lists_neutralized_targets(self):
        tmp = Path(tempfile.mkdtemp(prefix="mdxfix-lim-"))
        src = tmp / "Rep"
        src.mkdir()
        write_test_mdx(src / "Rep.mdx", [
            ("w", '<p>x</p><a href="entry://-missing">m</a>'),
        ])
        out = tmp / "out"
        report = tmp / "report.csv"
        p = subprocess.run(
            [sys.executable, os.path.join(ROOT, "mdfix.py"), "fix",
             str(src), "--mode", "full", "--out", str(out),
             "--report-csv", str(report), "--quiet"],
            capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(report, encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertTrue(any(r["kind"] == "neutralized_entry_target"
                            and r["target"] == "-missing" for r in rows))


class RenameCssReferenceTests(unittest.TestCase):
    def test_rename_rewrites_mdx_css_link(self):
        tmp = Path(tempfile.mkdtemp(prefix="mdxfix-lim-"))
        folder = tmp / "CODE"
        folder.mkdir()
        css = "p{color:blue}"
        (folder / "CODE.css").write_text(css, encoding="utf-8")
        write_test_mdx(folder / "CODE.mdx", [
            ("w", '<link rel="stylesheet" type="text/css" href="CODE.css"><p>x</p>'),
        ], title="新名称")
        entries = rename_dictionaries([folder])
        e = entries[0]
        self.assertEqual(e["status"], "ok")
        self.assertEqual(e["mdx_css_refs"], 1)
        new_dir = tmp / "新名称"
        self.assertTrue((new_dir / "新名称.css").is_file())
        recs = mdx_records(new_dir / "新名称.mdx")
        self.assertIn('href="新名称.css"', recs["w"])
        self.assertNotIn('href="CODE.css"', recs["w"])
        res = audit_mdx(str(new_dir / "新名称.mdx"), str(new_dir), str(new_dir))
        self.assertEqual(res["missing_resource_refs"], 0)
        # Idempotent rerun does not rewrite again.
        e2 = rename_dictionaries([new_dir])[0]
        self.assertEqual(e2["status"], "already_named")
        self.assertEqual(e2["mdx_css_refs"], 0)


if __name__ == "__main__":
    unittest.main()
