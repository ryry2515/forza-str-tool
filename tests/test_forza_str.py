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


# ---- v0.2.0 ---------------------------------------------------------------------------------
def write_table(path, entries=None):
    path.write_bytes(fs.build(entries if entries is not None else sample()))
    return str(path)


def test_search_regex_and_bad_pattern():
    assert [e.key for e in fs.search(sample(), r"^BMW\s+M\d$", regex=True)] == [7]
    assert [e.key for e in fs.search(sample(), r"focus|bmw", regex=True)] == [1, 7]
    with pytest.raises(fs.StrError):
        fs.search(sample(), "(", regex=True)


def test_add_entry_appends_with_next_ordinal():
    new = fs.add_entry(sample(), 12, "IDS_New_12", "Fresh")
    assert new[-1].ordinal == 4 and new[-1].key == 12
    assert fs.parse(fs.build(new))[-1].text == "Fresh"
    with pytest.raises(fs.StrError):
        fs.add_entry(sample(), 7, "IDS_X", "dup key")
    with pytest.raises(fs.StrError):
        fs.add_entry(sample(), 99, "IDS_DisplayName_7", "dup name")


def test_replace_text_plain_ignore_case_regex_and_dry_run_semantics():
    ents, changed = fs.replace_text(sample(), "bmw", "BMW Motorsport", ignore_case=True)
    assert [(e.key, new) for e, new in changed] == [(7, "BMW Motorsport M4")]
    assert next(e for e in ents if e.key == 7).text == "BMW Motorsport M4"
    assert next(e for e in sample() if e.key == 7).text == "BMW M4"            # the input is not modified
    _, none = fs.replace_text(sample(), "bmw", "x")                           # case-sensitive by default
    assert none == []
    ents, changed = fs.replace_text(sample(), r"(\w+) (M\d)", r"\2 by \1", regex=True)
    assert next(e for e in ents if e.key == 7).text == "M4 by BMW"
    with pytest.raises(fs.StrError):
        fs.replace_text(sample(), "", "x")
    with pytest.raises(fs.StrError):
        fs.replace_text(sample(), "BMW", r"\9", regex=True)                   # group 9 does not exist


def test_replace_literal_replacement_is_not_a_template():
    ents, _ = fs.replace_text(sample(), "BMW", r"\1 & \g<0>")
    assert next(e for e in ents if e.key == 7).text == r"\1 & \g<0> M4"


def test_merge_adds_missing_keys_and_optionally_overwrites():
    base = sample()
    other = [fs.Entry(1, "Ford Focus RS", "IDS_DisplayName_1", 0),
             fs.Entry(50, "Mazda MX-5", "IDS_DisplayName_50", 1),
             fs.Entry(51, "clash", "IDS_DisplayName_7", 2)]                   # identifier used by key 7
    merged, added, updated, skipped = fs.merge_tables(base, other)
    assert (added, updated, skipped) == ([50], [], [51])
    assert next(e for e in merged if e.key == 1).text == "Ford Focus ST"      # not overwritten
    assert next(e for e in merged if e.key == 50).ordinal == 4
    merged, added, updated, skipped = fs.merge_tables(base, other, overwrite=True)
    assert updated == [1] and next(e for e in merged if e.key == 1).text == "Ford Focus RS"
    assert fs.parse(fs.build(merged))                                         # the result is a valid table


def test_validate_clean_table_and_notes():
    res = fs.validate(fs.build(sample()))
    assert res["problems"] == []
    assert fs.validate(b"garbage")["problems"]


def test_validate_finds_problems():
    ents = sample()
    ents[1] = fs.Entry(7, "bad\x01text", "IDS_DisplayName_1", 1)               # control char + duplicate identifier
    ents[2] = fs.Entry(300, "ok", "IDS_DisplayName_300", 1)                    # same ordinal as another entry
    problems = fs.validate(fs.build(ents))["problems"]
    joined = " ".join(problems)
    assert "control character" in joined and "identifier" in joined and "same ordinal" in joined


def test_validate_treats_ordinal_gaps_as_a_note_not_a_problem():
    # the game's own tables are not numbered 0..N-1: an unmodified real file must not be reported as broken
    ents = [fs.Entry(1, "a", "IDS_A_1", 3), fs.Entry(2, "b", "IDS_B_2", 10), fs.Entry(3, "c", "IDS_C_3", 11)]
    res = fs.validate(fs.build(ents))
    assert res["problems"] == []
    assert any("ordinals" in n for n in res["notes"])


