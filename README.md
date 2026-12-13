<p align="center"><img src="docs/banner.svg" alt="forza-str-tool: read, search, diff and edit Forza Horizon 1 .str string tables" width="100%"></p>

<p align="center">
  <a href="https://github.com/ryry2515/forza-str-tool/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/ryry2515/forza-str-tool/actions/workflows/tests.yml/badge.svg"></a>
  <img alt="License" src="https://img.shields.io/badge/license-MIT-green">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776ab">
  <img alt="Dependencies" src="https://img.shields.io/badge/dependencies-none-brightgreen">
</p>

Forza Horizon 1 keeps its text (car names, menu labels) in `.str` files. This is a small command-line tool to **read, search, compare and edit** them, so you can rename a car or translate a menu without a hex editor. One Python file, no dependencies.

> You need your own copy of the game. Nothing from the game is in this repository. Keep a backup of any file you change.

## Works on Windows, macOS and Linux

It is one Python file with no dependencies, so it runs anywhere Python 3.10 or newer does. The tests run on all three in GitHub Actions.

## The window

Prefer clicking to typing? Open **Forza String Editor**: open a `.str` file, search it, double-click a line to change its text, then Save as. Edited lines are highlighted, and Save keeps the original once as `.bak`.

- **Windows:** download `ForzaStrTool-<version>-windows.zip` from [Releases](https://github.com/ryry2515/forza-str-tool/releases/latest), unzip it and double-click `ForzaStrTool.exe`. No Python needed.
- **Mac (Apple Silicon):** download `ForzaStrTool-<version>-macos-arm64.zip`, unzip it and open the app. The first time, right-click it and choose Open (the app is not signed by Apple).
- **Anywhere with Python:** `python forza_str_gui.py` (needs Tk; `pip install` gives a `forza-str-gui` command).

Windows may show **"Windows protected your PC"** because the program is not code-signed (a signing certificate costs money). Click **More info**, then **Run anyway**. To be sure the file is the real one, compare its SHA-256 with the `.sha256` file on the Releases page.

## Quick start

```
python forza_str.py dump cars.str                 # list every key, identifier and text
python forza_str.py search cars.str "ford focus"  # find by text, identifier or key
python forza_str.py set cars.str 41 "Focus RS" -o cars_new.str
```

Or install it to get a `forza-str` command: `pip install "forza-str-tool @ git+https://github.com/ryry2515/forza-str-tool"`

## Commands

| Command | What it does |
|---|---|
| `info FILE` | Entry count, key range, longest text and the most common identifier groups |
| `dump FILE [--format table\|json\|csv]` | Print every entry |
| `search FILE TEXT [--regex]` | Case-insensitive search in text and identifiers, or an exact key. Exit code 1 when nothing matches |
| `find FOLDER TEXT [--regex]` | Search **every `.str` under a folder**: which table holds this string? |
| `set FILE KEY "text" -o OUT` | Change one entry |
| `add FILE KEY IDENTIFIER "text" -o OUT` | Append a new entry (refuses a key or identifier that already exists) |
| `replace FILE FIND REPL [-i] [--regex] [--dry-run] -o OUT` | Find and replace inside the texts. `--dry-run` shows what would change and writes nothing |
| `export FILE OUT.json` / `.csv` / `.tsv` | Save all entries for editing in a spreadsheet or editor |
| `import FILE EDITS -o OUT` | Apply a JSON, CSV or TSV of `key,text` edits. If any key is unknown, **nothing is written** |
| `merge BASE OTHER -o OUT [--overwrite]` | Bring entries from another table: new keys are appended, existing ones kept (or replaced with `--overwrite`) |
| `validate FILE...` | Check tables for duplicate identifiers, repeated ordinals and control characters. Exit code 1 on problems |
| `diff A B` | Show added, removed and changed entries. Exit code 1 when they differ |

### Bulk editing

```
python forza_str.py export cars.str cars.csv      # edit the "text" column in a spreadsheet
python forza_str.py import cars.str cars.csv -o cars_new.str
python forza_str.py diff cars.str cars_new.str    # check exactly what changed
```

### Renaming and translating

```
python forza_str.py replace cars.str "Ford" "Ford Motor Co." --dry-run     # preview
python forza_str.py replace cars.str "Ford" "Ford Motor Co." -o cars_new.str
python forza_str.py find "C:\\game\\media\\stringtables" "focus st"        # which file has it?
python forza_str.py merge translated.str updated_original.str -o merged.str  # pull in strings added by a game update
python forza_str.py validate cars_new.str                                  # sanity check before you copy it into the game
```

`set`, `import` and `replace` change only the **text** of existing keys. Identifiers, keys and order are kept, and an unchanged table is written back byte for byte. `add` and `merge` append new entries at the end.

## Use it as a library

```python
import forza_str as fs

entries = fs.parse(open("cars.str", "rb").read())
hits = fs.search(entries, "focus")
new, missing = fs.apply_edits(entries, {41: "Focus RS"})
new, changed = fs.replace_text(new, "Ford", "Ford Motor Co.")
print(fs.validate(fs.build(new)))          # {"problems": [], "notes": []}
open("cars_new.str", "wb").write(fs.build(new))
```

## The format

Big-endian. `"LSB2"`, then three header words and a table of four chunk offsets: the **text** chunk (key to UTF-16 string), the **names** chunk (key to ASCII identifier such as `IDS_DisplayName_41`), an unused slot, and the **order** chunk. Keys are unsigned 16-bit numbers. The writer here produces the same bytes as the string-table code in [ForzaPartTool](https://github.com/ryry2515/ForzaPartTool), which round-trips the game's own tables.

## Tests

```
pip install pytest
python -m pytest tests
```

The tests build tables in memory, so they need no game files. They cover round trips, damaged files, search, edits, replace, merge, validate, diff and every command.

## Related

- [ForzaPartTool](https://github.com/ryry2515/ForzaPartTool): desktop editor for FH1 cars
- [forza-xds-tool](https://github.com/ryry2515/forza-xds-tool): FH1 texture viewer and converter

Licence: MIT. Not affiliated with Microsoft, Turn 10 or Playground Games.
