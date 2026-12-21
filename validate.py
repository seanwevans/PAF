#!/usr/bin/env python3
"""Independent structural check of the PAF reference writer's classic-xref layout.
No extraction or rendering. Visual review is separate. Requires pypdf.
"""

import argparse
from pathlib import Path
from io import BytesIO
import re
import stat
from struct import unpack_from
import zipfile
import zlib
from pypdf import PdfReader
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, StreamObject

MB = 1024 * 1024
END = b"\nendstream\nendobj\n"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def tables(data, cd):
    """Check backwards links before asking a PDF implementation to resolve them."""
    pos = len(data)
    seen = set()
    for revision in range(2):
        trailer = re.search(
            rb"startxref\n(\d+)\n%%EOF\n\Z", data[max(0, pos - 128) : pos]
        )
        check(trailer, "missing PDF terminator")
        x = int(trailer[1])
        check(
            x not in seen and x < pos and data[x : x + 5] == b"xref\n",
            "invalid xref offset",
        )
        seen.add(x)
        if revision == 0:
            check(x == cd, "xref does not start after ZIP comment prefix")
        stream = BytesIO(data[x:pos])
        stream.readline()
        count = 0
        while True:
            line = stream.readline(80)
            if line == b"trailer\n":
                break
            start, n = map(int, line.split())
            count += n
            check(
                0 < n and start >= 0 and start + n <= 300000 and count <= 300000,
                "xref size",
            )
            for i in range(start, start + n):
                row = stream.read(20)
                if i == 0:
                    check(row == b"0000000000 65535 f \n", "bad free record")
                else:
                    offset = int(row[:10])
                    check(
                        row[10:] == b" 00000 n \n"
                        and 0 < offset < x
                        and data.startswith(f"{i} 0 obj\n".encode(), offset),
                        "xref target mismatch",
                    )
        body = stream.readline(512)
        match = re.fullmatch(
            rb"<< /Size (\d+) /Root (\d+) 0 R(?: /Prev (\d+))? >>\n", body
        )
        check(match and stream.read() == trailer[0], "unexpected trailer")
        if not match[3]:
            return
        prev = int(match[3])
        check(0 < prev < x and data.startswith(b"xref\n", prev), "invalid Prev")
        pos = data.find(b"%%EOF\n", prev, x) + 6
        check(
            pos > prev
            and data[prev:pos].endswith(f"startxref\n{prev}\n%%EOF\n".encode()),
            "bad base revision",
        )
    raise ValueError("unexpected revision chain")


def inflate(data, expected, crc):
    decoder = zlib.decompressobj()
    size = checksum = 0
    for i in range(0, len(data), 65536):
        chunk = data[i : i + 65536]
        while chunk:
            out = decoder.decompress(chunk, min(65536, expected - size + 1))
            size += len(out)
            check(size <= expected and not decoder.unused_data, "excess stream data")
            checksum = zlib.crc32(out, checksum)
            chunk = decoder.unconsumed_tail
    check(
        decoder.eof and size == expected and checksum == crc,
        "size, CRC or stream end mismatch",
    )


