# Changelog

## 0.3.0

- **New: the Forza String Editor window** (`forza_str_gui.py`). Open a `.str`, search, double-click a line to edit it, Save / Save as (the original is kept once as `.bak`), export CSV.
- **Downloads:** a Windows `.exe` and a macOS app (Apple Silicon, not signed), built by GitHub Actions. `pip install` also gives a `forza-str-gui` command.
- Logo and app icon. 28 tests.

## 0.2.0

- New `validate` command: duplicate identifiers, ordinal gaps, control characters, and whether the file's layout matches this tool's writer.
- New `find FOLDER TEXT`: search every `.str` under a folder.
- New `replace` (plain or regex, case-insensitive option, `--dry-run` preview).
- New `merge BASE OTHER`: append the new keys of another table, optionally overwrite existing texts.
- New `add`: append one entry.
- `search --regex`; `.tsv` export and import; `info` now lists the most common identifier groups.
- 13 more tests (23 in total).

## 0.1.0

First release: `info`, `dump`, `search`, `set`, `export`, `import`, `diff`.
