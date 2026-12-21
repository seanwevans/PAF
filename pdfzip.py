#!/usr/bin/env python3
"""Make a PDF with a contents list and a ZIP sharing the same DEFLATE streams.

Python 3.9+, standard library only. Run: python pdfzip.py DIRECTORY [OUTPUT.zip]
Open the result in a desktop PDF reader or unzip it. Renaming is sufficient.
Use ZIP extraction for original paths. PDF attachments use flat names (%2F for
a slash, %25 for a percent sign), shortened for long names. The PDF index uses
U+ escapes for characters outside Windows-1252. Original ZIP names are UTF-8.

Includes hidden files. Skips symlinks, junctions and special files. Use a
stable source tree. ZIP32 only, no permissions, encryption or ZIP64. The
archive is not intended for editing: PDF or ZIP rewrites can break the other
view. Some readers reject hybrid files or show PDF syntax as a ZIP comment.
"""
import argparse
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import stat
from struct import pack
import sys
import tempfile
import time
import zipfile
import zlib

LIMIT = 0xFFFFFFFF
END = b"\nendstream\nendobj\n"


@dataclass
class Entry:
    path: Path
    name: str
    size: int
    stamp: int
    directory: bool
    attachment: str = ""
    spec: int = 0


def scan(root):
    items, used = [], set()

    def walk(folder):
        children = sorted(folder.iterdir(), key=lambda p: p.name)
        found = False
        for p in children:
            s = p.lstat()
            if stat.S_ISLNK(s.st_mode) or getattr(s, "st_file_attributes", 0) & 1024:
                print("Skipping link:", p, file=sys.stderr)
                continue
            directory = stat.S_ISDIR(s.st_mode)
            if not directory and not stat.S_ISREG(s.st_mode):
                print("Skipping special file:", p, file=sys.stderr)
                continue
            found = True
            if directory and walk(p):
                continue
            name = p.relative_to(root).as_posix() + ("/" if directory else "")
            if (
                "\\" in name
                or len(name.encode()) > 65000
                or (len(name) > 1 and name[1] == ":")
            ):
                raise ValueError(f"Nonportable ZIP path: {name!r}")
            size = 0 if directory else s.st_size
            if size >= LIMIT:
                raise ValueError(f"File exceeds ZIP32 limit: {name}")
            item = Entry(p, name, size, s.st_mtime_ns, directory)
            if not directory:
                flat = name.replace("%", "%25").replace("/", "%2F")
                flat = "".join(
                    c if ord(c) <= 65535 else f"%U{ord(c):06X}" for c in flat
                )
                if len(flat.encode()) > 220 or flat.casefold() in used:
                    suffix = hashlib.sha256(name.encode()).hexdigest()[:16]
                    flat = suffix + "-" + flat.encode()[-190:].decode("utf8", "ignore")
                    while flat.casefold() in used:
                        flat = "_" + flat
                used.add(flat.casefold())
                item.attachment = flat
            items.append(item)
            if len(items) >= 65535:
                raise ValueError("Too many ZIP32 entries (maximum 65,534)")
        return found

    walk(root)
    if not items:
        # A ZIP with zero records and a PDF prefix confuses some readers.
        s = root.stat()
        items.append(Entry(root, (root.name or "empty") + "/", 0, s.st_mtime_ns, True))
    return sorted(items, key=lambda e: e.name)


def ascii_bytes(s):
    return s.encode("ascii")


def pdf_string(s):
    return b"<FEFF" + ascii_bytes(s.encode("utf-16-be").hex()) + b">"


def display(s):
    def one(c):
        if c.isprintable():
            try:
                return c.encode("cp1252").decode("cp1252")
            except UnicodeError:
                pass
        return f"[U+{ord(c):04X}]"

    return "".join(map(one, s))


def human(n):
    for unit in ("B", "KiB", "MiB", "GiB"):
        if n < 1024:
            return f"{n} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n*1024:.1f} GiB"


