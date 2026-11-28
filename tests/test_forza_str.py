import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import forza_str as fs  # noqa: E402


def sample():
    return [
        fs.Entry(1, "Ford Focus ST", "IDS_DisplayName_1", 0),
        fs.Entry(7, "BMW M4", "IDS_DisplayName_7", 1),
        fs.Entry(300, "Ünïcode ★ name", "IDS_DisplayName_300", 2),
        fs.Entry(5, "", "IDS_Empty_5", 3),
    ]


def test_round_trip_is_exact():
    raw = fs.build(sample())
    back = fs.parse(raw)
    assert [(e.key, e.text, e.name, e.ordinal) for e in back] == \
        sorted([(e.key, e.text, e.name, e.ordinal) for e in sample()], key=lambda t: t[3])
    assert fs.build(back) == raw            # byte for byte


def test_bad_magic_and_truncation_raise_str_error():
    with pytest.raises(fs.StrError):
        fs.parse(b"NOPE" + bytes(100))
    with pytest.raises(fs.StrError):
        fs.parse(fs.build(sample())[:40])


def test_build_rejects_duplicates_and_non_ascii_names():
    with pytest.raises(fs.StrError):
        fs.build([fs.Entry(1, "a", "A", 0), fs.Entry(1, "b", "B", 1)])
    with pytest.raises(fs.StrError):
        fs.build([fs.Entry(1, "a", "Ünï", 0)])


def test_search_matches_text_name_and_key():
    ents = sample()
    assert [e.key for e in fs.search(ents, "bmw")] == [7]
    assert [e.key for e in fs.search(ents, "displayname_300")] == [300]
    assert [e.key for e in fs.search(ents, "300")] == [300]


def test_apply_edits_keeps_names_and_order_and_reports_missing():
    new, missing = fs.apply_edits(sample(), {7: "BMW M4 GTS", 999: "x"})
    assert missing == [999]
    e7 = next(e for e in new if e.key == 7)
    assert (e7.text, e7.name, e7.ordinal) == ("BMW M4 GTS", "IDS_DisplayName_7", 1)


def test_diff():
    a = sample()
    b, _ = fs.apply_edits(a, {1: "Focus RS"})
    b = [e for e in b if e.key != 5] + [fs.Entry(9, "New", "IDS_New_9", 9)]
    d = fs.diff(a, b)
    assert [e.key for e in d["added"]] == [9]
    assert [e.key for e in d["removed"]] == [5]
    assert [(o.key, n.text) for o, n in d["changed"]] == [(1, "Focus RS")]


def test_cli_export_edit_import(tmp_path, capsys):
    src = tmp_path / "cars.str"
    src.write_bytes(fs.build(sample()))
    js = tmp_path / "cars.json"
    assert fs.main(["export", str(src), str(js)]) == 0
    rows = json.loads(js.read_text(encoding="utf-8"))
    assert rows[2]["text"] == "Ünïcode ★ name"
    rows[1]["text"] = "BMW M4 Competition"
    js.write_text(json.dumps(rows), encoding="utf-8")
    out = tmp_path / "out.str"
    assert fs.main(["import", str(src), str(js), "-o", str(out)]) == 0
    assert {e.key: e.text for e in fs.parse(out.read_bytes())}[7] == "BMW M4 Competition"
    assert fs.main(["diff", str(src), str(out)]) == 1      # 1 = differences found
    assert "BMW M4 Competition" in capsys.readouterr().out


def test_cli_csv_edits_and_unknown_key_writes_nothing(tmp_path):
    src = tmp_path / "a.str"
    src.write_bytes(fs.build(sample()))
    csvf = tmp_path / "e.csv"
    csvf.write_text("key,text\n1,Focus RS\n999,ghost\n", encoding="utf-8")
    out = tmp_path / "o.str"
    assert fs.main(["import", str(src), str(csvf), "-o", str(out)]) == 2
    assert not out.exists()


def test_cli_search_exit_codes_and_missing_file(tmp_path, capsys):
    src = tmp_path / "a.str"
    src.write_bytes(fs.build(sample()))
    assert fs.main(["search", str(src), "focus"]) == 0
    assert fs.main(["search", str(src), "zzz"]) == 1
    assert fs.main(["info", str(tmp_path / "missing.str")]) == 2
    assert "error:" in capsys.readouterr().err


def test_cli_set(tmp_path):
    src, out = tmp_path / "a.str", tmp_path / "b.str"
    src.write_bytes(fs.build(sample()))
    assert fs.main(["set", str(src), "1", "Focus RS", "-o", str(out)]) == 0
    assert fs.main(["set", str(src), "42", "x", "-o", str(out)]) == 2
