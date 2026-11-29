#!/usr/bin/env python3
"""Forza String Editor: a small window for Forza Horizon 1 .str string tables.

Open a table, search it, double-click a line to change its text, save. Needs only Python (Tk comes with it).
Run:  python forza_str_gui.py [file.str]
"""
from __future__ import annotations

import os
import shutil
import sys

import forza_str as fs

TITLE = "Forza String Editor"
__version__ = fs.__version__


class TableModel:
    """The table and the edits made to it, with no window involved (so it can be tested)."""

    def __init__(self, entries):
        self.entries = list(entries)
        self.edits: dict[int, str] = {}

    def text(self, e) -> str:
        return self.edits.get(e.key, e.text)

    def rows(self, needle: str = ""):
        n = needle.strip().lower()
        return [e for e in self.entries
                if not n or n in self.text(e).lower() or n in e.name.lower() or n == str(e.key)]

    def set_text(self, key: int, text: str) -> None:
        original = next(e for e in self.entries if e.key == key).text
        if text == original:
            self.edits.pop(key, None)
        else:
            self.edits[key] = text

    @property
    def dirty(self) -> bool:
        return bool(self.edits)

    def current_entries(self):
        return [fs.Entry(e.key, self.text(e), e.name, e.ordinal) for e in self.entries]

    def to_bytes(self) -> bytes:
        return fs.build(self.current_entries())

    def commit(self) -> None:
        """The edits are saved: they become the new original."""
        self.entries = self.current_entries()
        self.edits.clear()


def one_line(text: str, limit: int = 160) -> str:
    flat = text.replace("\r\n", "\n").replace("\n", " ¶ ")
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


