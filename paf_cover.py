"""Import the visible page content of trusted, static PDF covers.
Copy object references through the parser, never by rewriting binary streams.
"""

import io
from pypdf import PdfReader
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, StreamObject
from pypdf.errors import PdfReadError


def import_pages(writer, path):
    refs = {}

    def encode(obj):
        if isinstance(obj, IndirectObject):
            key = (obj.idnum, obj.generation)
            if key not in refs:
                refs[key] = writer.reserve()
                data = encode(obj.get_object())
                writer.obj(data, refs[key])
            return f"{refs[key]} 0 R".encode()
        if isinstance(obj, ArrayObject):
            return b"[" + b" ".join(map(encode, obj)) + b"]"
        if isinstance(obj, DictionaryObject):
            if (
                set(obj)
                & {
                    "/AA",
                    "/OpenAction",
                    "/JS",
                    "/RichMediaContent",
                    "/EF",
                    "/XFA",
                    "/AF",
                    "/Ref",
                }
                or obj.get("/Type")
                in ("/Filespec", "/EmbeddedFile", "/Action", "/Page", "/Catalog")
                or obj.get("/S") in ("/JavaScript", "/Launch", "/GoToR", "/URI")
                or isinstance(obj, StreamObject)
                and "/F" in obj
            ):
                raise ValueError("Unsupported external or interactive cover resource")
            body = b" ".join(
                encode(k) + b" " + encode(v) for k, v in obj.items() if k != "/Length"
            )
            if isinstance(obj, StreamObject):
                data = obj._data
                return (
                    b"<< "
                    + body
                    + f" /Length {len(data)} >>\nstream\n".encode()
                    + data
                    + b"\nendstream"
                )
            return b"<< " + body + b" >>"
        stream = io.BytesIO()
        obj.write_to_stream(stream)
        return stream.getvalue()

    pages = []
    try:
        reader = PdfReader(str(path), strict=True)
        if reader.is_encrypted or not 1 <= len(reader.pages) <= 1000:
            raise ValueError("Cover must contain 1 to 1000 unencrypted pages")
        for page in reader.pages:
            body = f"<< /Type /Page /Parent {writer.pages} 0 R".encode()
            for k in (
                "/MediaBox",
                "/CropBox",
                "/Rotate",
                "/UserUnit",
                "/Group",
                "/Resources",
                "/Contents",
            ):
                if k in page:
                    body += b" " + k.encode() + b" " + encode(page.raw_get(k))
            pages.append(f"{writer.obj(body+b' >>')} 0 R")
    except PdfReadError as exc:
        raise ValueError(f"Invalid cover: {exc}") from exc
    return pages
