"""Photo-first layout. The Studio controller owns album, selection and job state."""

from pathlib import Path
import tkinter as tk
from tkinter import ttk
from PIL import ImageOps, ImageTk
from culling_workflow import FILTERS, matches
from thumbnail_view import Thumbnails
from viewer import Viewer
import ui_theme as u

QUALITY = ("废片候选", "疑似未合焦", "疑似糊片", "主体居中")
NAV = (
    (
        "照片库",
        (
            ("全部照片", "grid"),
            ("未复核", "clock"),
            ("已保留", "check"),
            ("已淘汰", "cross"),
            ("有星级", "star"),
        ),
    ),
    ("初筛结果", tuple(zip(QUALITY, ("filter", "scan", "photo", "grid")))),
)


class Workspace:
    def __init__(self, app):
        self.app = app
        self.icons = u.Icons(app)
        app.iconphoto(True, self.icons.get("brand", size=48))
        self.mode = "review"
        self.inspect = False
        self.compact = False
        self.counts = {}
        self.nav = {}
        self.filters_popup = tk.Menu(app, tearoff=False)
        self.rating_popup = tk.Menu(app, tearoff=False)
        self.detail_stamp = None
        self.home_cover = None
        self.home_image = None
        self.make_header()
        u.line(app).pack(fill="x")
        self.make_footer()
        self.body = tk.Frame(app, bg=u.BG)
        self.body.pack(fill="both", expand=True)
        self.make_home()
        self.make_sidebar()
        self.stage = tk.Frame(self.body, bg=u.BG)
        self.stage.columnconfigure(0, weight=1)
        self.stage.rowconfigure(1, weight=1)
        self.make_workspace()
        self.make_inspector()
        self.show_home()
        app.bind("<Configure>", self.resize, add=True)

    def button(self, parent, text, cmd, icon=None, style="TButton", color=u.TEXT):
        kw = {"text": text, "command": cmd, "style": style, "cursor": "hand2", "takefocus": True}
        if icon:
            kw.update(image=self.icons.get(icon, color), compound="left")
        return ttk.Button(parent, **kw)

    def make_header(self):
        a = self.app
        self.header = h = tk.Frame(a, bg=u.BG, height=61)
        h.pack(fill="x")
        h.pack_propagate(False)
        logo = u.label(h, bg=u.BG)
        logo.configure(image=self.icons.get("brand", size=32))
        logo.pack(side="left", padx=(20, 10))
        u.label(h, "选片工作台", size=19, bold=True).pack(side="left")
        self.div = u.line(h, True)
        self.location = u.label(h, color=u.MUTED, size=14)
        self.menu = tk.Menu(a, tearoff=False, postcommand=self.sync_menu)

        def group(items):
            if self.menu.index("end") is not None:
                self.menu.add_separator()
            for name, action in items:
                self.menu.add_command(label=name, command=action)

        group(
            [
                ("打开照片目录    Ctrl+O", a.choose),
                ("按样片文件夹选片…", lambda: a.import_picks(True)),
                ("按 TXT / CSV 清单选片…", lambda: a.import_picks(False)),
                ("导出当前清单 CSV…", a.report),
            ]
        )
        group(
            [
                ("初筛流程设置…", a.configure_flow),
                ("用外部编辑器打开原片", a.edit),
                ("清除当前人工星级与标记    U", a.clear_mark),
            ]
        )
        group(
            [
                ("撤销上次星级文件移动…", lambda: a.recover("Undo")),
                ("继续中断的交付移动…", lambda: a.recover("Resume")),
                ("撤回未发布的交付移动…", lambda: a.recover("Restore")),
                ("经典配对、同步与备份…", a.classic),
            ]
        )
        group([("使用说明", a.help)])
        self.tools = self.button(
            h, "工具 ▾", lambda: self.popup(self.menu, self.tools), style="Ghost.TButton"
        )
        self.tools.pack(side="right", padx=(4, 15))
        self.export_btn = self.button(h, "导出与归类", a.export, "export", "Accent.TButton", "#292017")
        self.run_btn = self.button(h, "自动初筛", a.analyze, "scan")
        self.open_btn = self.button(h, "打开目录", a.choose, "folder", "Ghost.TButton", u.MUTED)

    def sync_menu(self):
        a = self.app
        for i in range(self.menu.index("end") + 1):
            if self.menu.type(i) == "separator":
                continue
            title = self.menu.entrycget(i, "label")
            if title == "使用说明":
                allowed = True
            elif title.startswith("打开照片目录"):
                allowed = not a.busy or a.job_type in ("scan", "analysis")
            elif title.startswith("初筛流程"):
                allowed = not a.busy or a.loading
            elif title.startswith(("用外部", "清除当前")):
                allowed = a.current is not None
            elif title.startswith(("撤销", "继续中断", "撤回")):
                allowed = a.album is not None and not a.busy
            elif title.startswith("经典"):
                allowed = a.album is not None and (not a.busy or a.loading)
            elif title.startswith("导出"):
                allowed = bool(a.visible)
            else:
                allowed = bool(a.photos) and not a.busy
            self.menu.entryconfigure(i, state="normal" if allowed else "disabled")

    def popup(self, menu, anchor):
        try:
            menu.tk_popup(anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height())
        finally:
            menu.grab_release()

    def make_footer(self):
        f = tk.Frame(self.app, bg=u.SIDE, height=34)
        f.pack(side="bottom", fill="x")
        f.pack_propagate(False)
        self.status = u.label(f, "就绪", bg=u.SIDE, color=u.MUTED, size=12)
        self.status.pack(side="left", fill="x", expand=True, padx=(18, 8))
        self.progress = ttk.Progressbar(f, length=92, maximum=100)
        self.pause = self.button(f, "暂停", self.app.pause, style="Ghost.TButton")
        self.job_view(False, False)

    def job_view(self, busy, cancellable):
        if busy:
            self.progress.pack(side="left", padx=8)
            if cancellable:
                self.pause.pack(side="left", padx=(0, 10))
            else:
                self.pause.pack_forget()
        else:
            self.progress.pack_forget()
            self.pause.pack_forget()

    def make_home(self):
        a = self.app
        self.home = tk.Frame(self.body, bg=u.BG)
        self.home.columnconfigure(0, weight=1)
        self.home.rowconfigure(0, weight=1)
        frame = tk.Frame(self.home, bg=u.SIDE, highlightthickness=1, highlightbackground=u.LINE)
        frame.grid(row=0, column=0, padx=28, pady=30)
        lead = tk.Frame(frame, bg=u.SIDE, padx=34, pady=32)
        lead.grid(row=0, column=0, sticky="nsew")
        artwork = u.label(lead, bg=u.SIDE)
        artwork.configure(image=self.icons.get("brand", size=48))
        artwork.pack(anchor="w", pady=(0, 20))
        u.label(lead, "打开照片目录", size=30, bold=True, bg=u.SIDE).pack(anchor="w")
        u.label(lead, "从 RAW、JPG 或混合拍摄批次开始选片。", bg=u.SIDE, color=u.MUTED).pack(
            anchor="w", pady=(8, 22)
        )
        self.home_open = self.button(lead, "选择目录", a.choose, "folder", "Accent.TButton", "#282016")
        self.home_open.pack(anchor="w")
        self.recent = Path(a.settings.last_folder) if a.settings.last_folder else None
        if self.recent:
            u.line(lead).pack(fill="x", pady=(23, 12))
            u.label(lead, "上次打开", bg=u.SIDE, color=u.DIM, size=12).pack(anchor="w")
            self.button(
                lead,
                "继续选片  ·  " + self.shorten(self.recent.name or str(self.recent), 22),
                lambda: a.open(self.recent),
                style="TButton",
            ).pack(anchor="w", pady=(5, 0))
        self.cover = tk.Canvas(frame, width=392, height=285, bg=u.CANVAS, bd=0, highlightthickness=0)
        self.cover.grid(row=0, column=1, sticky="nsew")
        self.cover.bind("<Configure>", self.paint_cover)

    @staticmethod
    def shorten(text, length):
        return text if len(text) <= length else text[: length - 1] + "…"

    def paint_cover(self, event=None):
        c = self.cover
        c.delete("all")
        w = max(c.winfo_width(), 2)
        h = max(c.winfo_height(), 2)
        if self.home_cover:
            self.home_image = ImageTk.PhotoImage(ImageOps.fit(self.home_cover, (w, h)), master=c)
            c.create_image(0, 0, anchor="nw", image=self.home_image)
        else:
            cx, cy = w / 2, h / 2
            for r in (30, 57, 84):
                c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=u.LINE, width=1)
            for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                x, y = cx + dx * 83, cy + dy * 61
                c.create_line(x - dx * 15, y, x, y, x, y - dy * 15, fill=u.GOLD, width=2)
            c.create_line(cx - 7, cy, cx + 7, cy, fill=u.MUTED)
            c.create_line(cx, cy - 7, cx, cy + 7, fill=u.MUTED)

    def make_sidebar(self):
        self.side = s = tk.Frame(self.body, bg=u.SIDE, width=190)
        s.pack_propagate(False)
        self.side_line = u.line(self.body, True)
        footer = tk.Frame(s, bg=u.SIDE, padx=13, pady=10)
        footer.pack(side="bottom", fill="x")
        self.profile = self.button(
            footer, self.app.settings.profile + "  ▾", self.app.configure_flow, "settings"
        )
        self.profile.pack(fill="x")
        self.tally = u.label(footer, "", size=12, bg=u.SIDE, color=u.MUTED)
        self.tally.pack(fill="x", pady=(8, 4))
        track = tk.Frame(footer, bg=u.HOVER, height=3)
        track.pack(fill="x")
        self.review_progress = tk.Frame(track, bg=u.GOLD)
        for title, rows in NAV:
            u.label(s, title, bg=u.SIDE, color=u.DIM, size=12, bold=True).pack(
                anchor="w", padx=19, pady=(15, 4)
            )
            for name, icon in rows:
                b = tk.Button(
                    s,
                    text="  " + name,
                    image=self.icons.get(icon, u.MUTED, 15),
                    compound="left",
                    anchor="w",
                    font=u.BODY,
                    padx=10,
                    pady=4,
                    bd=0,
                    relief="flat",
                    bg=u.SIDE,
                    fg=u.TEXT,
                    activebackground=u.HOVER,
                    activeforeground=u.TEXT,
                    highlightbackground=u.SIDE,
                    highlightcolor=u.GOLD,
                    highlightthickness=1,
                    takefocus=True,
                    cursor="hand2",
                    command=lambda n=name: self.app.quick_filter(n),
                )
                b.pack(fill="x", padx=8, pady=1)
                count = u.label(b, bg=u.SIDE, color=u.DIM, size=12, mono=True)
                count.place(relx=1, rely=0.5, x=-11, anchor="e")
                count.bind("<Button-1>", lambda e, n=name: self.app.quick_filter(n))
                self.nav[name] = (b, count)
        self.more = self.button(
            s, "更多筛选  ▾", lambda: self.filter_menu(self.more), style="Ghost.TButton"
        )
        self.more.pack(anchor="w", padx=12, pady=(6, 0))

    def filter_menu(self, button):
        menu = self.filters_popup
        menu.delete(0, "end")
        for name in FILTERS:
            menu.add_radiobutton(
                label=f"{name}    {self.counts.get(name, 0)}",
                value=name,
                variable=self.app.filter,
                command=lambda n=name: self.app.quick_filter(n),
            )
        self.popup(menu, button)

    def make_workspace(self):
        a = self.app
        head = tk.Frame(self.stage, bg=u.BG)
        head.grid(row=0, column=0, columnspan=2, sticky="ew", padx=15, pady=(13, 9))
        self.active_filter = u.label(head, "全部照片", size=21, bold=True)
        self.active_filter.pack(side="left", padx=(0, 9))
        self.counter = u.label(head, color=u.DIM, mono=True, size=13)
        self.counter.pack(side="left")
        self.smallfilter = self.button(
            head, "筛选 ▾", lambda: self.filter_menu(self.smallfilter), style="Tab.TButton"
        )
        self.view_buttons = {}
        for mode, title, ico in (("review", "单张", "photo"), ("grid", "总览", "grid")):
            b = self.button(head, title, lambda m=mode: a.set_mode(m), ico, "Tab.TButton", u.MUTED)
            b.pack(side="right", padx=(2, 0))
            self.view_buttons[mode] = b
        self.find = tk.Frame(head, bg=u.SURFACE)
        self.find.pack(side="right", padx=(4, 14))
        ic = u.label(self.find, bg=u.SURFACE)
        ic.configure(image=self.icons.get("search", u.DIM, 14))
        ic.pack(side="left", padx=(8, 2))
        self.searchbox = tk.Entry(
            self.find,
            textvariable=a.search,
            width=15,
            bd=0,
            bg=u.SURFACE,
            fg=u.TEXT,
            insertbackground=u.TEXT,
            font=u.BODY,
            highlightthickness=1,
            highlightcolor=u.GOLD,
            highlightbackground=u.SURFACE,
        )
        self.searchbox.pack(side="left", ipady=4)
        self.search_prompt = u.label(self.searchbox, "文件名或种类", color=u.DIM, bg=u.SURFACE, size=12)
        self.search_prompt.place(x=3, rely=0.5, anchor="w")
        self.search_prompt.bind("<Button-1>", lambda _: self.searchbox.focus_set())
        self.searchbox.bind("<FocusIn>", lambda _: self.search_prompt.place_forget())
        self.searchbox.bind("<FocusOut>", lambda _: self.search_hint())
        self.searchbox.bind(
            "<Escape>", lambda e: (a.search.set(""), self.thumb.canvas.focus_set(), "break")[-1]
        )
        self.media = tk.Frame(self.stage, bg=u.BG)
        self.media.grid(row=1, column=0, sticky="nsew", padx=(12, 12))
        self.media.columnconfigure(0, weight=1)
        self.media.rowconfigure(1, weight=1)
        self.filebar = tk.Frame(self.media, bg=u.SURFACE, padx=12, pady=5)
        self.filebar.grid(row=0, column=0, sticky="ew")
        self.filename = u.label(self.filebar, bg=u.SURFACE, bold=True)
        self.filename.pack(side="left")
        self.format = u.label(self.filebar, bg=u.SURFACE, color=u.DIM, size=12)
        self.format.pack(side="left", padx=10)
        self.info = self.button(self.filebar, "详情", self.toggle_info, "info", "Tab.TButton", u.MUTED)
        self.info.pack(side="right", padx=(6, 0))
        self.next = self.button(self.filebar, "›", lambda: a.step(1), style="Tab.TButton")
        self.next.configure(width=2)
        self.next.pack(side="right")
        self.position = u.label(self.filebar, bg=u.SURFACE, color=u.MUTED, size=13, mono=True)
        self.position.pack(side="right", padx=4)
        self.prev = self.button(self.filebar, "‹", lambda: a.step(-1), style="Tab.TButton")
        self.prev.configure(width=2)
        self.prev.pack(side="right")
        self.viewer = Viewer(self.media, lambda: a.preview(True), a.compare)
        self.viewer.grid(row=1, column=0, sticky="nsew")
        self.decisions = d = tk.Frame(self.media, bg=u.BG, pady=5)
        d.grid(row=2, column=0, sticky="ew")
        self.keep = self.button(
            d, "保留  P", lambda: a.mark("pick", "保留", True), "check", "Keep.TButton", u.GREEN
        )
        self.reject = self.button(
            d, "淘汰  X", lambda: a.mark("pick", "淘汰", True), "cross", "Reject.TButton", u.RED
        )
        self.keep.pack(side="left", padx=(1, 5))
        self.reject.pack(side="left", padx=(0, 10))
        self.stars = []
        for n in range(1, 6):
            b = ttk.Button(
                d,
                text=f"{n} 星",
                image=self.icons.get("star", u.DIM, 19),
                compound="image",
                style="Star.TButton",
                takefocus=True,
                cursor="hand2",
                command=lambda value=n: a.mark("stars", value),
            )
            b.pack(side="left")
            self.stars.append(b)
        self.rating = self.button(d, "未评分 ▾", self.rating_menu, style="Ghost.TButton")
        self.rating.pack(side="left", padx=3)
        self.undo = self.button(d, "撤销标记", a.undo_mark, "undo", "Ghost.TButton", u.MUTED)
        self.undo.pack(side="right")
        self.thumb = Thumbnails(self.media, a.select_key, lambda: a.set_mode("review"), a.emit)
        self.thumb.grid(row=3, column=0, sticky="ew", pady=(0, 5))
        self.empty = tk.Frame(self.media, bg=u.CANVAS)
        box = tk.Frame(self.empty, bg=u.CANVAS)
        box.place(relx=0.5, rely=0.5, anchor="center")
        self.empty_title = u.label(box, bg=u.CANVAS, size=21, bold=True)
        self.empty_title.pack()
        self.empty_body = u.label(box, bg=u.CANVAS, color=u.MUTED, wraplength=390, justify="center")
        self.empty_body.pack(pady=(8, 14))
        self.empty_button = self.button(box, "", lambda: a.reset_view(), style="Tab.TButton")

    def rating_menu(self):
        menu = self.rating_popup
        menu.delete(0, "end")
        menu.add_command(label="明确标为 0 星    0", command=lambda: self.app.mark("stars", 0))
        menu.add_command(label="恢复照片原有星级", command=lambda: self.app.mark("stars", None))
        self.popup(menu, self.rating)

    def make_inspector(self):
        self.panel = tk.Frame(self.stage, bg=u.SIDE, width=247)
        self.panel.pack_propagate(False)
        top = tk.Frame(self.panel, bg=u.SIDE, padx=14, pady=9)
        top.pack(fill="x")
        u.label(top, "照片详情", bg=u.SIDE, size=16, bold=True).pack(side="left")
        self.button(top, "关闭", self.toggle_info, style="Ghost.TButton").pack(side="right")
        bottom = tk.Frame(self.panel, bg=u.SIDE, padx=10, pady=9)
        bottom.pack(side="bottom", fill="x")
        self.button(bottom, "指定种类", self.app.set_kind).pack(side="left")
        self.button(bottom, "外部编辑", self.app.edit).pack(side="right")
        self.facts = t = tk.Text(
            self.panel,
            bg=u.SIDE,
            fg=u.TEXT,
            width=1,
            bd=0,
            highlightthickness=0,
            font=u.BODY,
            wrap="word",
            padx=15,
            pady=5,
            state="disabled",
            cursor="arrow",
        )
        t.pack(fill="both", expand=True)
        t.tag_configure("section", foreground=u.DIM, font=u.SMALL, spacing1=10, spacing3=3)
        t.tag_configure("value", foreground=u.TEXT, font=u.BODY, spacing3=4)
        t.tag_configure("accent", foreground=u.GOLD, font=(u.FAMILY, -16, "bold"), spacing3=4)

    def show_home(self):
        self.side.pack_forget()
        self.side_line.pack_forget()
        self.stage.pack_forget()
        self.div.pack_forget()
        self.location.pack_forget()
        for b in (self.open_btn, self.run_btn, self.export_btn):
            b.pack_forget()
        self.home.pack(fill="both", expand=True)
        self.home_open.focus_set()

    def show_album(self, root):
        self.home.pack_forget()
        self.div.pack(side="left", fill="y", pady=18, padx=14)
        self.location.configure(text=self.shorten(root.name or str(root), 21))
        self.location.pack(side="left", fill="x", expand=True)
        self.export_btn.pack(side="right", padx=4)
        self.run_btn.pack(side="right", padx=4)
        self.open_btn.pack(side="right", padx=4)
        self.stage.pack(side="right", fill="both", expand=True)
        self.layout_size()

    def resize(self, e):
        if e.widget is not self.app:
            return
        compact = e.width < 1050 or e.height < 640
        if compact != self.compact:
            self.compact = compact
            if self.app.album:
                self.layout_size()
            if self.compact:
                self.cover.grid_remove()
            else:
                self.cover.grid()

    def layout_size(self):
        if self.compact:
            self.side.pack_forget()
            self.side_line.pack_forget()
            self.smallfilter.pack(side="left", padx=6)
            self.open_btn.configure(text="打开")
        else:
            self.side.pack(side="left", fill="y", before=self.stage)
            self.side_line.pack(side="left", fill="y", before=self.stage)
            self.smallfilter.pack_forget()
            self.open_btn.configure(text="打开目录")
        self.place_info()

    def toggle_info(self):
        self.inspect = not self.inspect
        self.place_info()

    def place_info(self):
        self.panel.grid_forget()
        self.panel.place_forget()
        if self.inspect and self.mode == "review":
            if self.compact:
                self.panel.place(in_=self.media, relx=1, rely=0, relheight=1, width=247, anchor="ne")
                self.panel.lift()
            else:
                self.panel.grid(row=1, column=1, sticky="ns", pady=(0, 5))
        self.info.configure(style="Selected.TButton" if self.inspect else "Tab.TButton")

    def show_mode(self, mode):
        self.mode = mode
        for m, b in self.view_buttons.items():
            b.configure(style="Selected.TButton" if m == mode else "Tab.TButton")
        if mode == "grid":
            for f in (self.filebar, self.viewer, self.decisions):
                f.grid_remove()
            self.thumb.grid(row=1, column=0, sticky="nsew", pady=(0, 5))
        else:
            self.filebar.grid()
            self.viewer.grid()
            self.decisions.grid()
            self.thumb.grid(row=3, column=0, sticky="ew", pady=(0, 5))
        self.thumb.set_mode(mode)
        self.place_info()

    def search_hint(self):
        if self.app.search.get() or self.searchbox.focus_get() is self.searchbox:
            self.search_prompt.place_forget()
        else:
            self.search_prompt.place(x=3, rely=0.5, anchor="w")

    def update_scope(self, photos, visible, name):
        self.counts = {key: sum(matches(p, key) for p in photos) for key in FILTERS}
        analyzed = any(p.result for p in photos)
        for key, (b, num) in self.nav.items():
            bg = u.SELECT if key == name else u.SIDE
            fg = u.GOLD if key == name else u.TEXT
            b.configure(bg=bg, fg=fg, highlightbackground=bg)
            num.configure(
                text="—" if key in QUALITY and not analyzed else str(self.counts[key]),
                bg=bg,
                fg=u.GOLD if key == name else u.DIM,
            )
        self.active_filter.configure(text=name)
        self.counter.configure(text=f"{len(visible):,} 组")
        done = self.counts["已保留"] + self.counts["已淘汰"]
        self.tally.configure(text=f"已复核  {done:,} / {len(photos):,} 组")
        self.review_progress.place(relwidth=done / max(1, len(photos)), relheight=1)
        self.search_hint()

    def empty_state(self, title, body, action=None, cmd=None):
        if title is None:
            self.empty.place_forget()
            return
        self.empty.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.empty.lift()
        self.empty_title.configure(text=title)
        self.empty_body.configure(text=body)
        if action:
            self.empty_button.configure(text=action, command=cmd)
            self.empty_button.pack()
        else:
            self.empty_button.pack_forget()

    def photo_info(self, p, index, total):
        self.prev.state(["!disabled"] if index > 0 else ["disabled"])
        self.next.state(["!disabled"] if 0 <= index < total - 1 else ["disabled"])
        self.position.configure(text=f"{index + 1:,} / {total:,}" if p else "")
        self.undo.state(["!disabled"] if self.app.history else ["disabled"])
        for b in (self.keep, self.reject, self.info, self.rating, *self.stars):
            b.state(["!disabled"] if p else ["disabled"])
        if not p:
            return
        self.filename.configure(text=self.shorten(p.primary.name, 32))
        self.format.configure(text=" + ".join(x.suffix[1:].upper() for x in (p.raw, p.image) if x))
        rating = p.rating
        self.rating.configure(
            text=("未评分" if rating is None else "拒绝" if rating < 0 else f"{rating} 星") + " ▾"
        )
        for n, b in enumerate(self.stars, 1):
            filled = rating is not None and n <= rating
            b.configure(
                image=self.icons.get("starfilled" if filled else "star", u.GOLD if filled else u.DIM, 19),
                style="GoldStar.TButton" if filled else "Star.TButton",
            )
        self.keep.configure(text="已保留  P" if p.pick == "保留" else "保留  P")
        self.reject.configure(text="已淘汰  X" if p.pick == "淘汰" else "淘汰  X")
        stamp = (p.key, p.rating, p.pick, p.kind, id(p.result), id(p.meta))
        if stamp == self.detail_stamp:
            return
        self.detail_stamp = stamp
        r, m = p.result, p.meta or {}
        t = self.facts
        t.configure(state="normal")
        t.delete("1.0", "end")

        def section(title, body, tag="value"):
            t.insert("end", title + "\n", "section")
            t.insert("end", str(body) + "\n", tag)

        section("人工复核", p.pick or "未复核")
        section("星级来源", "工作台" if p.stars is not None else m.get("rating_source") or "未记录")
        section("文件位置", p.primary.relative_to(self.app.album))
        if m.get("camera"):
            section("相机", m["camera"])
        if m.get("time"):
            section("拍摄时间", m["time"])
        if r.get("error"):
            section("预览问题", r["error"])
        elif not r:
            section("自动初筛", "尚未分析")
        else:
            section("初筛建议", " · ".join(r.get("flags", [])) or "未命中筛选规则", "accent")
            if r.get("subject"):
                section("主体", f"{r['subject']}   {r.get('confidence', 0):.0%}")
            if r.get("focus"):
                section("对焦", r["focus"])
            if r.get("reasons"):
                section("判断依据", "\n".join(r["reasons"]))
            for key, title in (("candidates", "鸟种候选"), ("custom_candidates", "分类候选")):
                if r.get(key):
                    section(title, "\n".join(f"{n}   {score:.0%}" for n, score in r[key]))
        if p.kind:
            section("当前种类", p.kind)
        t.configure(state="disabled")
        self.viewer.schedule()
