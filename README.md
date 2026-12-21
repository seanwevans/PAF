# PAF · Portable Archive Format

Open a project in a PDF reader to read its manual. Open the same file in a ZIP reader to restore its directory tree. **Each file is compressed once.**

## Try it with the specification

Download [PAF-1.0-draft.1.paf](./PAF-1.0-draft.1.paf) or get the asset from [Releases](https://github.com/seanwevans/PAF/releases). This is an experimental project specification.

1. Open it in a PDF reader. The first seven pages explain the format. Page eight lists the files.
2. Open the same download with 7-Zip or Info-ZIP. It contains ten files, including the writer, validator, tests and the Markdown you just read.
3. Open the extracted `Lung01-Indexed.zip` as a PDF. It has a printable index of six files for a 3D-printing project. This older example predates the version marker.

Use **Open With** if your desktop has no association for `.paf`. If an application filters by suffix, try a copy named `.pdf` or `.zip`. Some PDF readers restrict attachments. Use ZIP extraction for the original names and directory structure.

[Specification](./PAF-1.0-draft.1.md) · [Checksum](./PAF-1.0-draft.1.paf.sha256) · [Compatibility](./PAF-Compatibility.md) · [Draft 00](./PAF-1.0.paf) · [MIT license](./LICENSE)

## Make an archive

The basic writer needs Python 3.9+ and the standard library. From the directory containing `pdfzip.py`, run the following with a directory named `MyProject`.

```sh
python pdfzip.py MyProject
```

This writes `MyProject.paf` beside the input directory. It contains an automatically paginated index, PDF attachments and a ZIP directory. Put the output outside the source tree. Use `-f` to replace an existing archive and `-l 0` through `-l 9` to choose compression. The default level is 9.

**Review the input before sharing.** The writer skips links, junctions, special files and paths named `.git`, `.env` or `.env.*` at any depth. The name checks ignore case. Other hidden files are included. The writer does not read ignore rules or scan for credentials. Use `--include-private` only when you intend to include the excluded names.

### Put a manual in front of the index

Use Python 3.12 for the optional tools. Keep their modules next to the writer. The following example adds all pages of an existing PDF and checks both views before replacing the output.

```sh
python -m pip install -r requirements.txt
python pdfzip.py MyProject manual.paf --cover instructions.pdf --verify
```

Use a trusted, unencrypted, static PDF. The importer copies page content and resources. It omits annotations, links, forms and navigation. Check the rendered output, especially for documents with layers or interactive elements. Keep the cover outside the input tree unless you also want it as an attachment.

### Print Unicode filenames

```sh
python pdfzip.py MyProject international.paf --font NotoSansCJK-Regular.ttc
```

Supply your own embeddable outline font covering the paths and basic Latin characters. The writer embeds just the glyphs used by the index and includes a Unicode mapping. It uses the first face of a collection. Complex shaping, bidirectional layout and color emoji are outside this implementation. Without a font, the writer displays characters outside Windows-1252 as code points. The ZIP paths retain their UTF-8 names in either case.

## Verify and rebuild

Download the checksum alongside the example. On systems with GNU coreutils, run `sha256sum -c PAF-1.0-draft.1.paf.sha256`. In PowerShell, compare `Get-FileHash .\PAF-1.0-draft.1.paf -Algorithm SHA256` to the checksum.

```sh
python validate.py PAF-1.0-draft.1.paf
python validate.py --legacy PAF-1.0.paf
python -m unittest -v
python build_example.py rebuilt.paf
```

The build also runs from the ten files extracted from Draft 01. In that case omit the Draft 00 validation command. The builder typesets the Markdown with ReportLab, imports it through the same cover option and includes the exact source files. It reads the Lung01 fixture from the extracted files or the original Draft 00 archive. It writes a fresh checksum alongside the output.

For ordinary archives, set `SOURCE_DATE_EPOCH` to a nonnegative Unix timestamp to ignore input modification times. ZIP times use UTC, two-second resolution and the DOS date range. The example builder fixes the epoch. Reproducibility assumes identical input bytes, directory name, compression level and toolchain. The published build used CPython 3.12.16, zlib 1.4 and the [pinned packages](./requirements.txt). Different compression libraries may produce different valid bytes.

The writer always checks ZIP extraction. With `--verify`, the separate [structural checker](./validate.py) also resolves PDF references, checks shared offsets, paths, lengths, checksums and selected passive-content rules. It accepts the reference writer's classic cross-reference layout. It can reject other layouts. Defaults are 128 MiB input and 512 MiB total expanded member data. See `python validate.py -h` for overrides.

**Review the visible index separately.** A structural pass does not establish authenticity, safe content or full PDF conformance. Treat unfamiliar files as untrusted. The checker reads the archive into memory and the limits do not bound all PDF parser work.

## Leave complexity where it lives

PDF handles presentation. ZIP handles folders. DEFLATE compresses each file. PAF specifies where their byte ranges meet.

| View of Control.stl in the Lung01 fixture | Start | End, exclusive | Bytes |
| --- | ---: | ---: | ---: |
| ZIP compressed data | 219 | 24,327 | 24,108 |
| PDF embedded stream | 217 | 24,331 | 24,114 |

Both views recover a 415,950-byte model. The PDF stream includes a two-byte zlib header and a four-byte Adler-32 checksum around the same compressed bytes.

Draft 01 uses the provisional PDF catalog key `/PAFVersion (1.0-draft.1)`. A reader must still check the layout. ZIP readers that expect a local header at byte zero may fail. Editing either view can break the other. Rebuild from the original tree.

The writer uses ZIP32, with a maximum of 65,534 entries and an output size below 4 GiB. It does not preserve permissions or support encryption. PDF attachment labels flatten directories and may shorten long names.

## Help test readers

Report the application, version, OS, opening method and suffix in [issue #1](https://github.com/seanwevans/PAF/issues/1). Please distinguish rendering eight pages, listing ten attachments, saving attachments and extracting ten files through ZIP. Say which draft you used. Draft 00 has only three attachments.
