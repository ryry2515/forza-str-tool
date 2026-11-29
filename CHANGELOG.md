# Changelog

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
