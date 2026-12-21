#!/usr/bin/env python3
"""Build the Draft 01 canonical example from the checkout or extracted sources."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import zipfile

from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

import pdfzip

ROOT = Path(__file__).resolve().parent
TITLE = "PAF-1.0-draft.1"
FILES = [
    TITLE + ".md",
    "pdfzip.py",
    "validate.py",
    "paf_font.py",
    "paf_cover.py",
    "build_example.py",
    "requirements.txt",
    "test_paf.py",
    "LICENSE",
]
FIXTURE = "Lung01-Indexed.zip"
INK = "#102E39"
TEAL = "#007266"


def cover(path):
    chunks = (ROOT / (TITLE + ".md")).read_text(encoding="utf8").split("\n---\n")
    c = Canvas(str(path), pagesize=(612, 792), invariant=1, pageCompression=1)

    def put(x, y, text, font="Helvetica", size=11, color=INK):
        if x + stringWidth(text, font, size) > 578 or y < 24:
            raise ValueError("Page layout overflow: " + text)
        c.setFont(font, size)
        c.setFillColor(HexColor(color))
        c.drawString(x, y, text)

    def box(x, y, w, h, color):
        c.setFillColor(HexColor(color))
        c.rect(x, y, w, h, fill=1, stroke=0)

    for page, chunk in enumerate(chunks, 1):
        blocks = chunk.strip().split("\n\n")
        box(0, 716, 612, 76, INK)
        put(
            45,
            765,
            "PAF   /   1.0      +      REQUEST FOR COMMENTS     0001",
            "Helvetica-Bold",
            9,
            "#81E8D1",
        )
        put(493, 765, "DRAFT   01", "Courier", 10, "#FFFFFF")
        put(45, 729, blocks.pop(0)[2:], "Helvetica-Bold", 25, "#FFFFFF")
        y = 686
        for block in blocks:
            if block.startswith("## "):
                y -= 7
                put(45, y, block[3:], "Helvetica-Bold", 14, TEAL)
                y -= 22
            elif block.startswith("```"):
                lines = block.splitlines()[1:-1]
                box(45, y - 14 * len(lines) + 1, 522, 14 * len(lines) + 17, "#DDF3ED")
                for line in lines:
                    put(56, y, line, "Courier", 10.5)
                    y -= 14
                y -= 20
            elif block.startswith("https"):
                put(45, y + 4, block, "Courier", 10, TEAL)
                y -= 20
            else:
                for line in simpleSplit(block, "Helvetica", 11.7, 521):
                    put(45, y, line, "Helvetica", 11.7)
                    y -= 16
                y -= 9
        if y < 48:
            raise ValueError(f"Page {page} too long")
        box(45, 46, 522, 1, TEAL)
        put(
            45,
            28,
            "S. EVANS     /     EXPERIMENTAL PROPOSAL                                  21 DEC 2026",
            "Helvetica-Bold",
            8,
            TEAL,
        )
        put(496, 28, f"{page:02}  /  {len(chunks)+1:02}", "Courier", 10)
        c.showPage()
    c.save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=Path(TITLE + ".paf"))
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if (
        args.output.suffix.lower() != ".paf"
        or args.output.name == "PAF-1.0.paf"
        or args.output.is_symlink()
    ):
        parser.error("Choose a new .paf filename and preserve Draft 00")
    os.environ["SOURCE_DATE_EPOCH"] = "1797811200"
    with tempfile.TemporaryDirectory() as temp:
        src = Path(temp) / "PAF 1.0 - Draft 01"
        src.mkdir()
        for name in FILES:
            shutil.copyfile(ROOT / name, src / name)
        if (ROOT / FIXTURE).exists():
            data = (ROOT / FIXTURE).read_bytes()
        else:
            with zipfile.ZipFile(ROOT / "PAF-1.0.paf") as z:
                data = z.read(FIXTURE)
        if (
            hashlib.sha256(data).hexdigest()
            != "55fc3392beeaa9364cc547ff8025fb68805def4cc4c833df7f687eb16bcd5900"
        ):
            raise ValueError("Unexpected Lung01 fixture")
        (src / FIXTURE).write_bytes(data)
        front = Path(temp) / "pages.pdf"
        cover(front)
        pdfzip.build(
            src, args.output.resolve(), 9, args.force, cover=front, verify=True
        )
    digest = hashlib.sha256(args.output.read_bytes()).hexdigest()
    args.output.with_suffix(".paf.sha256").write_bytes(
        f"{digest}  {args.output.name}\n".encode()
    )


if __name__ == "__main__":
    main()
