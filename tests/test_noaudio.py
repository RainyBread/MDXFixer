import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mdict_utils.base.readmdict import MDD, MDX

from mdxfix.mdd import write_mdd
from mdxfix.noaudio import make_noaudio_directory


def write_test_mdx(path, records, title="Test"):
    from mdict_utils.writer import MDictWriter
    tmpdir = tempfile.mkdtemp(prefix="mdxfix-testmdx-")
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


def mdd_pairs(path):
    m = MDD(str(path))
    return {k.decode("utf-8"): v for k, v in m.items()}


def mdx_records(path):
    m = MDX(str(path))
    return {k.decode("utf-8"): v.decode("utf-8") for k, v in m.items()}


class NoAudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mdxfix-noaudio-"))
        self.src = self.tmp / "AudioDict"
        self.src.mkdir()
        audio_record = (
            '<link rel="stylesheet" href="style.css"/><p>hello</p>'
            '<span class="mk-audio mk-6173"><a href="sound://audio/1.aac">'
            '<img class="audio" src="native-reader-audio.png" alt="Audio">'
            '</a></span>')
        placeholder = (
            '<span class="mk-audio"><span title="Referenced target '
            'unavailable in the source package"><img class="audio" '
            'src="native-reader-audio.png"></span></span><p>keep</p>')
        self.records = {
            "word": audio_record,
            "plain": "<p>no audio here</p>",
            "alias": "@@@LINK=word",
            "ph": placeholder,
        }
        write_test_mdx(str(self.src / "AudioDict.mdx"),
                       list(self.records.items()), title="AudioDict")
        (self.src / "style.css").write_text("body{}", encoding="utf-8")
        (self.src / "AudioDict.css").write_text("body{}", encoding="utf-8")
        write_mdd(str(self.src / "AudioDict.mdd"), [
            ("\\fonts\\f.otf", b"FONT"),
            ("\\icons\\audio.png", b"ICON"),
        ], title="AudioDict")
        write_mdd(str(self.src / "AudioDict.1.mdd"), [
            ("\\audio\\1.aac", b"AAC1"),
            ("\\audio\\2.aac", b"AAC2"),
        ], title="AudioDict")
        write_mdd(str(self.src / "AudioDict.2.mdd"), [
            ("\\graphics\\p.png", b"PNG"),
        ], title="AudioDict")

    def test_make_noaudio(self):
        out = self.tmp / "AudioDict_无音频"
        st = make_noaudio_directory(str(self.src), "AudioDict",
                                    out_dir=str(out), verbose=False,
                                    verify=True)
        self.assertTrue(out.exists())
        recs = mdx_records(out / "AudioDict.mdx")
        self.assertEqual(set(recs), set(self.records))
        self.assertEqual(recs["plain"], self.records["plain"])
        self.assertEqual(recs["alias"], self.records["alias"])
        self.assertIn("<p>hello</p>", recs["word"])
        self.assertNotIn("sound://", recs["word"])
        self.assertNotIn("mk-audio", recs["word"])
        self.assertNotIn("native-reader-audio.png", recs["word"])
        self.assertEqual(recs["ph"], "<p>keep</p>")
        self.assertEqual(st["audio_anchors_removed"], 1)
        self.assertEqual(st["records_modified"], 2)
        self.assertEqual(st["audio_only_volumes_removed"], 1)
        self.assertEqual(st["output_audio_entries"], 0)
        # main volume kept; image volume renumbered from .2 to .1; audio volume gone
        self.assertTrue((out / "AudioDict.mdd").exists())
        self.assertTrue((out / "AudioDict.1.mdd").exists())
        self.assertFalse((out / "AudioDict.2.mdd").exists())
        self.assertEqual(mdd_pairs(out / "AudioDict.mdd"),
                         {"\\fonts\\f.otf": b"FONT",
                          "\\icons\\audio.png": b"ICON"})
        self.assertEqual(mdd_pairs(out / "AudioDict.1.mdd"),
                         {"\\graphics\\p.png": b"PNG"})
        # EBWin4 per-directory CSS mirror
        self.assertTrue((out / "AudioDict_无音频.css").exists())
        # source untouched
        self.assertTrue((self.src / "AudioDict.1.mdd").exists())
        self.assertIn("sound://", mdx_records(self.src / "AudioDict.mdx")["word"])

    def test_dry_run(self):
        out = self.tmp / "AudioDict_无音频"
        st = make_noaudio_directory(str(self.src), "AudioDict",
                                    out_dir=str(out), dry_run=True)
        self.assertFalse(out.exists())
        self.assertEqual(st["records_modified"], 2)
        self.assertEqual(st["audio_anchors_removed"], 1)


if __name__ == "__main__":
    unittest.main()
