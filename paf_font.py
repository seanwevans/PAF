"""Optional Type 3 outline subsets for Unicode directory indexes."""

from fontTools.ttLib import TTFont, TTLibError
from fontTools.pens.basePen import BasePen
from itertools import groupby
import zlib


class Outline(BasePen):
    def __init__(self, glyphs):
        super().__init__(glyphs)
        self.ops = []

    def emit(self, op, *points):
        self.ops.append(" ".join(f"{v:.2f}" for p in points for v in p) + " " + op)

    def _moveTo(self, p):
        self.emit("m", p)

    def _lineTo(self, p):
        self.emit("l", p)

    def _curveToOne(self, *pts):
        self.emit("c", *pts)

    def _closePath(self):
        self.ops.append("h")


def stream(writer, text):
    data = zlib.compress(text.encode(), 9)
    return writer.obj(
        f"<< /Filter /FlateDecode /Length {len(data)} >>\nstream\n".encode()
        + data
        + b"\nendstream"
    )


class Alphabet:
    def __init__(self, writer, path, title, items):
        try:
            font = TTFont(str(path), fontNumber=0)
        except TTLibError as exc:
            raise ValueError(f"Bad font: {exc}") from exc
        with font:
            if "OS/2" in font and font["OS/2"].fsType & 0x302:
                raise ValueError("Font restricts outline embedding or subsetting")
            cmap = font.getBestCmap()
            self.resources = ""
            self.codes = {}
            self.units = font["head"].unitsPerEm
            chars = set(title + "0123456789empty dir., /[U+ABCDEF]")
            for item in items:
                chars.update(item.name)
            chars = sorted(c for c in chars if c.isprintable())
            missing = [c for c in chars if ord(c) not in cmap]
            if missing:
                raise ValueError(f"Choose a font covering {missing[:8]!r}")
            gs = font.getGlyphSet()
            head = font["head"]
            bbox = f"{head.xMin} {head.yMin} {head.xMax} {head.yMax}"
            scale = f"{1/self.units:.12f}"
            for start in range(0, len(chars), 240):
                group = chars[start : start + 240]
                name = f"G{start//240}"
                widths = []
                procs = []
                mapping = []
                names = []
                for i, ch in enumerate(group, 1):
                    glyph = gs[cmap[ord(ch)]]
                    pen = Outline(gs)
                    glyph.draw(pen)
                    width = glyph.width
                    self.codes[ch] = (name, i, width)
                    widths.append(str(width))
                    ref = stream(writer, "\n".join([f"{width} 0 d0", *pen.ops, "f"]))
                    names.append(f"/g{i}")
                    procs.append(f"/g{i} {ref} 0 R")
                    mapping.append(f"<{i:02x}> <{ch.encode('utf-16-be').hex()}>")
                cm = [
                    "/CIDInit /ProcSet findresource begin 12 dict begin begincmap",
                    "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
                    f"/CMapName /{name} def /CMapType 2 def",
                    "1 begincodespacerange <00> <FF> endcodespacerange",
                ]
                for pos in range(0, len(mapping), 100):
                    rows = mapping[pos : pos + 100]
                    cm.extend([f"{len(rows)} beginbfchar", *rows, "endbfchar"])
                cm.append(
                    "endcmap CMapName currentdict /CMap defineresource pop end end"
                )
                unicode_ref = stream(writer, "\n".join(cm))
                ref = writer.obj(
                    (
                        f"<< /Type /Font /Subtype /Type3 /FontBBox [{bbox}] "
                        f"/FontMatrix [{scale} 0 0 {scale} 0 0] /CharProcs << {' '.join(procs)} >> "
                        f"/Encoding << /Type /Encoding /Differences [1 {' '.join(names)}] >> "
                        f"/FirstChar 1 /LastChar {len(group)} /Widths [{' '.join(widths)}] "
                        f"/Resources << >> /ToUnicode {unicode_ref} 0 R >>"
                    ).encode()
                )
                self.resources += f" /{name} {ref} 0 R"

    def visible(self, s):
        return "".join(c if c.isprintable() else f"[U+{ord(c):04X}]" for c in s)

    def wrap(self, s, limit, size):
        lines = []
        width = 0
        line = ""
        for c in s:
            advance = self.codes[c][2] * size / self.units
            if line and width + advance > limit:
                lines.append(line)
                line = ""
                width = 0
            line += c
            width += advance
        return lines + [line]

    def draw(self, x, y, s, size, color):
        ops = [f"BT {color} rg {x} {y} Td"]
        for name, run in groupby(s, lambda c: self.codes[c][0]):
            raw = bytes(self.codes[c][1] for c in run).hex()
            ops.append(f"/{name} {size} Tf <{raw}> Tj")
        return " ".join(ops) + " ET"