def run(path: str | None = None) -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title(TITLE)
    root.geometry("1180x720")
    root.minsize(1000, 400)
    import forza_str_ui as ui
    ui.apply_theme(root)
    failures = ui.watch(root)
    state = {"path": None, "model": None}
    search = tk.StringVar()
    status = tk.StringVar(value="")
    count = tk.StringVar(value="")

    def refresh_title():
        m, p = state["model"], state["path"]
        name = os.path.basename(p) if p else ""
        root.title(f"{'* ' if m and m.dirty else ''}{name + ' - ' if name else ''}{TITLE}")

    def refresh(*_):
        tree.delete(*tree.get_children())
        m = state["model"]
        if not m:
            hint.place(relx=0.5, rely=0.38, anchor="center")
            return
        hint.place_forget()
        shown = m.rows(search.get())
        for i, e in enumerate(shown):
            tag = "edited" if e.key in m.edits else ("odd" if i % 2 else "even")
            tree.insert("", "end", iid=str(e.key), values=(e.key, e.name, one_line(m.text(e))), tags=(tag,))
        count.set(f"{len(shown)} of {len(m.entries)} lines" + (f"  ·  {len(m.edits)} changed" if m.edits else ""))
        if not status.get().startswith(("Saved", "Exported")):
            status.set(os.path.basename(state["path"]) if state["path"] else "")
        refresh_title()

    def load(p):
        try:
            with open(p, "rb") as f:
                entries = fs.parse(f.read())
        except (fs.StrError, OSError) as exc:
            messagebox.showerror(TITLE, f"Could not open the file:\n{exc}")
            return
        state["path"], state["model"] = p, TableModel(entries)
        status.set(os.path.basename(p))
        search.set("")
        refresh()

    def confirm_discard():
        m = state["model"]
        return not (m and m.dirty) or messagebox.askyesno(TITLE, "You have unsaved changes. Discard them?")

    def open_file():
        if not confirm_discard():
            return
        p = filedialog.askopenfilename(title="Open a string table", filetypes=[("Forza string tables", "*.str"), ("All files", "*.*")])
        if p:
            load(p)

    def write(p):
        m = state["model"]
        try:
            data = m.to_bytes()
            if os.path.exists(p) and not os.path.exists(p + ".bak"):
                shutil.copyfile(p, p + ".bak")          # keep the original once
            with open(p, "wb") as f:
                f.write(data)
        except (fs.StrError, OSError) as exc:
            messagebox.showerror(TITLE, f"Could not save:\n{exc}")
            return False
        m.commit()
        state["path"] = p
        refresh()
        status.set(f"Saved {p}")
        return True

    def save_as():
        if not state["model"]:
            return
        p = filedialog.asksaveasfilename(title="Save as", defaultextension=".str", filetypes=[("Forza string tables", "*.str")],
                                         initialfile=os.path.basename(state["path"] or "strings.str"))
        if p:
            write(p)

    def save():
        if not state["model"]:
            return
        if not state["path"] or not messagebox.askokcancel(
                TITLE, f"Save over {os.path.basename(state['path'])}?\nThe first time, the original is kept as {os.path.basename(state['path'])}.bak."):
            if state["path"]:
                return
            return save_as()
        write(state["path"])

    def export_csv():
        m = state["model"]
        if not m:
            return
        p = filedialog.asksaveasfilename(title="Export as CSV", defaultextension=".csv", filetypes=[("CSV (spreadsheet)", "*.csv")])
        if p:
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(fs.to_csv(m.current_entries()))
            status.set(f"Exported {p}")

    def edit(_event=None):
        m = state["model"]
        sel = tree.selection()
        if not m or not sel:
            return
        key = int(sel[0])
        entry = next(e for e in m.entries if e.key == key)
        win = tk.Toplevel(root)
        win.title(f"Edit {entry.name}")
        win.transient(root)
        win.configure(bg=ui.pal()["bg"])
        win.geometry("600x340")
        ui.dark_titlebar(win)
        head = ttk.Frame(win, padding=(16, 14, 16, 8))
        head.pack(fill="x")
        ttk.Label(head, text=entry.name, style="Title.TLabel").pack(anchor="w")
        ttk.Label(head, text=f"Key {entry.key}", style="Muted.TLabel").pack(anchor="w")
        box = tk.Text(win, wrap="word", height=8, undo=True)
        ui.style_text(box)
        box.insert("1.0", m.text(entry))
        box.pack(fill="both", expand=True, padx=16)
        box.focus_set()

        def ok():
            m.set_text(key, box.get("1.0", "end-1c"))
            win.destroy()
            refresh()
            if tree.exists(str(key)):
                tree.selection_set(str(key))

        row = ttk.Frame(win, padding=(16, 12, 16, 16))
        row.pack(fill="x")
        ttk.Button(row, text="Save change", style="Accent.TButton", command=ok).pack(side="right")
        ttk.Button(row, text="Cancel", command=win.destroy).pack(side="right", padx=(0, 8))
        win.bind("<Escape>", lambda _e: win.destroy())
        win.bind("<Control-Return>", lambda _e: ok())

    def revert():
        m = state["model"]
        sel = tree.selection()
        if m and sel:
            m.edits.pop(int(sel[0]), None)
            refresh()

    bar = ttk.Frame(root, padding=(16, 12, 16, 12))
    bar.pack(fill="x")
    ui.brand(bar, "Forza String Editor").pack(side="left")
    for label, cmd in (("Open…", open_file), ("Save", save), ("Save as…", save_as), ("Export CSV…", export_csv), ("Undo change", revert)):
        ttk.Button(bar, text=label, command=cmd, style="Accent.TButton" if label == "Open…" else "TButton").pack(side="left", padx=(0, 8))
    mode_button = ttk.Button(bar, text="Light" if ui.pal()["bg"] < "#808080" else "Dark", command=lambda: ui.toggle(root))
    mode_button.pack(side="right")
    box_ = ttk.Frame(bar)
    box_.pack(side="left", fill="x", expand=True, padx=(8, 10))
    ttk.Label(box_, text="Search", style="Muted.TLabel").pack(side="left", padx=(0, 8))
    field = ttk.Entry(box_, textvariable=search)
    field.pack(side="left", fill="x", expand=True)
    search.trace_add("write", refresh)
    ttk.Separator(root, orient="horizontal").pack(fill="x")

    frame = ttk.Frame(root)
    frame.pack(fill="both", expand=True)
    tree = ttk.Treeview(frame, columns=("key", "name", "text"), show="headings", selectmode="browse")
    for col, title, width in (("key", "KEY", 80), ("name", "IDENTIFIER", 270), ("text", "TEXT  ·  double-click a line to edit", 620)):
        tree.heading(col, text=title, anchor="w")
        tree.column(col, width=width, anchor="w", stretch=(col == "text"))
    ui.style_tree(tree)
    scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    hint = ttk.Frame(frame, style="Surface.TFrame")
    ttk.Label(hint, text="No file open", style="SurfaceHero.TLabel").pack()
    ttk.Label(hint, text="Open a .str string table from your Forza Horizon 1 game.\nSearch it, double-click a line to change its text, then save.",
              style="SurfaceMuted.TLabel", justify="center").pack(pady=(8, 18))
    ttk.Button(hint, text="Open…", style="Accent.TButton", command=open_file).pack()
    tree.bind("<Double-1>", edit)
    tree.bind("<Return>", edit)
    ttk.Separator(root, orient="horizontal").pack(fill="x")
    foot = ttk.Frame(root, padding=(16, 8))
    foot.pack(fill="x")
    ttk.Label(foot, textvariable=status, style="Muted.TLabel").pack(side="left")
    ttk.Label(foot, textvariable=count, style="Muted.TLabel").pack(side="right")

    def recolor():
        ui.style_tree(tree)
        mode_button.configure(text="Light" if ui.pal()["bg"] < "#808080" else "Dark")
        refresh()

    ui.on_change(recolor)
    root.bind("<Control-o>", lambda _e: open_file())
    root.bind("<Control-s>", lambda _e: save())
    refresh()

    def on_close():
        if confirm_discard():
            root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    if path:
        load(path)
    root.mainloop()
    ui.finish(failures)


def main() -> None:
    run(sys.argv[1] if len(sys.argv) > 1 else None)


if __name__ == "__main__":
    main()
