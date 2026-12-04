"""One bounded thumbnail viewport for the contact sheet and the review filmstrip."""

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import math
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageOps, ImageTk

from imaging import load_photo
import ui_theme as ui


class Thumbnails(tk.Frame):
    def __init__(self, parent, choose, open_single, emit):
        super().__init__(parent, bg=ui.BG)
        self.choose, self.open_single, self.emit = choose, open_single, emit
        self.canvas = tk.Canvas(
            self,
            background=ui.BG,
            bd=0,
            highlightthickness=1,
            highlightbackground=ui.BG,
            highlightcolor=ui.GOLD,
            takefocus=True,
            height=87,
        )
        self.scroll = ttk.Scrollbar(self, command=self.scroll_by)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.schedule())
        self.canvas.bind("<MouseWheel>", self.wheel)
        self.canvas.bind("<Button-1>", self.click)
        self.canvas.bind("<Double-Button-1>", self.double_click)
        self.canvas.bind("<Prior>", lambda _: self.page(-1))
        self.canvas.bind("<Next>", lambda _: self.page(1))
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="contact-sheet")
        self.busy = set()
        self.cache = OrderedDict()
        self.displayed = {}
        self.hit = {}
        self.queue = []
        self.photos = []
        self.positions = {}
        self.current = None
        self.mode = "review"
        self.offset = 0
        self.columns = self.rows = 1
        self.reveal = True
        self.scheduled = None
        self.closed = False

    def close(self):
        self.closed = True
        if self.scheduled:
            self.after_cancel(self.scheduled)
        self.pool.shutdown(wait=False, cancel_futures=True)

    def set_mode(self, mode):
        if self.mode == mode:
            return
        self.mode = mode
        if mode == "grid":
            self.scroll.pack(side="right", fill="y")
        else:
            self.scroll.pack_forget()
        self.offset = 0
        self.reveal = True
        self.schedule()

    def set_photos(self, photos, current, reveal=False):
        ids = {p.key: i for i, p in enumerate(photos)}
        if ids != self.positions:
            self.reveal = True
            self.offset = 0
        self.photos, self.positions, self.current = photos, ids, current
        self.reveal |= reveal
        self.schedule()

    def select(self, key):
        self.current = key
        self.reveal = True
        self.schedule()

    def schedule(self):
        if not self.closed and self.scheduled is None:
            self.scheduled = self.after_idle(self.draw)

    def bounds(self):
        grid = self.mode == "grid"
        total = math.ceil(len(self.photos) / self.columns) if grid else len(self.photos)
        visible = self.rows if grid else self.columns
        return total, visible, max(0, total - visible)

    def page(self, direction):
        _, count, _ = self.bounds()
        self.set_offset(self.offset + direction * count)
        return "break"

    def scroll_by(self, cmd, value, units=None):
        total, count, _ = self.bounds()
        self.set_offset(
            round(float(value) * total)
            if cmd == "moveto"
            else self.offset + int(value) * (count if units == "pages" else 1)
        )

    def set_offset(self, value):
        self.offset = max(0, min(self.bounds()[2], value))
        self.reveal = False
        self.schedule()

    def wheel(self, event):
        self.set_offset(self.offset + (-1 if event.delta > 0 else 1) * max(1, abs(event.delta) // 120))
        return "break"

    def key_at(self, e):
        for bounds, key in self.hit.items():
            x, y, r, b = bounds
            if x <= e.x < r and y <= e.y < b:
                return key
        return None

    def click(self, e):
        self.canvas.focus_set()
        key = self.key_at(e)
        if key:
            self.choose(key)

    def double_click(self, e):
        key = self.key_at(e)
        if key:
            self.choose(key)
            self.open_single()
        return "break"

    def draw(self):
        self.scheduled = None
        if self.closed or not self.canvas.winfo_ismapped():
            return
        c = self.canvas
        w = max(1, c.winfo_width() - 2)
        h = max(1, c.winfo_height() - 2)
        grid = self.mode == "grid"
        old_columns = self.columns
        self.columns = max(1, w // (181 if grid else 118))
        if self.columns != old_columns:
            self.reveal = True
        cellw = w // self.columns
        cellh = max(115, min(176, int(cellw * 0.69) + 28)) if grid else max(50, h)
        self.rows = max(1, h // cellh) if grid else 1
        total, visible, limit = self.bounds()
        if self.reveal and self.current in self.positions:
            index = self.positions[self.current] // self.columns if grid else self.positions[self.current]
            self.offset = max(index - visible + 1, min(self.offset, index))
        self.offset = max(0, min(limit, self.offset))
        self.reveal = False
        self.scroll.set(self.offset / max(total, 1), min(1, (self.offset + visible) / max(total, 1)))
        first = self.offset * self.columns if grid else self.offset
        last = first + self.columns * (math.ceil(h / cellh) if grid else 1)
        c.delete("all")
        self.hit.clear()
        visible_images = {}
        self.queue = []
        for j, p in enumerate(self.photos[first:last]):
            x, y = (j % self.columns) * cellw, (j // self.columns) * cellh
            x1, y1, x2, y2 = x + 3, y + 3, x + cellw - 3, y + cellh - 3
            active = p.key == self.current
            c.create_rectangle(
                x1,
                y1,
                x2,
                y2,
                fill=ui.SELECT if active else ui.SIDE,
                outline=ui.GOLD if active else ui.LINE,
                width=2 if active else 1,
            )
            iw, ih = max(1, x2 - x1 - 6), max(1, y2 - y1 - 24)
            k = (p.key, p.signature)
            if k in self.cache:
                im = self.cache[k]
                self.cache.move_to_end(k)
                if im is not None:
                    render = (k, iw, ih)
                    tile = self.displayed.get(render)
                    if tile is None:
                        tile = ImageTk.PhotoImage(ImageOps.contain(im, (iw, ih)), master=self)
                    visible_images[render] = tile
                    c.create_image((x1 + x2) // 2, y1 + 3 + ih // 2, image=tile)
                else:
                    c.create_text((x1 + x2) // 2, y1 + ih // 2, text="无预览", fill=ui.DIM, font=ui.SMALL)
            else:
                self.queue.append((k, p))
            name = p.primary.stem
            cap = max(7, (x2 - x1 - 25) // 8)
            text = name if len(name) <= cap else name[: cap - 1] + "…"
            c.create_text(
                x1 + 6,
                y2 - 10,
                anchor="w",
                text=text,
                font=("Consolas", -12),
                fill=ui.GOLD if active else ui.MUTED,
            )
            if p.pick:
                c.create_text(
                    x2 - 7,
                    y2 - 10,
                    anchor="e",
                    text="✓" if p.pick == "保留" else "×",
                    font=ui.BODY,
                    fill=ui.GREEN if p.pick == "保留" else ui.RED,
                )
            if p.rating is not None and p.rating > 0:
                c.create_rectangle(x1 + 4, y1 + 4, x1 + 31, y1 + 20, fill=ui.CANVAS, outline="")
                c.create_text(
                    x1 + 18, y1 + 12, text=f"★{p.rating}", font=("Segoe UI Symbol", -11), fill=ui.GOLD
                )
            self.hit[(x1, y1, x2, y2)] = p.key
        self.displayed = visible_images
        self.dispatch()

    def dispatch(self):
        for key, p in self.queue:
            if len(self.busy) >= 2:
                return
            if key in self.busy or key in self.cache:
                continue
            self.busy.add(key)
            self.pool.submit(self.decode, key, p)

    def decode(self, key, p):
        try:
            image, _ = load_photo(p, max_edge=320)
            image.thumbnail((320, 320), Image.Resampling.LANCZOS)
        except Exception:
            image = None
        self.emit("thumb", (key, image))

    def accept(self, key, image):
        self.busy.discard(key)
        if self.closed:
            return
        self.cache[key] = image
        while len(self.cache) > 128:
            self.cache.popitem(last=False)
        self.dispatch()
        self.schedule()
