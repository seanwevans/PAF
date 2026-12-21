# PAF · Portable Archive Format

**Read it as a PDF. Extract it as a ZIP. Each file is compressed once.**

PAF gives a directory a human-readable front page. Open a project in a PDF viewer to see what's inside. Open the same file in an archive manager to restore the directory tree. Both views point to the same compressed data.

No dedicated PAF viewer is required.

## Try the specification itself

Download [PAF-1.0.paf](./PAF-1.0.paf) from this repository or the **Releases** section. This is the canonical example for **PAF 1.0, draft 00**, an experimental project specification.

1. Open it with a PDF reader. You should see eight pages, ending with an index of three files.
2. Open the same download with 7-Zip or another ZIP reader. Extract it into a fresh folder.
3. Open the extracted `Lung01-Indexed.zip` with a PDF reader. It has its own printable index of six files for a 3D-printing project.

The example contains its own [Markdown source](./PAF-1.0.md), the [Python writer](./pdfzip.py) and the Lung01 example. The three files are also available through the PDF Attachments panel in readers that support it.

Try **Open With** first. If your application filters by extension, give a copy a `.pdf` or `.zip` suffix. The bytes stay the same.

### Check your download

The canonical file is 101,750 bytes. Download [the checksum](./PAF-1.0.paf.sha256) alongside it. On Linux, you can verify the file and extract the contents with these commands.

```sh
sha256sum -c PAF-1.0.paf.sha256
unzip PAF-1.0.paf -d paf-example
```

On Windows, run `Get-FileHash .\PAF-1.0.paf -Algorithm SHA256` in PowerShell and compare the result with the checksum. You can extract the file through 7-Zip's **Open archive** command.

## Create an archive

Use Python 3.9 or later. The writer uses only the standard library.

```sh
python pdfzip.py MyProject MyProject.paf
```

This recursively packs the contents of `MyProject`, generates a paginated table of contents showing relative paths and original sizes, and checks the ZIP entries before publishing the output. The writer generates the index automatically. The canonical example also has seven custom pages for the specification.

**Hidden files are included.** Before publishing, check the source folder for credentials, private notes and version-control history. Put the output outside the source folder.

| Option | Behavior |
| --- | --- |
| Omit the output path | Writes `MyProject.zip` next to the input folder, with both views intact |
| `-l 0` through `-l 9` | Selects the DEFLATE compression level. The default is 9 |
| `-f` | Replaces an existing output file |
| `-h` | Shows usage and limits |

Use ZIP extraction to restore directories. PDF attachments have flat names so you can save files individually. For example, `parts/arm.stl` appears as `parts%2Farm.stl`. Long labels may be shortened.

## Leave complexity where it lives

PDF handles pages and attachments. ZIP handles paths and directory lookup. DEFLATE compresses the files. PAF specifies where their byte ranges meet.

For each file, the ZIP entry points to raw DEFLATE data. The PDF attachment starts two bytes earlier to include the zlib header and ends four bytes later to include the Adler-32 checksum.

| View of `Control.stl` in the Lung01 example | First byte | End, exclusive | Bytes |
| --- | ---: | ---: | ---: |
| ZIP member | 219 | 24,327 | 24,108 |
| PDF stream | 217 | 24,331 | 24,114 |

Both readers recover the same 415,950-byte model. The six bytes of framing let each reader use its existing decoder. The [draft specification](./PAF-1.0.md) explains how the indexes and end records fit together.

## Compatibility and limits

Opera and 7-Zip opened the canonical example with its original suffix. Five PDF engines rendered all eight pages. Several ZIP readers extracted all three files byte-for-byte. See the [compatibility notes](./PAF-Compatibility.md) for versions, methods and known failures.

- **Reader behavior matters.** A streaming ZIP reader may expect a ZIP header at byte zero. PAF starts with a PDF header. Some archive managers display PDF syntax in the ZIP comment.
- **The writer uses ZIP32.** Keep the archive below 4 GiB and at most 65,534 entries. It skips links and special files and does not preserve permissions or support encryption.
- **Keep the originals.** Rewriting either view in a conventional editor can break the other. Rebuild from the source directory when the contents change.

## Report a compatibility result

Try the canonical example without renaming it. Include your OS, application and version, how you opened it, and whether you could read eight pages or extract three files. If a filename change helped, record that separately.
