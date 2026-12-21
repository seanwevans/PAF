# Portable Archive Format

PAF 1.0  /  Request for Comments 0001  /  Draft 01

Sean Evans  /  21 December 2026  /  Independent experimental proposal

## Abstract

A reader opens a project and sees a document. An archivist opens the same bytes and extracts a directory. Both recover the same files. The author compresses each file once.

PAF describes how to place the records for these two views. A writer gives a PDF embedded stream and a ZIP member different boundaries around the same DEFLATE data. The PDF pages can explain the project, even to a reader who never extracts it.

## 1. Leave complexity where it lives

PDF already knows how to lay out a page. ZIP already knows how to name a file in a directory. A compression library already knows how to encode its contents. Each can keep doing that work without knowing about the other two.

The only new agreement is where the bytes meet. If a proposed feature can live entirely within one existing format, it belongs there. A new PAF rule needs a reason that crosses the boundary between formats.

For example, switching from an alphabetical index to an illustrated assembly manual changes the PDF pages. It changes no rule about how to extract a part. Improving the compressor changes the bytes of a part. It changes no rule about how to draw the manual.

## Status and scope

This is a project request for comments. The number is local to the project. No IETF publication, standards approval or media type registration is claimed. The draft describes an experimental layout tested with selected readers.

The words MUST, MUST NOT, SHOULD and MAY have their BCP 14 meanings only in uppercase [BCP14]. Examples and the test vector are informative.

---

# What belongs to each format

## 2. The two views

A Draft 01 file MUST begin with the PDF 1.7 header at byte zero. Its final PDF end marker and line ending MUST end the file. The ZIP end record MUST account for all remaining bytes through its comment length. All offsets in this document are zero-based byte offsets from the start of the physical file.

The catalog MUST contain /PAFVersion (1.0-draft.1). This project key is provisional. Readers MUST reject an unknown value for this profile. Unmarked Draft 00 examples require explicit legacy handling. The marker selects the rules to check. It cannot establish conformance by itself.

The PDF document MUST expose a readable index of archive paths and uncompressed file sizes. An index MAY span pages or accompany other material. A writer MAY escape characters that the chosen font cannot display. It SHOULD make escapes understandable to the reader.

The ZIP central directory defines the paths to restore. A reader MUST NOT derive extraction paths by scraping a page or splitting a PDF attachment label. A PDF-only user can save an attachment without reconstructing the tree.

## 3. Mapping a file

Each regular ZIP member MUST correspond to exactly one file specification in the PDF EmbeddedFiles name tree and vice versa. The specification's /EF dictionary MUST point through /F to an /EmbeddedFile stream. If /UF is present in /EF it MUST resolve to the same stream.

The file specification's /Desc MUST carry the original ZIP path as a PDF text string. Its /F and /UF labels MUST identify the same flat attachment name, unique in the document. The name tree key MUST match that name. A writer SHOULD disambiguate names that differ only by case.

For example, a/notes.txt and b/notes.txt can appear as a%2Fnotes.txt and b%2Fnotes.txt. These labels are for saving individual attachments. The path for the first member remains a/notes.txt. There is no PAF filename decoding algorithm.

Empty directories MAY appear as zero-length stored ZIP entries ending in a slash. They MUST appear in the index and MUST NOT acquire a PDF attachment. An empty regular file still has a compressed stream.

---

# One stream, two boundaries

## 4. The shared byte range

Let L be the ZIP local header offset. Let N and X be the filename and extra field lengths in that local header. Let C be the compressed size from the central directory. Compute D using checked integer arithmetic.

```
D = L + 30 + N + X
ZIP compressed data   [D,     D + C)
PDF stream data       [D - 2, D + C + 4)
PDF /Length           C + 6
```

The right endpoint is excluded. The first two PDF bytes MUST be a valid zlib CMF and FLG pair for DEFLATE with FDICT clear. The next C bytes MUST be one complete raw DEFLATE stream. The last four bytes MUST be the big-endian Adler-32 of the uncompressed file [ZLIB, DEFLATE].

