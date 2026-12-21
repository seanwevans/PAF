import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas
import pdfzip
from validate import validate

HERE = Path(__file__).resolve().parent


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "project"
        self.src.mkdir()
        self.dest = self.root / "project.paf"

    def pack(self, **opts):
        pdfzip.build(self.src, self.dest, 9, True, **opts)
        return self.dest.read_bytes()

    def test_defaults(self):
        for name in (".git/config", "a/.env", "b/.ENV.local", ".public"):
            f = self.src / name
            f.parent.mkdir(exist_ok=True)
            f.write_text("test")
        subprocess.run(
            [sys.executable, "-S", str(HERE / "pdfzip.py"), str(self.src)], check=True
        )
        with ZipFile(self.dest) as z:
            self.assertEqual(
                [e.filename for e in z.infolist() if not e.is_dir()], [".public"]
            )
        self.pack(include_private=True)
        self.assertEqual(validate(self.dest), (1, 4))

    def test_empty(self):
        self.pack(verify=True)
        self.assertEqual(validate(self.dest), (1, 0))

    def test_tree(self):
        for name in (
            "one/test.txt",
            "two/test.txt",
            "one%2Ftest.txt",
            "新規/組立説明書.md",
            "(x)",
        ):
            f = self.src / name
            f.parent.mkdir(exist_ok=True)
            f.write_bytes(name.encode())
        (self.src / "empty").mkdir()
        (self.src / "zero").touch()
        self.pack(verify=True)
        with ZipFile(self.dest) as z:
            self.assertEqual(
                z.read("新規/組立説明書.md"), "新規/組立説明書.md".encode()
            )
            self.assertIn("empty/", z.namelist())
        self.assertEqual(validate(self.dest), (1, 6))

    def test_incremental(self):
        for i in range(1005):
            (self.src / str(i)).touch()
        self.assertIn(b"/Prev ", self.pack())
        self.assertEqual(validate(self.dest), (36, 1005))

    def test_cover(self):
        f = self.root / "title.pdf"
        c = Canvas(str(f), invariant=1)
        for label in ("Introduction", "Instructions"):
            c.drawString(40, 500, label)
            c.showPage()
        c.save()
        self.pack(cover=f, verify=True)
        pages = PdfReader(self.dest).pages
        self.assertEqual(len(pages), 3)
        self.assertIn("Introduction", pages[0].extract_text())
        self.assertIn("Instructions", pages[1].extract_text())

    def test_font(self):
        import reportlab

        font = Path(reportlab.__file__).parent / "fonts" / "Vera.ttf"
        (self.src / "Ωmega.txt").touch()
        self.pack(font=font, verify=True)
        self.assertIn("Ωmega.txt", PdfReader(self.dest).pages[0].extract_text())

    def test_epoch(self):
        f = self.src / "fixed"
        f.write_text("same")
        with patch.dict(os.environ, SOURCE_DATE_EPOCH="1700000000"):
            first = self.pack()
            os.utime(f, (1800000000, 1800000000))
            self.assertEqual(first, self.pack())

    def test_invalid(self):
        (self.src / "safe.txt").write_bytes(b"abcdef")
        raw = self.pack(verify=True)
        for old, new in [
            (b"1.0-draft.1", b"1.0-draft.9"),
            (b"safe.txt", b"../a.txt"),
            (b"/Desc (safe", b"/Desc (fake"),
            (b"/Size 6 ", b"/Size 7 "),
            (b"/PAFVersion", b"/OpenAction"),
            (b"/FlateDecode", b"/OtherDecode"),
            (b"/UF (safe", b"/UF (fake"),
        ]:
            with self.subTest(change=new):
                self.assertIn(old, raw)
                self.dest.write_bytes(raw.replace(old, new))
                with self.assertRaises(ValueError):
                    validate(self.dest)
        local = raw.index(b"PK\x03\x04")
        central = raw.index(b"PK\x01\x02")
        for idx in (
            local + 14,
            local + 30,
            central + 16,
            raw.index(b"\nendstream", local + 150) - 1,
        ):
            bad = bytearray(raw)
            bad[idx] ^= 1
            self.dest.write_bytes(bad)
            with self.assertRaises(Exception):
                validate(self.dest)
        self.dest.write_bytes(raw + b"garbage")
        with self.assertRaises(ValueError):
            validate(self.dest)

    def test_limits(self):
        (self.src / "small").write_bytes(b"X" * 1000)
        self.pack()
        with self.assertRaises(ValueError):
            validate(self.dest, max_output=999)
        with self.assertRaises(ValueError):
            validate(self.dest, max_input=5)
        with self.assertRaises(ValueError):
            pdfzip.build(self.src, self.src / "oops", 9, True)
        with self.assertRaises(ValueError):
            pdfzip.build(self.src, self.dest, 9, False)

    def test_broken_adler_and_crc(self):
        import struct
        import zlib

        (self.src / "data").write_bytes(b"shared" * 300)
        raw = self.pack()
        with ZipFile(self.dest) as z:
            entry = z.getinfo("data")
            offset = entry.header_offset
            central = z.start_dir
            pos = offset + 30 + sum(struct.unpack_from("<HH", raw, offset + 26))
        raw_end = pos + entry.compress_size
        self.assertEqual(raw.count(raw[pos:raw_end]), 1)
        bad = bytearray(raw)
        bad[raw_end + 3] ^= 1
        self.dest.write_bytes(bad)
        with ZipFile(self.dest) as z:
            self.assertIsNone(z.testzip())
        with self.assertRaises(zlib.error):
            validate(self.dest)
        bad = bytearray(raw)
        for idx in (offset + 14, central + 16):
            bad[idx] ^= 1
        self.dest.write_bytes(bad)
        with self.assertRaisesRegex(ValueError, "CRC"):
            validate(self.dest)

    def test_old_destination_survives_failure(self):
        self.dest.write_bytes(b"keep")
        with patch.dict(os.environ, SOURCE_DATE_EPOCH="invalid"):
            with self.assertRaises(ValueError):
                self.pack()
        self.assertEqual(self.dest.read_bytes(), b"keep")
