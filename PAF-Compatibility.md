# PAF compatibility

## Draft 01 · 21 December 2026

The test file is [PAF-1.0-draft.1.paf](./PAF-1.0-draft.1.paf). Check its [SHA-256](./PAF-1.0-draft.1.paf.sha256) before comparing results. Tests used the original suffix under Linux.

| Reader | Observed result |
| --- | --- |
| Poppler | Rendered eight pages. pdfdetach saved all ten attachments. |
| PyMuPDF 1.26.6 | Rendered eight pages and read all ten attachments. |
| pypdfium2 5.13.0 | Rendered eight pages and read all ten attachments. |
| 7-Zip 25.01 | Extracted all ten files. |
| Info-ZIP UnZip 6.00 | Extracted all ten files. |

All recovered files were compared byte for byte. Rebuilding from extracted sources reproduced the distributed archive. The original Draft 00 desktop observations below apply only to that file.

### Desktop tests wanted

Acrobat Reader, macOS Preview, Windows Explorer and macOS Archive Utility are untested here. Please report the exact version and OS in [issue #1](https://github.com/seanwevans/PAF/issues/1). Record each operation separately.

1. Open the unchanged file. If you needed Open With or a different suffix, say so.
2. Check for eight pages and a ten-file index.
3. If supported, list the PDF attachments and try saving individual files. Record any restrictions on the ZIP or Python attachments.
4. Try restoring all ten files with an archive manager. Keep any warning text.

### Size tradeoff

A synthetic tree named `tiny` contained 1,000 files named `src/module_0000/test.py` through `src/module_0999/test.py`. Each contained the ASCII bytes of `pass` followed by LF. All three writers used level 9 and stored 7,000 bytes of raw compressed member data in total.

| Writer | Total bytes |
| --- | ---: |
| Python zipfile, no directory records | 129,022 |
| Draft 00 | 958,984 |
| Draft 01 | 631,371 |

Compact PDF strings reduced total size by 34% on this tree. The remaining PDF overhead is about 502 bytes per file above plain ZIP. The result depends on path lengths and character sets.

---

## PAF 1.0 draft 00 | Compatibility notes

21 December 2026 · One specimen · Original filename throughout

The specimen was PAF-1.0.paf, 101,750 bytes, SHA-256
`9dc00ec3cb5deea1bbb541a4d50506fb5f430c67b5be9e45310a3cfd9cb0c236`.

### Desktop observations

Sean Evans reported that Opera opened the document and 7-Zip opened the archive with the .paf extension intact. Application versions and launch methods were unrecorded. These observations establish opening only. They do not establish a default double-click association or verify that either application exposes both views.

In the Linux test environment, file, GIO and xdg-mime identified the specimen as PDF. The desktop tools may share detection rules. A graphical session was unavailable, so the local tests below use commands and libraries. No suffix changes, MIME overrides or edits were made to the specimen.

### Document view

A render pass requires eight rendered pages. An attachment pass requires the contents of all three files to match the originals byte for byte.

| Implementation | Interface | Result |
|---|---|---|
| Poppler 25.03.0 | pdftoppm, pdfdetach | Render and attachments passed |
| MuPDF via PyMuPDF 1.26.6 | Open by filename | Render and attachments passed |
| PDFium via pypdfium2 5.13.0 | Open by filename | Render and attachments passed |
| PDF.js 5.6.205 | Node, local path and canvas | Render and attachments passed |
| Ghostscript 10.05.1 | PNG output | Render passed |
| ImageMagick 7.1.1-43 | convert | Eight pages rendered. Counted separately from engines because it can delegate rendering. |
| Inkscape 1.4 | Default command-line import | Failed to detect format, then attempted SVG |

Engine results alone do not establish compatibility with any particular browser or desktop product.

### Archive view

Each extraction pass below includes a byte comparison against Lung01-Indexed.zip (91,895 bytes), PAF-1.0.md (12,575 bytes) and pdfzip.py (14,512 bytes).

| Implementation | Interface | Result |
|---|---|---|
| 7-Zip 25.01 | 7z x | Pass. Auto-detected ZIP, reported a 47-byte prefix and displayed the PDF trailer in the ZIP comment. |
| BusyBox 1.37.0 | unzip | Pass |
| bsdtar 3.7.4 | Extract from named file | Pass |
| bsdunzip 3.7.4 | Extract from named file | Pass |
| bsdcpio 3.7.4 | Redirected regular file, seekable stdin | Pass |
| Info-ZIP UnZip 6.00 | unzip | Pass |
| Python 3.12.16 | zipfile | Pass |
| Python 3.12.16 | shutil.unpack_archive | Automatic detection failed. Explicit ZIP selection passed. Counted once under zipfile. |
| Java 21 | ZipFile | Pass |
| JSZip 3.10.1 | loadAsync with CRC checking | Pass |
| libarchive 3.7.4 | ZIP support, seekable input | Pass |
| libzip 1.11.3 | zip_open | Pass |
| MiniZip | unzOpen | Pass |
| GDAL 3.10.3 | Explicit /vsizip/ filesystem | Pass |
| Java 21 | ZipInputStream | No first entry |
| libarchive 3.7.4 | Streaming ZIP only | Format unrecognized |
| Info-ZIP | funzip | Input rejected |
| GDAL 3.10.3 | sozip --list | Requires .zip suffix |

### Interpretation

Six extraction commands passed, including three that use libarchive (bsdtar, bsdunzip and bsdcpio). These are separate front ends. They do not represent six independent ZIP implementations.

The first ZIP local header begins at byte 47. The central directory begins at byte 100,807. A reader that consults that directory can find the local headers. A sequential reader expecting a ZIP header at byte zero encounters the PDF header. An application can also reject a filename before opening the file.

For future reports, record application, version, OS, launch method, original filename, pages rendered, files listed and extraction checks. Keep application results separate from backend tests. This specimen does not exercise the large-index incremental revision described in the draft.