def check_zip(data, limit):
    candidates = [
        i
        for i in range(max(0, len(data) - 65557), len(data) - 21)
        if data.startswith(b"PK\x05\x06", i)
        and i + 22 + unpack_from("<H", data, i + 20)[0] == len(data)
    ]
    check(len(candidates) == 1, "missing or ambiguous ZIP end")
    end = candidates[0]
    disk, other, n, count, length, cd = unpack_from("<4H2I", data, end + 4)
    check(
        disk == other == 0 and 0 < n == count < 65535 and cd + length == end,
        "bad ZIP directory",
    )
    check(data.startswith(END, end + 22), "bad ZIP comment")
    tables(data, end + 22 + len(END))
    members = {}
    paths = set()
    ranges = []
    total = 0
    with zipfile.ZipFile(BytesIO(data)) as archive:
        check(
            archive.start_dir == cd and len(archive.infolist()) == count,
            "ZIP offsets or count",
        )
        for e in archive.infolist():
            name = e.orig_filename
            path = name.removesuffix("/")
            parts = path.split("/")
            check(
                path not in paths
                and not any(p in {"", ".", ".."} for p in parts)
                and not any(c in name for c in ("\\", "\0", ":")),
                "unsafe or duplicate path",
            )
            paths.add(path)
            check(
                e.flag_bits in (0, 2048)
                and (e.flag_bits or name.isascii())
                and not e.extra
                and e.volume == 0,
                "unsupported ZIP flags or extension",
            )
            mode = stat.S_IFMT(e.external_attr >> 16)
            check(
                mode in (0, stat.S_IFDIR if e.is_dir() else stat.S_IFREG),
                "unexpected member type",
            )
            l = e.header_offset
            sig, version, flags, method, tm, dt, crc, c, u, n, x = unpack_from(
                "<4s5H3I2H", data, l
            )
            check(
                sig == b"PK\x03\x04"
                and (flags, method, crc, c, u)
                == (e.flag_bits, e.compress_type, e.CRC, e.compress_size, e.file_size),
                "local vs central metadata",
            )
            p = l + 30 + n
            check(data[l + 30 : p] == name.encode(), "local vs central path")
            d = p + x
            stop = d + c + (0 if e.is_dir() else 4)
            check(
                0 < l < stop <= cd and data.startswith(END, stop),
                "invalid record boundary",
            )
            ranges.append((l, stop))
            if e.is_dir():
                check(method == c == u == crc == x == 0, "invalid directory")
                continue
            check(
                method == 8
                and x >= 6
                and unpack_from("<HH", data, p) == (0x4C55, x - 4)
                and data.startswith(END, p + 4)
                and not data[d - 1] & 32,
                "invalid local extra field",
            )
            total += u
            check(total <= limit, "expanded size limit")
            members[path] = (d - 2, stop, u, crc, p + 4 + len(END))
    ranges.sort()
    check(
        all(a[1] <= b[0] for a, b in zip(ranges, ranges[1:])), "overlapping ZIP records"
    )
    for path in paths:
        parts = path.split("/")
        check(
            not any("/".join(parts[:k]) in members for k in range(1, len(parts))),
            "file used as directory",
        )
    return members, ranges, cd, end


def passive(obj):
    """Inspect direct values. Indirect objects are visited once via xref."""
    if isinstance(obj, DictionaryObject):
        blocked = {
            "/AA",
            "/OpenAction",
            "/JS",
            "/JavaScript",
            "/XFA",
            "/Launch",
            "/RichMediaContent",
            "/AcroForm",
            "/Annots",
            "/AF",
            "/Ref",
        }
        check(not blocked.intersection(obj), "interactive PDF feature")
        check(
            obj.get("/Type") != "/Action"
            and obj.get("/S")
            not in (
                "/Launch",
                "/JavaScript",
                "/URI",
                "/GoToR",
                "/GoToE",
                "/SubmitForm",
                "/ImportData",
                "/Rendition",
                "/Sound",
                "/Movie",
            ),
            "active action",
        )
        check(
            "/F" not in obj
            or obj.get("/Type") == "/Filespec"
            or set(obj) <= {"/F", "/UF"},
            "unexpected file reference",
        )
        for value in obj.values():
            passive(value)
    elif isinstance(obj, ArrayObject):
        for item in obj:
            passive(item)


