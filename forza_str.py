#!/usr/bin/env python3
"""forza-str-tool: read, search, diff and edit Forza Horizon 1 `.str` string tables (LSB2).

Usage:
  forza_str.py info     FILE.str
  forza_str.py dump     FILE.str [--format table|json|csv]
  forza_str.py search   FILE.str TEXT [--regex]
  forza_str.py find     FOLDER TEXT [--regex]            (search every .str under a folder)
  forza_str.py set      FILE.str KEY "new text" -o OUT.str
  forza_str.py add      FILE.str KEY IDENTIFIER "text" -o OUT.str
  forza_str.py replace  FILE.str FIND REPLACEMENT [-i] [--regex] [--dry-run] -o OUT.str
  forza_str.py export   FILE.str OUT.json|OUT.csv|OUT.tsv
  forza_str.py import   FILE.str EDITS.json|EDITS.csv|EDITS.tsv -o OUT.str
  forza_str.py merge    BASE.str OTHER.str -o OUT.str [--overwrite]
  forza_str.py validate FILE.str [FILE.str ...]
  forza_str.py diff     A.str B.str

Edits change the text of entries; identifiers and order are kept (add and merge append new entries at the end).
Standard library only.

File layout (big-endian): "LSB2", u32 0x01000000, u32 0x02000000, u32 0x24 (header size), u32 4,
then 4 chunk offsets: text (key -> UTF-16 string), names (key -> ASCII identifier, e.g.
IDS_DisplayName_41), an unused slot, and the key order.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import struct
import sys
from collections import Counter
from dataclasses import dataclass

__version__ = "0.3.1"


class StrError(ValueError):
    """The file is not a valid LSB2 string table, or an edit cannot be applied."""


@dataclass
class Entry:
    key: int
    text: str
    name: str      # source identifier, e.g. IDS_DisplayName_41
    ordinal: int


def parse(data: bytes) -> list[Entry]:
    """Bytes of a .str file -> entries (in ordinal order)."""
    if data[:4] != b"LSB2":
        raise StrError("not an LSB2 string table (missing 'LSB2' header)")
    try:
        _hsize, n = struct.unpack_from(">II", data, 12)
        offs = struct.unpack_from(f">{n}I", data, 20)
        c0, c1 = offs[0], offs[1]
        count = struct.unpack_from(">I", data, c0 + 4)[0]
        ents = [struct.unpack_from(">HI", data, c0 + 8 + 6 * i) for i in range(count)]
        pool = c0 + 8 + 6 * (count + 1)
        text = {}
        for key, off in ents:
            s = e = pool + 2 * off
            while data[e:e + 2] != b"\0\0":
                if e + 2 > len(data):
                    raise StrError("unterminated string")
                e += 2
            text[key] = data[s:e].decode("utf-16-be")
        count1 = struct.unpack_from(">I", data, c1 + 4)[0]
        pool1 = c1 + 8 + 8 * count1
        out = []
        for i in range(count1):
            key, ordinal, _, off = struct.unpack_from(">HHHH", data, c1 + 8 + 8 * i)
            o = pool1 + off
            out.append(Entry(key, text.get(key, ""), data[o:data.index(b"\0", o)].decode("ascii"), ordinal))
    except (struct.error, IndexError, ValueError, UnicodeDecodeError) as exc:
        if isinstance(exc, StrError):
            raise
        raise StrError(f"damaged or truncated string table ({exc})") from exc
    return sorted(out, key=lambda e: e.ordinal)


def _chunk(body: bytes) -> bytes:
    return struct.pack(">I", 4 + len(body)) + body


def build(entries: list[Entry]) -> bytes:
    """Entries -> bytes of a .str file."""
    keys = [e.key for e in entries]
    if len(set(keys)) != len(keys):
        raise StrError("duplicate keys")
    for e in entries:
        if not 0 <= e.key <= 0xFFFE:
            raise StrError(f"key {e.key} out of range")
        try:
            e.name.encode("ascii")
        except UnicodeEncodeError:
            raise StrError(f"identifier {e.name!r} must be plain ASCII") from None
    ents = sorted(entries, key=lambda e: e.key)
    pool, offs = bytearray(), []
    for e in ents:
        offs.append(len(pool) // 2)
        pool += e.text.encode("utf-16-be") + b"\0\0"
    body = b"".join(struct.pack(">HI", e.key, o) for e, o in zip(ents, offs))
    body += struct.pack(">HI", 0xFFFF, len(pool) // 2)
    c0 = _chunk(struct.pack(">I", len(ents)) + body + bytes(pool) + b"\0\0")
    npool, noffs = bytearray(), {}
    for e in sorted(ents, key=lambda e: e.ordinal):
        noffs[e.key] = len(npool)
        npool += e.name.encode("ascii") + b"\0"
    body = b"".join(struct.pack(">HHHH", e.key, e.ordinal, 0, noffs[e.key]) for e in ents)
    c1 = _chunk(struct.pack(">I", len(ents)) + body + bytes(npool))
    by_ord = sorted(ents, key=lambda e: e.ordinal)
    c2 = _chunk(struct.pack(">I", len(by_ord)) + struct.pack(f">{len(by_ord)}H", *(e.key for e in by_ord)))
    o0 = 0x24
    o1 = o0 + len(c0)
    o2 = o1 + len(c1)
    head = b"LSB2" + struct.pack(">IIII", 0x01000000, 0x02000000, 0x24, 4) + struct.pack(">4I", o0, o1, 0, o2)
    return head + c0 + c1 + c2


# ---- operations ---------------------------------------------------------------------------
def _regex(pattern: str, flags: int = 0):
    try:
        return re.compile(pattern, flags)
    except re.error as exc:
        raise StrError(f"bad regular expression: {exc}") from exc


def search(entries: list[Entry], needle: str, regex: bool = False) -> list[Entry]:
    """Entries whose text or identifier contains `needle` (case-insensitive), or whose key equals it."""
    if regex:
        rx = _regex(needle, re.IGNORECASE)
        return [e for e in entries if rx.search(e.text) or rx.search(e.name) or needle == str(e.key)]
    n = needle.lower()
    return [e for e in entries if n in e.text.lower() or n in e.name.lower() or n == str(e.key)]


def find_in_dir(root: str, needle: str, regex: bool = False) -> tuple[list[tuple[str, Entry]], list[str]]:
    """Search every .str file under `root`. Returns ([(path, entry)], [files that could not be read])."""
    hits, unreadable = [], []
    for folder, _dirs, files in os.walk(root):
        for fn in sorted(files):
            if not fn.lower().endswith(".str"):
                continue
            path = os.path.join(folder, fn)
            try:
                with open(path, "rb") as f:
                    ents = parse(f.read())
            except (StrError, OSError):
                unreadable.append(path)
                continue
            hits.extend((path, e) for e in search(ents, needle, regex))
    return hits, unreadable


def add_entry(entries: list[Entry], key: int, name: str, text: str) -> list[Entry]:
    """Append a new entry (it gets the next free ordinal). The key and identifier must not exist yet."""
    if any(e.key == key for e in entries):
        raise StrError(f"key {key} already exists")
    if any(e.name == name for e in entries):
        raise StrError(f"identifier {name!r} already exists")
    nxt = max((e.ordinal for e in entries), default=-1) + 1
    return [*entries, Entry(key, text, name, nxt)]


def replace_text(entries: list[Entry], find: str, repl: str, *, regex: bool = False,
                 ignore_case: bool = False) -> tuple[list[Entry], list[tuple[Entry, str]]]:
    """Find and replace inside the texts. Returns (new entries, [(old entry, new text)] for the changed ones).
    With regex=True the replacement may use \\1 style group references."""
    if not find:
        raise StrError("nothing to find")
    rx = _regex(find if regex else re.escape(find), re.IGNORECASE if ignore_case else 0)
    out, changed = [], []
    for e in entries:
        try:
            new = rx.sub(repl if regex else (lambda _m: repl), e.text)
        except (re.error, IndexError) as exc:
            raise StrError(f"bad replacement: {exc}") from exc
        if new != e.text:
            changed.append((e, new))
        out.append(Entry(e.key, new, e.name, e.ordinal))
    return out, changed


def merge_tables(base: list[Entry], other: list[Entry], overwrite: bool = False):
    """Bring entries of `other` into `base`: keys that are missing are appended; with overwrite=True the text of
    keys that exist in both is replaced too. A new key whose identifier is already used by a different key is
    skipped. Returns (entries, added keys, updated keys, skipped keys)."""
    by_key = {e.key: e for e in base}
    names = {e.name: e.key for e in base}
    out = [Entry(e.key, e.text, e.name, e.ordinal) for e in base]
    pos = {e.key: i for i, e in enumerate(out)}
    nxt = max((e.ordinal for e in base), default=-1) + 1
    added, updated, skipped = [], [], []
    for e in sorted(other, key=lambda e: e.ordinal):
        if e.key in by_key:
            if overwrite and e.text != by_key[e.key].text:
                out[pos[e.key]].text = e.text
                updated.append(e.key)
        elif e.name in names:
            skipped.append(e.key)
        else:
            out.append(Entry(e.key, e.text, e.name, nxt))
            pos[e.key] = len(out) - 1
            names[e.name] = e.key
            nxt += 1
            added.append(e.key)
    return out, added, updated, skipped


def validate(data: bytes) -> dict[str, list[str]]:
    """Check a table. `problems` are things that look wrong; `notes` are harmless facts."""
    try:
        ents = parse(data)
    except StrError as exc:
        return {"problems": [str(exc)], "notes": []}
    problems, notes = [], []
    if not ents:
        notes.append("the table is empty")
    for name, n in Counter(e.name for e in ents).items():
        if n > 1:
            problems.append(f"identifier {name!r} is used by {n} entries")
    ords = sorted(e.ordinal for e in ents)
    if len(set(ords)) != len(ords):
        problems.append("two entries share the same ordinal")
    elif ords != list(range(len(ents))):
        notes.append("ordinals are not 0..N-1 without gaps (normal for the game's own files; they are kept as they are)")
    for e in ents:
        if not e.name:
            problems.append(f"key {e.key} has an empty identifier")
        if any(ord(c) < 32 and c not in "\n\r\t" for c in e.text):
            problems.append(f"key {e.key} contains a control character")
    try:
        if build(ents) != data:
            notes.append("the file's layout differs from this tool's writer: saving it rewrites the layout "
                         "(texts and identifiers are unchanged)")
    except StrError as exc:
        problems.append(str(exc))
    return {"problems": problems, "notes": notes}


def prefix_counts(entries: list[Entry]) -> list[tuple[str, int]]:
    """Identifier prefixes, most common first: IDS_DisplayName_41 -> IDS_DisplayName."""
    c = Counter(re.sub(r"_?\d+$", "", e.name) or e.name for e in entries)
    return c.most_common()


def apply_edits(entries: list[Entry], edits: dict[int, str]) -> tuple[list[Entry], list[int]]:
    """Replace the text of existing keys. Returns (new entries, keys that do not exist)."""
    by_key = {e.key: e for e in entries}
    missing = [k for k in edits if k not in by_key]
    out = [Entry(e.key, edits.get(e.key, e.text), e.name, e.ordinal) for e in entries]
    return out, missing


def diff(a: list[Entry], b: list[Entry]) -> dict[str, list]:
    da, db = {e.key: e for e in a}, {e.key: e for e in b}
    return {
        "added": [db[k] for k in sorted(db.keys() - da.keys())],
        "removed": [da[k] for k in sorted(da.keys() - db.keys())],
        "changed": [(da[k], db[k]) for k in sorted(da.keys() & db.keys()) if da[k].text != db[k].text],
    }


def to_json(entries: list[Entry]) -> str:
    return json.dumps([{"key": e.key, "name": e.name, "text": e.text} for e in entries],
                      ensure_ascii=False, indent=2) + "\n"


def to_csv(entries: list[Entry], delimiter: str = ",") -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n", delimiter=delimiter)
    w.writerow(["key", "name", "text"])
    for e in entries:
        w.writerow([e.key, e.name, e.text])
    return buf.getvalue()


def load_edits(path: str) -> dict[int, str]:
    """Read edits from a .json (list of {key, text}), .csv or .tsv (key and text columns) file."""
    with open(path, encoding="utf-8", newline="") as f:
        raw = f.read()
    try:
        if path.lower().endswith(".json"):
            rows = json.loads(raw)
            if not isinstance(rows, list):
                raise StrError("JSON must be a list of {key, text} objects")
        else:
            rows = list(csv.DictReader(io.StringIO(raw), delimiter="\t" if path.lower().endswith(".tsv") else ","))
        return {int(r["key"]): str(r["text"]) for r in rows}
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        if isinstance(exc, StrError):
            raise
        raise StrError(f"cannot read edits from {path}: {exc}") from exc


# ---- command line --------------------------------------------------------------------------
def _read(path: str) -> list[Entry]:
    with open(path, "rb") as f:
        return parse(f.read())


def _write(path: str, entries: list[Entry]) -> None:
    data = build(entries)                     # build first: a failure must not leave a half-written file
    with open(path, "wb") as f:
        f.write(data)


def _table(entries: list[Entry]) -> str:
    lines = [f"{'KEY':>6}  {'IDENTIFIER':<34} TEXT"]
    for e in entries:
        lines.append(f"{e.key:>6}  {e.name:<34} {e.text}")
    return "\n".join(lines) + "\n"


def _delim(path: str) -> str:
    return "\t" if path.lower().endswith(".tsv") else ","


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="forza_str", description=__doc__.split("\n")[0])
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("info", help="entry count, key range, identifier groups"); s.add_argument("file")
    s = sub.add_parser("dump", help="print every entry"); s.add_argument("file"); s.add_argument("--format", choices=["table", "json", "csv"], default="table")
    s = sub.add_parser("search", help="search one table"); s.add_argument("file"); s.add_argument("text"); s.add_argument("--regex", action="store_true")
    s = sub.add_parser("find", help="search every .str under a folder"); s.add_argument("folder"); s.add_argument("text"); s.add_argument("--regex", action="store_true")
    s = sub.add_parser("set", help="change one entry's text"); s.add_argument("file"); s.add_argument("key", type=int); s.add_argument("text"); s.add_argument("-o", "--output", required=True)
    s = sub.add_parser("add", help="append a new entry"); s.add_argument("file"); s.add_argument("key", type=int); s.add_argument("name"); s.add_argument("text"); s.add_argument("-o", "--output", required=True)
    s = sub.add_parser("replace", help="find and replace inside the texts"); s.add_argument("file"); s.add_argument("find"); s.add_argument("replacement")
    s.add_argument("-i", "--ignore-case", action="store_true"); s.add_argument("--regex", action="store_true"); s.add_argument("--dry-run", action="store_true"); s.add_argument("-o", "--output")
    s = sub.add_parser("export", help="save all entries as .json, .csv or .tsv"); s.add_argument("file"); s.add_argument("output")
    s = sub.add_parser("import", help="apply edits from .json, .csv or .tsv"); s.add_argument("file"); s.add_argument("edits"); s.add_argument("-o", "--output", required=True)
    s = sub.add_parser("merge", help="bring new (and with --overwrite, changed) entries from another table"); s.add_argument("base"); s.add_argument("other"); s.add_argument("-o", "--output", required=True); s.add_argument("--overwrite", action="store_true")
    s = sub.add_parser("validate", help="check one or more tables"); s.add_argument("files", nargs="+")
    s = sub.add_parser("diff", help="compare two tables"); s.add_argument("a"); s.add_argument("b")
    a = p.parse_args(argv)
    out = sys.stdout
    try:
        if a.cmd == "info":
            ents = _read(a.file)
            longest = max(ents, key=lambda e: len(e.text), default=None)
            print(f"{a.file}: {len(ents)} entries; keys {min((e.key for e in ents), default=0)}..{max((e.key for e in ents), default=0)}")
            if longest:
                print(f"longest text: key {longest.key} ({len(longest.text)} characters)")
            groups = prefix_counts(ents)
            for name, n in groups[:8]:
                print(f"  {n:>6}  {name}")
            if len(groups) > 8:
                print(f"  ... and {len(groups) - 8} more identifier groups")
        elif a.cmd == "dump":
            ents = _read(a.file)
            out.write({"table": _table, "json": to_json, "csv": to_csv}[a.format](ents))
        elif a.cmd == "search":
            hits = search(_read(a.file), a.text, a.regex)
            out.write(_table(hits))
            return 0 if hits else 1
        elif a.cmd == "find":
            hits, unreadable = find_in_dir(a.folder, a.text, a.regex)
            for path, e in hits:
                print(f"{path}:{e.key}:{e.name}: {e.text}")
            for path in unreadable:
                print(f"skipped (not a readable string table): {path}", file=sys.stderr)
            return 0 if hits else 1
        elif a.cmd == "set":
            ents, missing = apply_edits(_read(a.file), {a.key: a.text})
            if missing:
                raise StrError(f"key {a.key} does not exist in {a.file}")
            _write(a.output, ents)
            print(f"wrote {a.output}")
        elif a.cmd == "add":
            _write(a.output, add_entry(_read(a.file), a.key, a.name, a.text))
            print(f"wrote {a.output}")
        elif a.cmd == "replace":
            if not a.dry_run and not a.output:
                raise StrError("give -o OUT.str, or --dry-run to only preview")
            ents, changed = replace_text(_read(a.file), a.find, a.replacement, regex=a.regex, ignore_case=a.ignore_case)
            for e, new in changed:
                print(f"~ {e.key} {e.name}: {e.text!r} -> {new!r}")
            print(f"{len(changed)} entr{'y' if len(changed) == 1 else 'ies'} {'would change' if a.dry_run else 'changed'}")
            if not a.dry_run:
                _write(a.output, ents)
                print(f"wrote {a.output}")
            return 0 if changed else 1
        elif a.cmd == "export":
            ents = _read(a.file)
            if a.output.lower().endswith((".csv", ".tsv")):
                text = to_csv(ents, _delim(a.output))
            else:
                text = to_json(ents)
            with open(a.output, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            print(f"wrote {a.output} ({len(ents)} entries)")
        elif a.cmd == "import":
            ents, missing = apply_edits(_read(a.file), load_edits(a.edits))
            if missing:
                raise StrError("keys not in the table (nothing written): " + ", ".join(map(str, missing)))
            _write(a.output, ents)
            print(f"wrote {a.output}")
        elif a.cmd == "merge":
            ents, added, updated, skipped = merge_tables(_read(a.base), _read(a.other), a.overwrite)
            _write(a.output, ents)
            print(f"wrote {a.output}: {len(added)} added, {len(updated)} updated"
                  + (f", {len(skipped)} skipped (identifier already used by another key: {', '.join(map(str, skipped))})" if skipped else ""))
        elif a.cmd == "validate":
            bad = False
            for path in a.files:
                try:
                    with open(path, "rb") as f:
                        res = validate(f.read())
                except OSError as exc:
                    print(f"{path}: cannot read ({exc})")
                    bad = True
                    continue
                if res["problems"]:
                    bad = True
                    print(f"{path}: {len(res['problems'])} problem(s)")
                    for line in res["problems"]:
                        print(f"  ! {line}")
                else:
                    print(f"{path}: ok")
                for line in res["notes"]:
                    print(f"  note: {line}")
            return 1 if bad else 0
        elif a.cmd == "diff":
            d = diff(_read(a.a), _read(a.b))
            for e in d["added"]:
                print(f"+ {e.key} {e.name}: {e.text}")
            for e in d["removed"]:
                print(f"- {e.key} {e.name}: {e.text}")
            for old, new in d["changed"]:
                print(f"~ {old.key} {old.name}: {old.text!r} -> {new.text!r}")
            return 1 if any(d.values()) else 0
    except (StrError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
