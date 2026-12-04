import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
import ui_theme as ui


class Viewer(ttk.Frame):
    def __init__(self, parent, on_full, compare):
        super().__init__(parent)
        self.on_full = on_full
        self.image_data = self.tk_image = None
        self.photo = None
        self.source = ""
        self.native = False
        self.center = (0.5, 0.5)
        self.drag = None
        self.draw_job = None
        self.canvas = tk.Canvas(self, bg=ui.CANVAS, highlightthickness=0, width=1, height=1)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self.schedule)
        self.canvas.bind("<Double-Button-1>", self.toggle)
        self.canvas.bind("<ButtonPress-1>", lambda e: setattr(self, "drag", (e.x, e.y)))
        self.canvas.bind("<B1-Motion>", self.pan)
        self.canvas.bind("<MouseWheel>", self.wheel)
        controls = tk.Frame(self, bg=ui.BG, padx=4, pady=3)
        controls.pack(side="bottom", fill="x", before=self.canvas)
        self.zoom_btn = ttk.Button(controls, text="原大  1:1", style="Ghost.TButton", command=self.toggle)
        self.zoom_btn.pack(side="left")
        self.overlay = tk.BooleanVar(value=True)
        ttk.Checkbutton(controls, text="对焦与主体框", variable=self.overlay, command=self.schedule).pack(
            side="left", padx=8
        )
        ttk.Button(controls, text="对比邻片", style="Ghost.TButton", command=compare).pack(side="left")
        self.caption = ui.label(controls, color=ui.DIM, size=12)
        self.caption.pack(side="right", padx=5)

    def destroy(self):
        if self.draw_job is not None:
            self.after_cancel(self.draw_job)
            self.draw_job = None
        super().destroy()

    def waiting(self, photo=None):
        self.photo, self.image_data, self.tk_image = photo, None, None
        self.native = False
        self.center = (0.5, 0.5)
        self.source = ""
        self.zoom_btn.configure(text="原大  1:1")
        self.canvas.delete("all")
        self.caption.configure(text="")
        self.notice("正在载入预览…" if photo else "打开一批照片开始选片")

    def notice(self, text):
        self.canvas.delete("all")
        self.canvas.create_text(
            max(50, self.canvas.winfo_width() / 2),
            max(35, self.canvas.winfo_height() / 2),
            text=text,
            fill="#c2cbca",
            font=ui.BODY,
            width=max(200, self.canvas.winfo_width() - 50),
        )

    def show(self, photo, image, source):
        self.photo, self.image_data, self.source = photo, image, source
        self.schedule()

    def toggle(self, event=None):
        if self.image_data is None:
            return
        if not self.native:
            if event and hasattr(self, "bounds"):
                x, y, w, h = self.bounds
                self.center = (min(1, max(0, (event.x - x) / w)), min(1, max(0, (event.y - y) / h)))
            elif self.photo:
                box = self.photo.result.get("box") or (self.photo.meta or {}).get("af")
                if box:
                    self.center = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
            self.native = True
            self.on_full()
        else:
            self.native = False
        self.zoom_btn.configure(text="适合窗口" if self.native else "原大  1:1")
        self.schedule()

    def wheel(self, event):
        if (event.delta > 0) != self.native:
            self.toggle(event)
        return "break"

    def pan(self, e):
        if self.native and self.drag and self.image_data:
            w, h = self.image_data.size
            self.center = (
                min(1, max(0, self.center[0] + (self.drag[0] - e.x) / w)),
                min(1, max(0, self.center[1] + (self.drag[1] - e.y) / h)),
            )
            self.schedule()
        self.drag = (e.x, e.y)

    def schedule(self, event=None):
        if self.draw_job is None:
            self.draw_job = self.after_idle(self.draw)

    def draw(self):
        self.draw_job = None
        image = self.image_data
        if image is None:
            if not self.photo:
                self.notice("打开一批照片开始选片")
            return
        cw, ch = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        w, h = image.size
        if self.native:
            a = max(0, min(w - cw, round(w * self.center[0] - cw / 2)))
            b = max(0, min(h - ch, round(h * self.center[1] - ch / 2)))
            shown = image.crop((a, b, min(w, a + cw), min(h, b + ch)))
            scale = 1
        else:
            scale = min(cw / w, ch / h, 1.0)
            shown = image.resize(
                (max(1, round(w * scale)), max(1, round(h * scale))), Image.Resampling.BILINEAR
            )
            a = b = 0
        x, y = (cw - shown.width) / 2, (ch - shown.height) / 2
        self.bounds = (x - a * scale, y - b * scale, w * scale, h * scale)
        self.tk_image = ImageTk.PhotoImage(shown)
        self.canvas.delete("all")
        self.canvas.create_image(x, y, image=self.tk_image, anchor="nw")
        if self.overlay.get() and self.photo:
            for box, color, label in [
                (self.photo.result.get("box"), "#74ddbb", "主体"),
                ((self.photo.meta or {}).get("af"), "#ffbc65", "相机 AF"),
            ]:
                if not box:
                    continue
                bx, by, bw, bh = self.bounds
                x1, y1, x2, y2 = bx + box[0] * bw, by + box[1] * bh, bx + box[2] * bw, by + box[3] * bh
                self.canvas.create_rectangle(x1, y1, x2, y2, outline=color, width=2)
                self.canvas.create_text(x1 + 2, y1 - 2, text=label, anchor="sw", fill=color)
        self.caption.configure(text=f"{self.source}   {w} × {h}   {scale:.0%}")