class Writer:
    def __init__(self, f):
        self.f = f
        self.offsets = [0]
        self.central = bytearray()
        f.write(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
        self.catalog = self.reserve()
        self.pages = self.reserve()

    def reserve(self):
        self.offsets.append(None)
        return len(self.offsets) - 1

    def start(self, number=None):
        n = number or self.reserve()
        self.offsets[n] = self.f.tell()
        self.f.write(ascii_bytes(f"{n} 0 obj\n"))
        return n

    def obj(self, body, number=None):
        n = self.start(number)
        self.f.write(body + b"\nendobj\n")
        return n

    def opaque(self, length):
        # Store ZIP-only structures as uninterpreted PDF stream data.
        n = self.start()
        self.f.write(ascii_bytes(f"<< /Length {length} >>\nstream\n"))
        return n

    def add(self, e, level):
        name = e.name.encode()
        flags = 0 if name.isascii() else 0x800
        t = time.localtime(e.stamp / 1e9)
        date = (max(0, min(127, t.tm_year - 1980)) << 9) | t.tm_mon << 5 | t.tm_mday
        clock = t.tm_hour << 11 | t.tm_min << 5 | t.tm_sec // 2
        f = self.f
        if f.tell() >= LIMIT:
            raise ValueError("ZIP32 offset exceeded")
        if e.directory:
            self.opaque(30 + len(name))
            offset = f.tell()
            common = pack("<5H3IH", 20, flags, 0, clock, date, 0, 0, 0, len(name))
            f.write(b"PK\x03\x04" + common + b"\0\0" + name + END)
        else:
            # ZIP's private extra field spans the end of the opaque PDF
            # stream, the next PDF object header and the two zlib bytes.
            # ZIP reads raw DEFLATE. PDF also reads the zlib header and Adler32.
            self.opaque(30 + len(name) + 4)
            offset = f.tell()
            f.write(b"\0" * 30 + name + b"\0" * 4 + END)
            stream = self.start()
            f.write(
                ascii_bytes(
                    f"<< /Type /EmbeddedFile /Filter /FlateDecode "
                    f"/Params << /Size {e.size} >> /Length "
                )
            )
            length_at = f.tell()
            f.write(b"          >>\nstream\n")
            begin = f.tell()
            compressor = zlib.compressobj(level)
            crc = size = 0
            with e.path.open("rb") as src:
                for block in iter(lambda: src.read(1024 * 1024), b""):
                    crc = zlib.crc32(block, crc)
                    size += len(block)
                    f.write(compressor.compress(block))
                if size != e.size or os.fstat(src.fileno()).st_mtime_ns != e.stamp:
                    raise ValueError(f"File changed during packing: {e.name}")
            f.write(compressor.flush())
            stop = f.tell()
            if stop >= LIMIT:
                raise ValueError("Archive exceeds ZIP32 limit")
            length = stop - begin
            extra = begin + 2 - offset - 30 - len(name)
            common = pack(
                "<5H3IH", 20, flags, 8, clock, date, crc, length - 6, size, len(name)
            )
            f.seek(offset)
            f.write(
                b"PK\x03\x04"
                + common
                + pack("<H", extra)
                + name
                + pack("<HH", 0x4C55, extra - 4)
            )
            f.seek(length_at)
            f.write(ascii_bytes(f"{length:10d}"))
            f.seek(stop)
            f.write(END)
            label = pdf_string(e.attachment)
            e.spec = self.obj(
                b"<< /Type /Filespec /F "
                + label
                + b" /UF "
                + label
                + b" /Desc "
                + pdf_string(e.name)
                + ascii_bytes(f" /EF << /F {stream} 0 R /UF {stream} 0 R >> >>")
            )
        self.central.extend(
            b"PK\x01\x02"
            + pack("<H", 0x0314)
            + common
            + pack(
                "<4HII", 0, 0, 0, 0, 0x41ED0010 if e.directory else 0x81A40000, offset
            )
            + name
        )

    def index(self, title, items):
        files = [e for e in items if e.spec]
        pairs = sorted((pdf_string(e.attachment), e.spec) for e in files)
        names = b""
        if pairs:
            table = b" ".join(k + ascii_bytes(f" {n} 0 R") for k, n in pairs)
            tree = self.obj(b"<< /Names [" + table + b"] >>")
            names = ascii_bytes(f" /Names << /EmbeddedFiles {tree} 0 R >>")
        self.obj(
            ascii_bytes(f"<< /Type /Catalog /Pages {self.pages} 0 R") + names + b" >>",
            self.catalog,
        )
        fonts = []
        for i, face in enumerate(("Helvetica-Bold", "Courier", "Helvetica")):
            ref = self.obj(
                ascii_bytes(
                    f"<< /Type /Font /Subtype /Type1 /BaseFont /{face} /Encoding /WinAnsiEncoding >>"
                )
            )
            fonts.append(f"/F{i} {ref} 0 R")
        resources = " ".join(fonts)
        rows = [[]]
        for e in items:
            path = display(e.name)
            lines = [path[i : i + 70] for i in range(0, len(path), 70)]
            if len(lines) <= 28 and len(rows[-1]) + len(lines) > 28:
                rows.append([])
            for j, line in enumerate(lines):
                if len(rows[-1]) == 28:
                    rows.append([])
                rows[-1].append(
                    (
                        line,
                        (
                            ("empty dir" if e.directory else f"{e.size:,}")
                            if not j
                            else ""
                        ),
                    )
                )
        kids = []
        ink = "0.055 0.17 0.22"
        teal = "0.01 0.40 0.37"
        total = sum(e.size for e in files)
        for page, entries in enumerate(rows, 1):
            ops = []

            def text(x, y, s, font=1, size=10, color=ink):
                raw = s.encode("cp1252").hex()
                ops.append(f"BT {color} rg /F{font} {size} Tf {x} {y} Td <{raw}> Tj ET")

            ops.append(f"{ink} rg 0 687 612 105 re f")
            text(
                36,
                760,
                "PDF  /  ZIP     +     DIRECTORY INDEX",
                0,
                10,
                "0.51 0.92 0.83",
            )
            title_line = display(title)
            if len(title_line) > 36:
                title_line = title_line[:33] + "..."
            text(36, 717, title_line, 1, 24, "1 1 1")
            text(
                36,
                657,
                f"{len(files):,} files    /    {human(total)}    /    Empty folders: {len(items)-len(files):,}",
                0,
                12,
            )
            text(36, 626, "RELATIVE PATH", 0, 9, teal)
            text(543, 626, "BYTES", 0, 9, teal)
            for j, (line, amount) in enumerate(entries):
                y = 602 - 18 * j
                if amount:
                    ops.append(f"0.83 0.89 0.89 RG 0.4 w 36 {y+13} m 576 {y+13} l S")
                text(36, y, line)
                text(576 - 6 * len(amount), y, amount, color=teal)
            ops.append("0.91 0.96 0.95 rg 36 40 540 51 re f")
            text(
                47,
                70,
                "Unzip to restore folders, or use the PDF Attachments panel for individual files.",
                2,
                11,
            )
            text(
                47,
                53,
                "Attachment names use %2F for folder separators. Long names may be shortened.",
                2,
                9,
            )
            text(36, 21, "CONTENTS", 0, 8, teal)
            text(493, 21, f"{page} / {len(rows)}", 1, 9)
            content = zlib.compress(ascii_bytes("\n".join(ops)), 9)
            ref = self.obj(
                ascii_bytes(
                    f"<< /Length {len(content)} /Filter /FlateDecode >>\nstream\n"
                )
                + content
                + b"\nendstream"
            )
            kid = self.obj(
                ascii_bytes(
                    f"<< /Type /Page /Parent {self.pages} 0 R /MediaBox [0 0 612 792] "
                    f"/Resources << /Font << {resources} >> >> /Contents {ref} 0 R >>"
                )
            )
            kids.append(f"{kid} 0 R")
        self.obj(
            ascii_bytes(
                f"<< /Type /Pages /Count {len(kids)} /Kids [{' '.join(kids)}] >>"
            ),
            self.pages,
        )

    def trailer(self, start, first=0, prev=None):
        offsets = self.offsets
        result = bytearray(b"xref\n")
        if first:
            result.extend(b"0 1\n0000000000 65535 f \n")
        result.extend(ascii_bytes(f"{first} {len(offsets)-first}\n"))
        if first == 0:
            result.extend(b"0000000000 65535 f \n")
        for pos in offsets[max(1, first) :]:
            result.extend(ascii_bytes(f"{pos:010d} 00000 n \n"))
        link = "" if prev is None else f" /Prev {prev}"
        result.extend(
            ascii_bytes(
                f"trailer\n<< /Size {len(offsets)} /Root {self.catalog} 0 R{link} >>\n"
                f"startxref\n{start}\n%%EOF\n"
            )
        )
        return result

    def finish(self, count):
        # ZIP comments are limited to 65535 bytes. For large trees, put the
        # main xref first and only a short incremental PDF update in the comment.
        f = self.f
        prev = None
        if len(self.offsets) > 3000:
            prev = f.tell()
            f.write(self.trailer(prev))
        n = self.opaque(len(self.central) + 22)
        start = f.tell()
        f.write(self.central)
        tail = END + self.trailer(f.tell() + 22 + len(END), n if prev else 0, prev)
        if f.tell() + 22 + len(tail) >= LIMIT:
            raise ValueError("Archive exceeds ZIP32 limit")
        f.write(
            pack(
                "<4s4H2IH",
                b"PK\x05\x06",
                0,
                0,
                count,
                count,
                len(self.central),
                start,
                len(tail),
            )
        )
        f.write(tail)


def build(root, dest, level, force):
    if not root.is_dir():
        raise ValueError("Input must be a directory")
    if dest.is_relative_to(root):
        raise ValueError("Choose an output outside the input directory")
    if dest.exists() and not force:
        raise ValueError("Output already exists. Use --force to replace it")
    items = scan(root)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        target = Path(temp) / "building.zip"
        with target.open("w+b") as f:
            writer = Writer(f)
            for e in items:
                writer.add(e, level)
            writer.index(root.name or "Archive", items)
            writer.finish(len(items))
        with zipfile.ZipFile(target) as z:
            if z.namelist() != [e.name for e in items] or z.testzip() is not None:
                raise ValueError("ZIP verification failed")
        target.replace(dest)
    print(
        f"{dest}   {sum(not e.directory for e in items):,} files   "
        f"{sum(e.size for e in items):,} -> {dest.stat().st_size:,} bytes"
    )


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("directory", type=Path)
    parser.add_argument(
        "output", type=Path, nargs="?", help="Default: sibling DIRECTORY.zip"
    )
    parser.add_argument(
        "-f", "--force", action="store_true", help="Replace existing output"
    )
    parser.add_argument(
        "-l",
        "--level",
        type=int,
        choices=range(10),
        default=9,
        help="DEFLATE level (default 9)",
    )
    args = parser.parse_args()
    try:
        root = args.directory.resolve()
        dest = args.output or root.with_name(root.name + ".zip")
        if dest.is_symlink():
            raise ValueError("Refusing to replace an output symlink")
        build(root, dest.resolve(), args.level, args.force)
    except (OSError, ValueError, zipfile.BadZipFile, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