def validate(path, max_input=128 * MB, max_output=512 * MB, legacy=False):
    path = Path(path)
    check(path.stat().st_size <= max_input, "input size limit")
    data = path.read_bytes()
    check(data.startswith(b"%PDF-1.7\n"), "PDF header")
    members, ranges, cd, end = check_zip(data, max_output)
    pdf = PdfReader(BytesIO(data), strict=True)
    catalog = pdf.trailer["/Root"]
    marker = catalog.get("/PAFVersion")
    check(
        marker == "1.0-draft.1" or legacy and marker is None,
        "missing or unknown PAFVersion",
    )
    check(not pdf.is_encrypted and len(pdf.pages) > 0, "no readable pages")
    offsets = pdf.xref[0]
    specs = set()
    streams = set()
    opaque = set()
    for number, off in offsets.items():
        obj = pdf.get_object(IndirectObject(number, 0, pdf))
        passive(obj)
        if not isinstance(obj, DictionaryObject):
            continue
        if obj.get("/Type") == "/Filespec":
            specs.add(number)
        if obj.get("/Type") == "/EmbeddedFile":
            streams.add(number)
        if isinstance(obj, StreamObject) and not obj:
            head = re.match(
                rb"\d+ 0 obj\n<< /Length (\d+) >>\nstream\n", data[off : off + 100]
            )
            if head:
                opaque.add((off + head.end(), int(head[1])))
    check((cd, end + 22 - cd) in opaque, "central directory outside PDF stream")
    for start, _ in ranges:
        n, x = unpack_from("<HH", data, start + 26)
        check(
            (start, 30 + n + (4 if x else 0)) in opaque,
            "local header outside PDF stream",
        )
    names = catalog["/Names"]["/EmbeddedFiles"]["/Names"] if "/Names" in catalog else []
    check(len(names) == 2 * len(members), "attachment count")
    labels = set()
    for i in range(0, len(names), 2):
        label, ref = names[i : i + 2]
        check(
            isinstance(label, str)
            and label not in labels
            and label not in ("", ".", "..")
            and not any(c in label for c in "/\\\0:"),
            "invalid attachment label",
        )
        labels.add(label)
        check(
            ref.generation == 0 and ref.idnum in specs,
            "duplicate or missing file specification",
        )
        specs.remove(ref.idnum)
        spec = ref.get_object()
        check(
            spec["/F"] == spec["/UF"] == label
            and "/FS" not in spec
            and set(spec["/EF"]) == {"/F", "/UF"},
            "file specification mismatch",
        )
        name = spec["/Desc"]
        check(name in members, "unmatched path")
        begin, stop, size, crc, obj_start = members.pop(name)
        target = spec["/EF"].raw_get("/F")
        check(
            target == spec["/EF"].raw_get("/UF")
            and target.idnum in streams
            and target.generation == 0,
            "bad stream mapping",
        )
        streams.remove(target.idnum)
        obj = target.get_object()
        check(
            offsets[target.idnum] == obj_start
            and obj.get("/Filter") == "/FlateDecode"
            and "/DecodeParms" not in obj
            and obj["/Params"]["/Size"] == size,
            "wrong PDF stream",
        )
        head = data[obj_start:begin]
        check(
            head.endswith(b"\nstream\n")
            and head.count(b"\nstream\n") == 1
            and re.findall(rb"/Length\s+(\d+)\s*>>\nstream\n", head)
            == [str(stop - begin).encode()]
            and obj._data == data[begin:stop],
            "shared interval mismatch",
        )
        inflate(memoryview(data)[begin:stop], size, crc)
    check(not (streams or specs or members), "orphan objects")
    return len(pdf.pages), len(labels)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument(
        "--legacy", action="store_true", help="Accept unmarked draft 00"
    )
    parser.add_argument("--max-input-mib", type=int, default=128)
    parser.add_argument("--max-output-mib", type=int, default=512)
    args = parser.parse_args()
    try:
        pages, files = validate(
            args.archive, args.max_input_mib * MB, args.max_output_mib * MB, args.legacy
        )
    except Exception as exc:
        parser.exit(1, f"FAIL: {type(exc).__name__}: {exc}\n")
    print(
        f"Structural checks passed: {pages} pages, {files} files. Visual review outstanding."
    )
