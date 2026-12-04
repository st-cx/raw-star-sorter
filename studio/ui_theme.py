"""Visual tokens and Windows system icons for the local review workspace."""

import math
import os
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageDraw, ImageFont, ImageTk

BG, SIDE, SURFACE, HOVER = "#17191c", "#1d2023", "#262a2e", "#32373b"
LINE, CANVAS = "#383c41", "#101113"
TEXT, MUTED, DIM = "#eff0ee", "#b9bec1", "#9aa2a8"
GOLD, SELECT, GREEN, RED = "#f1c382", "#403629", "#aadaaF", "#edaca7"
FAMILY = "Microsoft YaHei UI"
BODY, SMALL, TITLE = (FAMILY, -14), (FAMILY, -12), (FAMILY, -20, "bold")
GLYPHS = {
    "folder": 0xED25,
    "grid": 0xE80A,
    "photo": 0xEB9F,
    "filter": 0xE71C,
    "search": 0xE721,
    "check": 0xE73E,
    "cross": 0xE711,
    "next": 0xE76C,
    "back": 0xE76B,
    "star": 0xE734,
    "starfilled": 0xE735,
    "clock": 0xE823,
    "info": 0xE946,
    "options": 0xE712,
    "settings": 0xE713,
    "export": 0xE72D,
    "scan": 0xE9D9,
    "undo": 0xE7A7,
    "list": 0xEA37,
    "tag": 0xE8EC,
}


def label(parent, text="", *, size=14, color=TEXT, bg=BG, bold=False, mono=False, **kw):
    return tk.Label(
        parent,
        text=text,
        bg=bg,
        fg=color,
        font=("Consolas" if mono else FAMILY, -size, "bold" if bold else "normal"),
        bd=0,
        padx=0,
        pady=0,
        anchor="w",
        **kw,
    )


def line(parent, vertical=False):
    return tk.Frame(parent, bg=LINE, bd=0, **({"width": 1} if vertical else {"height": 1}))


def brand_image(n):
    im = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, n - 1, n - 1), radius=n * 0.22, fill=GOLD)
    for k in range(6):

        def pt(angle, r):
            a = math.radians(angle + 60 * k)
            return (n * (0.5 + r * math.cos(a)), n * (0.5 + r * math.sin(a)))

        d.polygon([pt(-90, 0.35), pt(-36, 0.35), pt(5, 0.164), pt(-48, 0.164)], fill="#242019")
    return im


class Icons:
    def __init__(self, root):
        self.root = root
        self.cache = {}
        self.system = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/segmdl2.ttf"

    def get(self, name, color=TEXT, size=17):
        key = (name, color, size)
        if key in self.cache:
            return self.cache[key]
        n = size * 3
        im = Image.new("RGBA", (n, n))
        d = ImageDraw.Draw(im)
        if name == "brand":
            im = brand_image(n)
        elif self.system.is_file():
            font = ImageFont.truetype(str(self.system), int(n * 0.9))
            ch = chr(GLYPHS[name])
            box = d.textbbox((0, 0), ch, font=font)
            d.text(((n - box[2] - box[0]) / 2, (n - box[3] - box[1]) / 2), ch, font=font, fill=color)
        img = ImageTk.PhotoImage(im.resize((size, size), Image.Resampling.LANCZOS), master=self.root)
        self.cache[key] = img
        return img


def install(app):
    style = ttk.Style(app)
    style.theme_use("clam")
    app.configure(bg=BG)
    style.configure(
        ".",
        background=BG,
        foreground=TEXT,
        font=BODY,
        fieldbackground=SURFACE,
        troughcolor=CANVAS,
        bordercolor=LINE,
        lightcolor=LINE,
        darkcolor=LINE,
        focuscolor=GOLD,
        selectbackground=SELECT,
        selectforeground=TEXT,
    )
    style.configure("TLabel", font=BODY)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Head.TLabel", font=TITLE)

    def button(name, bg, fg, hover, pad):
        style.configure(
            name,
            background=bg,
            foreground=fg,
            padding=pad,
            anchor="center",
            width=0,
            relief="flat",
            borderwidth=0,
            focuscolor=GOLD,
            focusthickness=1,
            font=BODY,
        )
        style.map(
            name,
            background=[("disabled", bg), ("pressed", hover), ("active", hover)],
            foreground=[("disabled", DIM), ("active", fg)],
            relief=[("pressed", "flat")],
        )

    button("TButton", SURFACE, TEXT, HOVER, (10, 6))
    button("Accent.TButton", GOLD, "#241d13", "#f8cf99", (15, 7))
    button("Ghost.TButton", BG, MUTED, HOVER, (8, 5))
    button("Tab.TButton", SURFACE, MUTED, HOVER, (10, 4))
    button("Selected.TButton", SELECT, GOLD, "#4a3e2e", (10, 4))
    button("Keep.TButton", "#25372c", GREEN, "#344a3c", (12, 6))
    button("Reject.TButton", "#382b2c", RED, "#453234", (12, 6))
    button("Star.TButton", BG, DIM, HOVER, (1, 2))
    button("GoldStar.TButton", BG, GOLD, SELECT, (1, 2))
    for name in ("Star.TButton", "GoldStar.TButton"):
        style.configure(name, font=("Segoe UI Symbol", -21), width=2)
    for name in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(
            name,
            padding=(6, 5),
            fieldbackground=SURFACE,
            insertcolor=TEXT,
            arrowcolor=MUTED,
            foreground=TEXT,
            bordercolor=LINE,
            lightcolor=LINE,
            darkcolor=LINE,
        )
        style.map(
            name,
            fieldbackground=[("disabled", SIDE), ("readonly", SURFACE)],
            foreground=[("disabled", DIM), ("readonly", TEXT)],
            bordercolor=[("focus", GOLD)],
        )
    style.configure("TCheckbutton", background=BG, foreground=MUTED, indicatorbackground=SURFACE)
    style.map("TCheckbutton", background=[("active", BG)], foreground=[("active", TEXT)])
    style.configure("TNotebook", tabmargins=0, borderwidth=0)
    style.configure("TNotebook.Tab", background=SURFACE, foreground=MUTED, padding=(15, 8), font=BODY)
    style.map("TNotebook.Tab", background=[("selected", SELECT)], foreground=[("selected", GOLD)])
    style.configure(
        "TScrollbar",
        background=HOVER,
        troughcolor=BG,
        arrowcolor=DIM,
        borderwidth=0,
        arrowsize=10,
        gripcount=0,
    )
    style.configure(
        "Horizontal.TProgressbar",
        background=GOLD,
        troughcolor=HOVER,
        lightcolor=GOLD,
        darkcolor=GOLD,
        borderwidth=0,
        thickness=3,
    )
    style.configure(
        "Treeview", fieldbackground=SIDE, background=SIDE, foreground=TEXT, rowheight=28, borderwidth=0
    )
    style.configure("Treeview.Heading", font=SMALL, background=SURFACE, foreground=MUTED, relief="flat")
    style.map("Treeview", background=[("selected", SELECT)])
    for key, val in {
        "*TCombobox*Listbox.background": SURFACE,
        "*TCombobox*Listbox.foreground": TEXT,
        "*TCombobox*Listbox.selectBackground": SELECT,
        "*Menu.font": BODY,
        "*Menu.background": SURFACE,
        "*Menu.foreground": TEXT,
        "*Menu.activeBackground": SELECT,
        "*Menu.activeForeground": GOLD,
    }.items():
        app.option_add(key, val)