The PDF stream MUST use /FlateDecode alone, with no predictor or other transformation. Its /Params /Size MUST equal the original ZIP size. The ZIP member MUST use method 8 and carry the CRC-32 of the same uncompressed bytes. The two integrity checks have different jobs and both MUST verify.

## 5. Placing the local header

The writer starts an ordinary unfiltered PDF stream containing the ZIP local header, filename and the four-byte header of a ZIP extra field. The local extra field data then crosses the PDF object boundary.

Its data MUST contain the closing syntax of the first stream and object, the opening syntax of the embedded file object through the line ending after stream, and the two zlib header bytes. Raw DEFLATE begins immediately afterward. The PDF object ends after the Adler-32 and normal stream closing syntax.

Draft 01 uses local extra field ID 0x4C55, written 55 4C in hex. The ID is provisional. The local field length excludes its own four-byte header. The central record omits this field. Readers MUST use the local X when finding D. No search for a text delimiter inside binary data is necessary.

---

# Closing the archive

## 6. Two indexes, one end of file

The writer places the ZIP central directory and the fixed 22-byte end of central directory record in one final unfiltered PDF stream. The end record's comment begins immediately after those 22 bytes.

The ZIP comment MUST contain the closing syntax for that PDF stream and object, the final PDF cross-reference table, trailer, startxref and end marker. The ZIP comment length MUST equal the number of bytes from the comment start to physical end of file. The PDF stream length excludes the comment.

A writer can compute the final cross-reference offset before writing the ZIP end record. The fixed portion is always 22 bytes. It can therefore serialize the remaining PDF text, measure it, and write that length into the end record without iteration.

## 7. Large indexes

A ZIP comment holds at most 65,535 bytes. If the final PDF text would exceed this limit, the writer MAY finish a base PDF revision before the central directory. It then appends the final stream as an incremental PDF update. The small final cross-reference table covers the update. Its trailer points back to the earlier table with /Prev.

The final revision MUST preserve the original attachments and mappings. Readers MUST follow the cross-reference chain with cycle and bounds checks. A writer that cannot fit the final text MUST fail before publishing the file.

## 8. Limits of this profile

Use a single disk, at most 65,534 entries, and file length, member sizes and offsets below 0xFFFFFFFF. ZIP64, encryption, data descriptors, links and special files are outside this version. Local and central names, methods, flags, CRCs and sizes MUST agree. Non-ASCII paths MUST use UTF-8 with ZIP flag bit 11 set. ASCII names MAY set that bit.

Use relative paths with forward slashes. Reject absolute paths, drive prefixes, backslashes, NUL, empty interior components, dot components, parent references, duplicate paths and file/directory conflicts.

---

# Reading and validation

## 9. What a validator checks

A PDF viewer can render pages. A ZIP extractor can restore files. Neither operation alone establishes PAF conformance. A validator MUST check the rules in Sections 2 through 8, including the following checks.

1. Resolve the final PDF catalog and ZIP central directory independently. Reject ambiguous end records, out-of-bounds offsets, inconsistent lengths and conflicting names. Match each regular member to its PDF file specification by the exact original path.

2. Compare the resolved PDF stream interval with the interval calculated in Section 4. Reject partial overlaps between different members. Equal decoded bytes in two different locations fail the shared-range test.

3. Inflate the common range once under resource limits. Verify exact input consumption, decoded length, CRC-32 and Adler-32. Reject trailing compressed bytes. Verify that all members and attachments have been accounted for.

4. Check the visible index against the archive inventory. If page content cannot be checked automatically, report structural validation separately and leave visual review outstanding.

## 10. Safety and interoperability

Treat both views as untrusted. A validator MUST reject active PDF actions, JavaScript, launch instructions and external file references. An extractor MUST confine writes to the selected destination, reject collisions under local filesystem rules and avoid following links. It MUST bound expanded bytes, entry counts, parsing work and nesting. Checksums cannot authenticate a publisher.