def test_prefix_counts():
    ents = [fs.Entry(1, "a", "IDS_Car_1", 0), fs.Entry(2, "b", "IDS_Car_2", 1), fs.Entry(3, "c", "IDS_Menu_3", 2)]
    assert fs.prefix_counts(ents) == [("IDS_Car", 2), ("IDS_Menu", 1)]


def test_tsv_export_import_round_trip_with_tabs_and_newlines(tmp_path):
    ents = [fs.Entry(1, "line one\nline two\ttabbed", "IDS_A_1", 0), fs.Entry(2, 'quote " here', "IDS_B_2", 1)]
    src = write_table(tmp_path / "a.str", ents)
    tsv = tmp_path / "a.tsv"
    assert fs.main(["export", src, str(tsv)]) == 0
    assert "\t" in tsv.read_text(encoding="utf-8").splitlines()[0]
    out = tmp_path / "b.str"
    assert fs.main(["import", src, str(tsv), "-o", str(out)]) == 0
    assert out.read_bytes() == pathlib_read(src)                              # unchanged edits: identical file


def pathlib_read(path):
    with open(path, "rb") as f:
        return f.read()


def test_cli_find_walks_folders_and_skips_unreadable(tmp_path, capsys):
    (tmp_path / "sub").mkdir()
    write_table(tmp_path / "cars.str")
    write_table(tmp_path / "sub" / "more.str", [fs.Entry(1, "Another Focus", "IDS_X_1", 0)])
    (tmp_path / "broken.str").write_bytes(b"nope")
    (tmp_path / "readme.txt").write_text("focus")
    assert fs.main(["find", str(tmp_path), "focus"]) == 0
    cap = capsys.readouterr()
    assert "cars.str:1:IDS_DisplayName_1" in cap.out and "more.str:1:IDS_X_1" in cap.out
    assert "broken.str" in cap.err and "readme.txt" not in cap.out
    assert fs.main(["find", str(tmp_path), "zzzz"]) == 1


def test_cli_replace_dry_run_and_write(tmp_path, capsys):
    src = write_table(tmp_path / "a.str")
    out = tmp_path / "b.str"
    assert fs.main(["replace", src, "BMW", "Bayerische", "--dry-run"]) == 0
    assert not out.exists() and "would change" in capsys.readouterr().out
    assert fs.main(["replace", src, "BMW", "Bayerische"]) == 2                  # needs -o without --dry-run
    assert fs.main(["replace", src, "BMW", "Bayerische", "-o", str(out)]) == 0
    assert {e.key: e.text for e in fs.parse(out.read_bytes())}[7] == "Bayerische M4"
    assert fs.main(["replace", src, "nothing-matches", "x", "-o", str(tmp_path / "c.str")]) == 1


def test_cli_add_merge_validate(tmp_path, capsys):
    a = write_table(tmp_path / "a.str")
    out = tmp_path / "out.str"
    assert fs.main(["add", a, "77", "IDS_Added_77", "Brand new", "-o", str(out)]) == 0
    assert {e.key: e.text for e in fs.parse(out.read_bytes())}[77] == "Brand new"
    assert fs.main(["add", a, "7", "IDS_Other", "dup", "-o", str(out)]) == 2
    other = write_table(tmp_path / "other.str", [fs.Entry(500, "Merged in", "IDS_M_500", 0)])
    merged = tmp_path / "merged.str"
    assert fs.main(["merge", a, other, "-o", str(merged)]) == 0
    assert 500 in {e.key for e in fs.parse(merged.read_bytes())}
    capsys.readouterr()
    assert fs.main(["validate", a, str(merged)]) == 0
    assert "ok" in capsys.readouterr().out
    bad = tmp_path / "bad.str"
    bad.write_bytes(b"xxxx")
    assert fs.main(["validate", a, str(bad)]) == 1
    assert fs.main(["validate", str(tmp_path / "missing.str")]) == 1


def test_cli_info_shows_identifier_groups(tmp_path, capsys):
    src = write_table(tmp_path / "a.str")
    assert fs.main(["info", src]) == 0
    assert "IDS_DisplayName" in capsys.readouterr().out
