#!/usr/bin/env python3
"""forza-str-tool: read, search, diff and edit Forza Horizon 1 `.str` string tables (LSB2).

Usage:
  forza_str.py info   FILE.str
  forza_str.py dump   FILE.str [--format table|json|csv]
  forza_str.py search FILE.str TEXT
  forza_str.py set    FILE.str KEY "new text" -o OUT.str
  forza_str.py export FILE.str OUT.json|OUT.csv
  forza_str.py import FILE.str EDITS.json|EDITS.csv -o OUT.str
  forza_str.py diff   A.str B.str

Only the text of existing keys is changed; identifiers and order are kept. Standard library only.

File layout (big-endian): "LSB2", u32 0x01000000, u32 0x02000000, u32 0x24 (header size), u32 4,
then 4 chunk offsets: text (key -> UTF-16 string), names (key -> ASCII identifier, e.g.
IDS_DisplayName_41), an unused slot, and the key order.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import struct
import sys
from dataclasses import dataclass

__version__ = "0.1.0"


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
def search(entries: list[Entry], needle: str) -> list[Entry]:
    n = needle.lower()
    return [e for e in entries if n in e.text.lower() or n in e.name.lower() or n == str(e.key)]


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


def to_csv(entries: list[Entry]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["key", "name", "text"])
    for e in entries:
        w.writerow([e.key, e.name, e.text])
    return buf.getvalue()


def load_edits(path: str) -> dict[int, str]:
    """Read edits from a .json (list of {key, text}) or .csv (key,text columns) file."""
    with open(path, encoding="utf-8", newline="") as f:
        raw = f.read()
    try:
        if path.lower().endswith(".json"):
            rows = json.loads(raw)
            if not isinstance(rows, list):
                raise StrError("JSON must be a list of {key, text} objects")
        else:
            rows = list(csv.DictReader(io.StringIO(raw)))
        return {int(r["key"]): str(r["text"]) for r in rows}
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        if isinstance(exc, StrError):
            raise
        raise StrError(f"cannot read edits from {path}: {exc}") from exc


# ---- command line --------------------------------------------------------------------------
def _read(path: str) -> list[Entry]:
    with open(path, "rb") as f:
        return parse(f.read())


def _table(entries: list[Entry]) -> str:
    lines = [f"{'KEY':>6}  {'IDENTIFIER':<34} TEXT"]
    for e in entries:
        lines.append(f"{e.key:>6}  {e.name:<34} {e.text}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="forza_str", description=__doc__.split("\n")[0])
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("info"); s.add_argument("file")
    s = sub.add_parser("dump"); s.add_argument("file"); s.add_argument("--format", choices=["table", "json", "csv"], default="table")
    s = sub.add_parser("search"); s.add_argument("file"); s.add_argument("text")
    s = sub.add_parser("set"); s.add_argument("file"); s.add_argument("key", type=int); s.add_argument("text"); s.add_argument("-o", "--output", required=True)
    s = sub.add_parser("export"); s.add_argument("file"); s.add_argument("output")
    s = sub.add_parser("import"); s.add_argument("file"); s.add_argument("edits"); s.add_argument("-o", "--output", required=True)
    s = sub.add_parser("diff"); s.add_argument("a"); s.add_argument("b")
    a = p.parse_args(argv)
    out = sys.stdout
    try:
        if a.cmd == "info":
            ents = _read(a.file)
            longest = max(ents, key=lambda e: len(e.text), default=None)
            print(f"{a.file}: {len(ents)} entries; keys {min((e.key for e in ents), default=0)}..{max((e.key for e in ents), default=0)}")
            if longest:
                print(f"longest text: key {longest.key} ({len(longest.text)} characters)")
        elif a.cmd == "dump":
            ents = _read(a.file)
            out.write({"table": _table, "json": to_json, "csv": to_csv}[a.format](ents))
        elif a.cmd == "search":
            hits = search(_read(a.file), a.text)
            out.write(_table(hits))
            return 0 if hits else 1
        elif a.cmd == "set":
            ents, missing = apply_edits(_read(a.file), {a.key: a.text})
            if missing:
                raise StrError(f"key {a.key} does not exist in {a.file}")
            open(a.output, "wb").write(build(ents))
            print(f"wrote {a.output}")
        elif a.cmd == "export":
            ents = _read(a.file)
            text = to_csv(ents) if a.output.lower().endswith(".csv") else to_json(ents)
            with open(a.output, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            print(f"wrote {a.output} ({len(ents)} entries)")
        elif a.cmd == "import":
            ents, missing = apply_edits(_read(a.file), load_edits(a.edits))
            if missing:
                raise StrError("keys not in the table (nothing written): " + ", ".join(map(str, missing)))
            open(a.output, "wb").write(build(ents))
            print(f"wrote {a.output}")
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