A receiver whose policy disallows either format SHOULD decline the combined file. File extensions are hints. The suggested suffix is .paf. A user MAY give unchanged bytes a .pdf or .zip suffix to select an application. This draft requests no IANA action.

The layout relies on ZIP readers that seek from the central directory and tolerate a PDF prefix and gaps between members. Sequential readers can fail. Some tools display the comment. Saving in an editor for either format can invalidate the other view. Rebuild from the source files after changes.

---

# Lung01 test vector

## Appendix A. Known bytes

The unmarked Draft 00 fixture Lung01-Indexed.zip is 91,895 bytes. It contains six files totaling 1,404,935 bytes. Each row gives a relative name, local header offset L, DEFLATE start D, compressed count C, original byte count and ZIP CRC-32. All offsets and counts are decimal.

```
Path                L       D       C   Original    CRC-32
Control.stl        47     219   24108     415950  8f18038d
Coupon.stl      24613   24784    8965     122342  15a3b2bc
Lung.scad       34023   34192     862       1715  e4140063
Lung.stl        35320   35490   46232     789633  a692e024
Readme.txt      81976   82146    1382       2640  7e628f0f
Stub.stl        83806   83975    5028      72655  5693cdbf
```

For Control.stl, N = 11 and X = 131. ZIP reads [219, 24327). PDF reads [217, 24331). The two additional leading bytes are 78 DA. The four trailing bytes are F4 7A 08 FD. A second copy of the data at a different offset would fail Section 9 even if both extractions succeeded.

The central directory starts at 90,896 and occupies 332 bytes. The ZIP end record starts at 91,228. Its 645-byte comment starts at 91,250. The final PDF cross-reference table starts at 91,268.

SHA-256 of the supplied archive

```
55fc3392beeaa9364cc547ff8025fb68805def4cc4c833df7f687eb16bcd5900
```

## Appendix B. Reference implementation

Run python pdfzip.py MyDirectory MyProject.paf with Python 3.9 or later. For this example, install requirements.txt and run python build_example.py. The build reads this Markdown file, typesets the cover pages, then passes them through the public cover importer. A fixed SOURCE_DATE_EPOCH sets the ZIP timestamps. Compression library versions can still change the bytes.

Run python validate.py on the finished file for structural checks. Use --legacy for the nested example. Review the visible index separately.

---

# References and distribution

## Normative references

[BCP14] S. Bradner and B. Leiba. Requirement levels and the meaning of uppercase key words. RFC 2119 and RFC 8174.

https://www.rfc-editor.org/info/bcp14/

[PDF] ISO 32000-1:2008. Document management, Portable document format, Part 1, PDF 1.7. See clauses 7.3, 7.4, 7.5, 7.7, 7.9 and 7.11.

https://pdfa.org/resource/iso-32000-1/

[ZIP] PKWARE. APPNOTE.TXT, ZIP File Format Specification. See Sections 4.3 through 4.5 on records, offsets, comments and extra fields. Draft 01 consulted revision 6.3.11, marked preliminary.

https://pkware.cachefly.net/webdocs/casestudies/APPNOTE.TXT

[ZLIB] P. Deutsch and J-L. Gailly. ZLIB Compressed Data Format Specification version 3.3. RFC 1950, Section 2.2.

https://www.rfc-editor.org/rfc/rfc1950.txt

[DEFLATE] P. Deutsch. DEFLATE Compressed Data Format Specification version 1.3. RFC 1951, Section 3.

https://www.rfc-editor.org/rfc/rfc1951.txt

## Questions for implementers

Which readers can open the shared layout without repair? Which ones require a filename change? Does the provisional field ID conflict with an existing implementation? Reports should include the reader version, operating system, test archive digest and the first failing operation.

The last page of the distributed hybrid lists its attachments. Extract the Markdown, tools and test archive through the ZIP directory. The source files are distributed under the included MIT license.
