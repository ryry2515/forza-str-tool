"""The window's logic is tested without a window (importing the module must not need Tk)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import forza_str as fs  # noqa: E402
import forza_str_gui as g  # noqa: E402


def sample():
    return [fs.Entry(1, "Ford Focus ST", "IDS_DisplayName_1", 0),
            fs.Entry(7, "BMW M4\nsecond line", "IDS_DisplayName_7", 1),
            fs.Entry(300, "Audi RS4", "IDS_Menu_300", 2)]


def test_rows_filter_by_text_identifier_or_key():
    m = g.TableModel(sample())
    assert [e.key for e in m.rows()] == [1, 7, 300]
    assert [e.key for e in m.rows("audi")] == [300]
    assert [e.key for e in m.rows("displayname")] == [1, 7]
    assert [e.key for e in m.rows("300")] == [300]
    assert m.rows("zzz") == []


def test_edits_are_tracked_and_reverting_to_the_original_clears_them():
    m = g.TableModel(sample())
    assert not m.dirty
    m.set_text(1, "Focus RS")
    assert m.dirty and m.edits == {1: "Focus RS"}
    assert [e.key for e in m.rows("focus rs")] == [1]          # search sees the edited text
    m.set_text(1, "Ford Focus ST")                              # back to the original
    assert not m.dirty


def test_to_bytes_commit_and_round_trip():
    m = g.TableModel(sample())
    m.set_text(7, "BMW M4 Competition")
    data = m.to_bytes()
    back = {e.key: e.text for e in fs.parse(data)}
    assert back[7] == "BMW M4 Competition" and back[1] == "Ford Focus ST"
    m.commit()
    assert not m.dirty and m.text(m.entries[1]) == "BMW M4 Competition"
    assert g.TableModel(fs.parse(data)).to_bytes() == data      # unchanged table: identical bytes


def test_unchanged_model_writes_the_same_bytes_as_the_library():
    assert g.TableModel(sample()).to_bytes() == fs.build(sample())


def test_one_line_flattens_newlines_and_shortens():
    assert g.one_line("a\nb") == "a ¶ b"
    assert g.one_line("x" * 500, 20).endswith("…") and len(g.one_line("x" * 500, 20)) == 20
