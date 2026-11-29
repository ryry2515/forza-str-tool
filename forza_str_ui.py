"""Look of the window: a pink header with the logo, a window icon, and table styling. Also the self-check used by the
build (set FORZA_GUI_SELFTEST=1: the window opens, draws, closes itself and exits 0, or 1 if anything raised)."""
import os
import sys
import traceback

PINK, PURPLE = "#ee4d70", "#b84fc2"
LOGO_B64 = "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"
HEADER_H = 78


def _blend(t):
    a = tuple(int(PINK[i:i + 2], 16) for i in (1, 3, 5))
    b = tuple(int(PURPLE[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(int(a[k] + (b[k] - a[k]) * t) for k in range(3))


def logo():
    """The logo as a Tk image (None if this Tk cannot read PNG)."""
    import tkinter as tk
    try:
        return tk.PhotoImage(data=LOGO_B64)
    except tk.TclError:
        return None


def apply_theme(root):
    from tkinter import ttk
    style = ttk.Style(root)
    if sys.platform != "darwin":
        try:
            style.theme_use("clam")
        except Exception:
            pass
    style.configure("Treeview", rowheight=28, borderwidth=0)
    style.configure("Treeview.Heading", font=("TkDefaultFont", 10, "bold"), padding=(6, 6))
    style.map("Treeview", background=[("selected", PINK)], foreground=[("selected", "#ffffff")])
    style.configure("Accent.TButton", font=("TkDefaultFont", 10, "bold"))
    if sys.platform != "darwin":
        style.configure("Accent.TButton", background=PINK, foreground="#ffffff", padding=(12, 5))
        style.map("Accent.TButton", background=[("active", PURPLE)])
    img = logo()
    if img is not None:
        try:
            root.iconphoto(True, img)           # title bar and task bar icon
        except Exception:
            pass
    root._logo_image = img                       # keep a reference, or Tk drops the picture
    return img


def add_header(root, title, subtitle):
    """A pink gradient band with the logo, the program name and a one-line description."""
    import tkinter as tk
    canvas = tk.Canvas(root, height=HEADER_H, highlightthickness=0, bd=0)
    canvas.pack(fill="x", side="top")
    small = None
    if getattr(root, "_logo_image", None) is not None:
        factor = max(1, root._logo_image.height() // 60)
        small = root._logo_image.subsample(factor, factor)
        root._logo_small = small
    left = 16 + (small.width() + 14 if small else 0)

    def draw(_event=None):
        canvas.delete("all")
        w = max(canvas.winfo_width(), 400)
        step = 4
        for x in range(0, w, step):
            canvas.create_rectangle(x, 0, x + step, HEADER_H, outline="", fill=_blend(x / w))
        if small:
            canvas.create_image(16, HEADER_H // 2, image=small, anchor="w")
        canvas.create_text(left, 30, text=title, fill="#ffffff", anchor="w", font=("TkDefaultFont", 18, "bold"))
        canvas.create_text(left + 1, 55, text=subtitle, fill="#ffe8f0", anchor="w", font=("TkDefaultFont", 11))

    canvas.bind("<Configure>", draw)
    draw()
    return canvas


def selftest() -> bool:
    return bool(os.environ.get("FORZA_GUI_SELFTEST"))


def watch(root):
    """Record errors raised inside the window. In self-check mode close the window by itself after a moment."""
    failures = []

    def report(exc, val, tb):
        failures.append(val)
        traceback.print_exception(exc, val, tb)

    root.report_callback_exception = report
    if selftest():
        root.after(2500, root.destroy)
    return failures


def finish(failures):
    if selftest():
        sys.exit(1 if failures else 0)
