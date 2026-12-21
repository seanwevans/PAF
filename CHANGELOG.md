# Release notes

## PAF 1.0 Draft 01

The specification is still the example. This time you can rebuild it from its own attachments.

Download `PAF-1.0-draft.1.paf` and its checksum. Read eight pages, extract ten files, then run `python -m pip install -r requirements.txt` and `python build_example.py rebuilt.paf` in the extracted directory.

- Prepend a static PDF with `--cover`. Embed index glyphs with `--font`.
- Validate the two views with `validate.py` or use `--verify` when writing.
- Generate .paf by default. Exclude .git, .env and .env.* unless explicitly included.
- Identify Draft 01 with a PDF catalog marker. Set SOURCE_DATE_EPOCH for repeatable ZIP timestamps.
- Use shorter PDF strings for ASCII paths. Add automated tests and a GitHub Actions workflow.

Draft 00 remains available unchanged. This is an experimental release. Reports from Acrobat, Preview, Windows Explorer and Archive Utility are especially welcome.
