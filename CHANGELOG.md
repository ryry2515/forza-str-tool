# Changelog

## Unreleased

- **New look for the window.** Dark by default (with a Light/Dark button that is remembered), system font, flat surfaces, thin separators, a blue accent, a dark title bar on Windows, an empty-state screen with an Open button, and a roomier edit dialog (Esc cancels, Ctrl+Enter saves). Ctrl+O and Ctrl+S work. `FORZA_STR_THEME=light` or `dark` forces a look.

## 0.3.1

- **Fix: `validate` no longer calls the game's own files broken.** Real tables do not number their entries 0..N-1; that is now a note, and only two entries sharing an ordinal is a problem. (Found by running it on a real `Data_Car.str`.)
- Checked on a real table with 352 entries: export to JSON and import back is byte-identical, a single-line edit changes exactly that line, CSV export works.
- The window has one clean toolbar row with a small logo.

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
