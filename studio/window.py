from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import queue
import subprocess
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from catalog import Catalog, scan
from delivery import execute, transfer_engine
from dialogs import settings_dialog, delivery_dialog
from imaging import load_photo
from settings import HOME, LEGACY, Settings
from viewer import Viewer
from culling_workflow import FILTERS, matches, metadata, run_analysis, write_report


class Studio(tk.Tk):
    def __init__(self, initial=None):
        super().__init__()
        self.title("选片工作台")
        self.geometry("1250x765")
        self.minsize(940, 610)
        self.settings = Settings.load()
        self.album = self.catalog = self.current = None
        self.photos = []
        self.by_id = {}
        self.display_rows = {}
        self.visible = []
        self.events = queue.Queue()
        self.preview_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="preview")
        self.preview_future = None
        self.cache = OrderedDict()
        self.preview_number = 0
        self.busy = self.closing = False
        self.loading = False
        self.after_metadata = None
        self.cancel = threading.Event()
        self.last_refresh = 0
        self._style()
        self._layout()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.pump_job = self.after(60, self.pump)
        if initial:
            self.after(100, lambda: self.open(initial))

    def _style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        bg = "#22292c"
        panel = "#2a3235"
        fg = "#edf2ef"
        muted = "#b8c5c3"
        accent = "#9bdfbb"
        self.configure(bg=bg)
        self.option_add("*Font", ("Microsoft YaHei UI", 10))
        self.option_add("*TCombobox*Listbox.background", panel)
        self.option_add("*TCombobox*Listbox.foreground", fg)
        style.configure(
            ".",
            font=("Microsoft YaHei UI", 10),
            background=bg,
            foreground=fg,
            fieldbackground=panel,
            troughcolor="#161c1e",
            bordercolor="#3a4649",
        )
        style.configure("TButton", background="#344043", padding=(9, 5), borderwidth=0, focuscolor=accent)
        style.map(
            "TButton",
            background=[("active", "#46565a"), ("disabled", panel)],
            foreground=[("disabled", "#83908e")],
        )
        style.configure("Accent.TButton", background=accent, foreground="#10291c")
        style.map(
            "Accent.TButton",
            background=[("active", "#bceccd"), ("disabled", "#53665d")],
            foreground=[("disabled", "#bec7c0")],
        )
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 17, "bold"))
        style.configure("Head.TLabel", font=("Microsoft YaHei UI", 11, "bold"))
        style.configure("Muted.TLabel", foreground=muted)
        style.configure(
            "Treeview",
            background="#202628",
            fieldbackground="#202628",
            rowheight=29,
            foreground=fg,
            borderwidth=0,
        )
        style.map("Treeview", background=[("selected", "#37614e")], foreground=[("selected", "#ffffff")])
        style.configure("Treeview.Heading", background=panel, padding=(4, 5))
        style.map("TCombobox", fieldbackground=[("readonly", panel)], foreground=[("readonly", fg)])
        style.configure("Horizontal.TProgressbar", background=accent, troughcolor="#192122", borderwidth=0)

    def _layout(self):
        menu = tk.Menu(self)
        tools = tk.Menu(menu, tearoff=False)
        for label, fn in (
            ("调整初筛流程…", self.configure_flow),
            ("导出当前清单 CSV…", self.report),
            ("按样片文件夹选片…", lambda: self.import_picks(True)),
            ("按 TXT／CSV 清单选片…", lambda: self.import_picks(False)),
            ("用外部编辑器打开原片", self.edit),
            ("手动指定种类…", self.set_kind),
            ("撤销上次星级移动", lambda: self.recover("Undo")),
            ("继续中断的交付移动", lambda: self.recover("Resume")),
            ("撤回未发布的交付移动", lambda: self.recover("Restore")),
            ("经典配对、同步与备份…", self.classic),
            ("使用说明", self.help),
        ):
            tools.add_command(label=label, command=fn)
        menu.add_cascade(label="工具", menu=tools)
        self.config(menu=menu)
        header = ttk.Frame(self, padding=(14, 8))
        header.pack(fill="x")
        ttk.Label(header, text="选片工作台", style="Title.TLabel").pack(side="left", padx=(0, 16))
        self.batch_name = ttk.Label(header, text="尚未选择照片目录", style="Muted.TLabel")
        self.batch_name.pack(side="left", fill="x", expand=True)
        ttk.Button(header, text="打开照片目录", command=self.choose).pack(side="left", padx=4)
        self.run_button = ttk.Button(header, text="自动初筛", style="Accent.TButton", command=self.analyze)
        self.run_button.pack(side="left", padx=4)
        ttk.Button(header, text="导出与归类", command=self.export).pack(side="left", padx=4)
        row = ttk.Frame(self, padding=(14, 2, 14, 7))
        row.pack(fill="x")
        self.flow_label = ttk.Button(
            row, text="流程 · " + self.settings.profile, command=self.configure_flow
        )
        self.flow_label.pack(side="left", padx=(0, 10))
        ttk.Label(row, text="筛选").pack(side="left")
        self.filter = tk.StringVar(value=FILTERS[0])
        select = ttk.Combobox(row, values=FILTERS, state="readonly", textvariable=self.filter, width=12)
        select.pack(side="left", padx=5)
        select.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        for label in ("废片候选", "疑似未合焦", "疑似糊片", "主体居中"):
            ttk.Button(row, text=label, command=lambda value=label: self.quick_filter(value)).pack(
                side="left", padx=2
            )
        self.search = tk.StringVar()
        ttk.Entry(row, textvariable=self.search, width=15).pack(side="right")
        ttk.Label(row, text="搜索文件／种类", style="Muted.TLabel").pack(side="right", padx=5)
        self.search.trace_add("write", lambda *_: self.refresh())
        columns = ttk.Panedwindow(self, orient="horizontal")
        columns.pack(fill="both", expand=True, padx=10, pady=3)
        left = ttk.Frame(columns, width=238)
        columns.add(left, weight=1)
        self.counter = ttk.Label(left, text="照片  0", style="Head.TLabel", padding=(4, 5))
        self.counter.pack(anchor="w")
        self.tree = ttk.Treeview(
            left, columns=("name", "stars", "pick"), show="headings", selectmode="browse", height=10
        )
        for ident, text, width, stretch in (
            ("name", "文件", 136, True),
            ("stars", "星", 32, False),
            ("pick", "标记", 48, False),
        ):
            self.tree.heading(ident, text=text)
            self.tree.column(ident, width=width, minwidth=24, stretch=stretch)
        bar = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        bar.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.selected)
        self.viewer = Viewer(columns, lambda: self.preview(True))
        columns.add(self.viewer, weight=5)
        right = ttk.Frame(columns, width=225, padding=(10, 4))
        columns.add(right, weight=1)
        self.filename = ttk.Label(right, text="复核照片", style="Head.TLabel", wraplength=205)
        self.filename.pack(anchor="w", pady=(4, 3))
        self.info = ttk.Label(right, text="", style="Muted.TLabel", wraplength=215)
        self.info.pack(anchor="w", pady=(0, 9))
        self.stars_label = ttk.Label(right, text="星级")
        self.stars_label.pack(anchor="w")
        rating = ttk.Frame(right)
        rating.pack(fill="x", pady=(4, 8))
        for n in range(6):
            ttk.Button(rating, text=str(n), width=2, command=lambda s=n: self.mark("stars", s)).pack(
                side="left", expand=True, fill="x", padx=1
            )
        verdict = ttk.Frame(right)
        verdict.pack(fill="x")
        for name in ("保留", "淘汰"):
            ttk.Button(verdict, text=name, command=lambda v=name: self.mark("pick", v)).pack(
                side="left", fill="x", expand=True, padx=1
            )
        ttk.Button(right, text="清除人工标记", command=self.clear_mark).pack(anchor="w", pady=5)
        ttk.Separator(right).pack(fill="x", pady=8)
        self.details = ttk.Label(right, text="", wraplength=220, justify="left")
        self.details.pack(anchor="nw", fill="x")
        bottom = ttk.Frame(right)
        bottom.pack(side="bottom", fill="x")
        ttk.Button(bottom, text="指定种类", command=self.set_kind).pack(side="left", padx=1)
        ttk.Button(bottom, text="对比邻片", command=self.compare).pack(side="left", padx=1)
        status = ttk.Frame(self, padding=(12, 5))
        status.pack(fill="x")
        self.status = ttk.Label(status, text="可将整批照片目录拖到启动入口。", style="Muted.TLabel")
        self.status.pack(side="left", fill="x", expand=True)
        self.progress = ttk.Progressbar(status, length=120, maximum=100)
        self.progress.pack(side="left", padx=7)
        self.stopbtn = ttk.Button(status, text="暂停", command=self.pause, state="disabled")
        self.stopbtn.pack(side="left")
        for key, fn in [
            ("Left", lambda: self.step(-1)),
            ("Right", lambda: self.step(1)),
            ("p", lambda: self.mark("pick", "保留", True)),
            ("x", lambda: self.mark("pick", "淘汰", True)),
            ("u", self.clear_mark),
            ("f", self.viewer.toggle),
        ]:
            self.bind("<" + key + ">", lambda e, fn=fn: self.shortcut(e, fn))
        for n in range(6):
            self.bind(str(n), lambda e, n=n: self.shortcut(e, lambda: self.mark("stars", n)))
        self.bind("<Control-o>", lambda e: self.choose())

    def shortcut(self, event, fn):
        if self.grab_current() is None and event.widget.winfo_class() not in (
            "TEntry",
            "Entry",
            "TCombobox",
            "TSpinbox",
            "Text",
        ):
            fn()
            return "break"

    def tell(self, text):
        self.status.configure(text=text)

    def idle_ok(self):
        if self.busy:
            self.tell("当前任务正在进行。可等待完成，或先暂停初筛。")
            return False
        return True

    def choose(self):
        if not self.idle_ok():
            return
        old = Path(self.settings.last_folder) if self.settings.last_folder else None
        folder = filedialog.askdirectory(
            title="选择整批照片所在目录", initialdir=str(old) if old and old.is_dir() else None
        )
        if folder:
            self.open(folder)

    def worker(self, fn, done, cancellable=True):
        self.busy = True
        self.cancel = threading.Event()
        self.stopbtn.configure(state="normal" if cancellable else "disabled")
        self.run_button.configure(state="disabled")
        self.progress.configure(value=0)

        def run():
            try:
                self.events.put(("done", (done, fn(), None)))
            except Exception as exc:
                self.events.put(("done", (done, None, exc)))

        threading.Thread(target=run, name="photo-job", daemon=False).start()

    def emit(self, kind, value):
        self.events.put((kind, value))

    def open(self, folder):
        if not self.idle_ok():
            return
        root = Path(folder).absolute()
        if not root.is_dir():
            messagebox.showerror("打开照片", f"目录不存在：{root}", parent=self)
            return
        self.album = root
        self.settings.last_folder = str(root)
        self.settings.save()
        self.batch_name.configure(text=root.name or str(root))
        options = replace(self.settings)
        if self.catalog:
            self.catalog.close()
        self.catalog = Catalog(root)
        self.photos = []
        self.by_id = {}
        self.visible = []
        self.current = None
        self.cache.clear()
        self.preview_number += 1
        self.tree.delete(*self.tree.get_children())
        self.viewer.waiting()
        self.refresh()
        self.tell("正在列出照片…")
        self.loading = True
        self.after_metadata = None

        def job():
            photos, issues = scan(root, options, self.cancel)
            self.catalog.load(photos)
            self.emit("album", photos)
            metadata(photos, self.catalog, self.cancel, self.emit)
            return f"已载入 {len(photos)} 组照片" + (
                f"  ·  {len(issues)} 项扫描提示，首项 {issues[0]}" if issues else ""
            )

        def loaded(text):
            self.tell(text)
            pending, self.after_metadata = self.after_metadata, None
            if pending:
                pending()

        self.worker(job, loaded)

    def pause(self):
        self.after_metadata = None
        self.cancel.set()
        self.tell("正在完成当前照片，已有结果会保存。")

    def pump(self):
        self.pump_job = None
        try:
            for _ in range(120):
                try:
                    kind, value = self.events.get_nowait()
                except queue.Empty:
                    break
                if kind == "done":
                    fn, data, err = value
                    self.busy = False
                    self.loading = False
                    self.stopbtn.configure(state="disabled")
                    self.run_button.configure(state="normal")
                    self.refresh()
                    if err:
                        self.tell(str(err))
                        if not self.closing and not isinstance(err, InterruptedError):
                            messagebox.showerror("操作提示", str(err), parent=self)
                    elif not self.closing:
                        fn(data)
                    if self.closing:
                        self.close()
                        return
                elif kind == "album":
                    self.photos = value
                    self.by_id = {p.key: p for p in value}
                    self.refresh()
                    if value:
                        self.run_button.configure(state="normal")
                elif kind == "progress":
                    label, i, total = value
                    self.tell(label)
                    self.progress.configure(value=100 * i / max(1, total))
                    if time.monotonic() - self.last_refresh > 0.8:
                        self.refresh()
                elif kind == "preview":
                    number, p, full, data, error = value
                    if number != self.preview_number or p is not self.current:
                        continue
                    if error:
                        self.viewer.notice(str(error))
                    else:
                        if not full:
                            self.cache[(p.key, p.signature)] = data
                            while len(self.cache) > 7:
                                self.cache.popitem(last=False)
                        self.viewer.show(p, *data)
                elif kind == "compare":
                    p, q, images, error = value
                    if error:
                        self.tell(str(error))
                    elif self.current is p:
                        self.show_comparison(p, q, images)
        finally:
            if not (self.closing and not self.busy) and self.winfo_exists():
                self.pump_job = self.after(70, self.pump)

    def refresh(self):
        self.last_refresh = time.monotonic()
        query = self.search.get().strip().casefold()
        self.visible = self.filtered(self.photos, self.filter.get(), query)
        old = self.tree.get_children()
        ids = [p.key for p in self.visible]
        if tuple(ids) != old:
            self.tree.delete(*old)
            self.display_rows = {p.key: self.row(p) for p in self.visible}
            for key, values in self.display_rows.items():
                self.tree.insert("", "end", iid=key, values=values)
            if self.current and self.current.key in ids:
                self.tree.selection_set(self.current.key)
            elif ids:
                self.tree.selection_set(ids[0])
            else:
                self.current = None
                self.preview_number += 1
                self.viewer.waiting()
        else:
            for p in self.visible:
                new = self.row(p)
                if self.display_rows.get(p.key) != new:
                    self.display_rows[p.key] = new
                    self.tree.item(p.key, values=new)
        self.counter.configure(text=f"照片  {len(ids)} / {len(self.photos)}")
        self.detail()

    @staticmethod
    def filtered(photos, name, query):
        return [
            p
            for p in photos
            if matches(p, name)
            and (
                not query
                or query in (p.primary.name + " " + p.kind + " " + p.result.get("subject", "")).casefold()
            )
        ]

    @staticmethod
    def row(p):
        return (
            p.primary.name,
            str(p.rating) if p.rating is not None else "·",
            p.pick or ("初筛" if "废片候选" in p.result.get("flags", []) else ""),
        )

    def selected(self, event=None):
        ids = self.tree.selection()
        if ids and ids[0] in self.by_id:
            p = self.by_id[ids[0]]
            if p is not self.current:
                self.current = p
                self.viewer.waiting(p)
                self.preview()
            self.detail()

    def preview(self, full=False):
        p = self.current
        if not p:
            return
        self.preview_number += 1
        number = self.preview_number
        if self.preview_future:
            self.preview_future.cancel()
        key = (p.key, p.signature)
        if not full and key in self.cache:
            self.viewer.show(p, *self.cache[key])
            return

        def work():
            try:
                self.emit("preview", (number, p, full, load_photo(p, full), None))
            except Exception as e:
                self.emit("preview", (number, p, full, None, e))

        self.preview_future = self.preview_pool.submit(work)

    def detail(self):
        p = self.current
        if not p:
            self.filename.configure(text="复核照片")
            self.info.configure(text="")
            self.stars_label.configure(text="星级")
            self.details.configure(text="")
            return
        r = p.result
        m = p.meta or {}
        self.filename.configure(text=p.primary.name)
        self.info.configure(
            text=" + ".join(x.suffix[1:].upper() for x in p.files) + "\n" + m.get("camera", "")
        )
        self.stars_label.configure(
            text=f"星级   {p.rating if p.rating is not None else '未评分'}   "
            + ("· 工作台" if p.stars is not None else m.get("rating_source", ""))
        )
        lines = [f"人工标记   {p.pick or '未复核'}"]
        if r:
            lines += [
                "",
                "、".join(r.get("flags", [])) or ("需检查" if r.get("error") else "未命中筛选规则"),
            ]
            if r.get("subject"):
                lines.append(f"主体   {r['subject']}  {r['confidence']:.0%}")
            if r.get("focus"):
                lines.append(f"对焦   {r['focus']}")
            if r.get("roi_sharp") is not None:
                lines.append(f"局部 / 全图   {r['roi_sharp']:.0f} / {r['sharp']:.0f}")
            if r.get("candidates"):
                lines += ["", "鸟种候选"] + [f"{name}   {s:.0%}" for name, s in r["candidates"]]
            if r.get("custom_candidates"):
                lines += ["", "自定义分类候选"] + [
                    f"{name}   {s:.0%}" for name, s in r["custom_candidates"]
                ]
            lines += r.get("reasons", [])[:3]
        else:
            lines += ["", "尚未自动初筛"]
        if p.species:
            lines.append("人工种类   " + p.species)
        self.details.configure(text="\n".join(lines))
        self.viewer.schedule()

    def step(self, offset):
        if self.current not in self.visible:
            return
        i = self.visible.index(self.current) + offset
        if 0 <= i < len(self.visible):
            key = self.visible[i].key
            self.tree.selection_set(key)
            self.tree.see(key)
            self.selected()

    def mark(self, field, value, advance=False):
        if not self.current:
            return
        old = self.current
        following = None
        if advance and old in self.visible:
            pos = self.visible.index(old) + 1
            if pos < len(self.visible):
                following = self.visible[pos]
        self.catalog.mark(old, field, value)
        self.refresh()
        if following and following in self.visible:
            self.tree.selection_set(following.key)
            self.tree.see(following.key)
            self.selected()

    def clear_mark(self):
        if self.current:
            self.catalog.mark(self.current, "pick", "")
            self.catalog.mark(self.current, "stars", None)
            self.refresh()

    def set_kind(self):
        if self.current:
            name = simpledialog.askstring(
                "指定种类",
                "填写确认的物种或自定义类别，留空恢复自动结果。",
                initialvalue=self.current.kind,
                parent=self,
            )
            if name is not None:
                self.mark("species", name.strip())

    def quick_filter(self, label):
        if not self.album:
            return
        self.filter.set(label)
        self.refresh()
        if self.busy and not self.loading:
            return
        cfg = self.settings
        if label == "主体居中" and not cfg.center:
            cfg.center = True
            cfg.profile = "自定义"
        if label == "疑似未合焦" and not cfg.focus:
            cfg.focus = True
            cfg.profile = "自定义"
        if label == "疑似糊片" and not cfg.sharpness:
            cfg.sharpness = True
            cfg.profile = "自定义"
        if label == "废片候选" and not (cfg.sharpness or cfg.exposure or cfg.focus):
            cfg.sharpness = True
            cfg.profile = "自定义"
        signature = cfg.analysis_key()
        if any(p.recipe != signature or not p.result for p in self.photos):
            cfg.save()
            self.flow_label.configure(text="流程 · " + cfg.profile)
            self.analyze()

    def analyze(self):
        if self.loading:
            self.after_metadata = self.analyze
            self.tell("已安排初筛。读取已有评级后自动开始，可先看图。")
            return
        if not self.idle_ok():
            return
        if not self.photos:
            self.tell("先打开有照片的目录。")
            return
        opts = replace(self.settings)
        if not any(
            (
                opts.focus,
                opts.sharpness,
                opts.exposure,
                opts.subject,
                opts.center,
                opts.birds,
                opts.classifier,
            )
        ):
            self.tell("请在流程设置中启用至少一项分析。")
            return

        def job():
            metadata(self.photos, self.catalog, self.cancel, self.emit)
            return run_analysis(self.photos, self.catalog, opts, self.cancel, self.emit)

        self.tell("正在准备自动初筛…")
        self.worker(job, lambda s: self.tell(s))

    def configure_flow(self):
        if self.idle_ok():
            settings_dialog(self)

    def changed_settings(self, rescan):
        self.flow_label.configure(text="流程 · " + self.settings.profile)
        if rescan and self.album:
            self.open(self.album)
            return
        self.tell("流程已保存，点「自动初筛」按新设置更新结果。")

    def export(self):
        if self.photos and (self.loading or self.idle_ok()):
            delivery_dialog(self)

    def deliver(self, items, dest, action, fmt, edge, contrast):
        self.tell(f"准备{action} {len(items)} 个文件…")

        def job():
            execute(
                self.album,
                items,
                dest,
                action,
                fmt,
                edge,
                contrast,
                lambda s, i, n: self.emit("progress", (s, i, n)),
            )

        def done(_):
            if action != "复制":
                self.open(self.album)
            else:
                self.tell(f"交付完成  ·  {len(items)} 个文件  ·  {dest}")

        self.worker(job, done, cancellable=False)

    def recover(self, action):
        if not self.album or not self.idle_ok():
            return
        title = {
            "Undo": "撤销最近一次星级移动，恢复文件位置",
            "Restore": "撤回尚未发布的交付移动",
            "Resume": "继续中断的交付移动",
        }[action]
        if messagebox.askyesno(title, f"{title}？\n\n{self.album}", parent=self):
            self.worker(
                lambda: transfer_engine(self.album, action),
                lambda _: self.open(self.album),
                cancellable=False,
            )

    def report(self):
        if not self.photos:
            return
        name = filedialog.asksaveasfilename(
            parent=self,
            title="将当前筛选结果保存到新 CSV",
            defaultextension=".csv",
            initialfile="选片清单.csv",
            filetypes=[("CSV", "*.csv")],
        )
        if name:
            try:
                write_report(name, list(self.visible))
                self.tell("已保存选片清单  " + name)
            except OSError as e:
                messagebox.showerror("保存清单", str(e), parent=self)

    def edit(self):
        if not self.current:
            return
        if not self.settings.editor:
            self.tell("先在「调整初筛流程」选择外部图像编辑器。")
            self.configure_flow()
            return
        try:
            subprocess.Popen([self.settings.editor, str(self.current.primary)], shell=False)
        except OSError as e:
            messagebox.showerror("图像编辑器", str(e), parent=self)

    def import_picks(self, folder):
        from picks import match_list, read_list

        if not self.photos or not self.idle_ok():
            return
        source = (
            filedialog.askdirectory(parent=self, title="选择装有已选样片的文件夹")
            if folder
            else filedialog.askopenfilename(
                parent=self, title="选择 UTF-8 文件名清单", filetypes=[("选片清单", "*.txt *.csv")]
            )
        )
        if not source:
            return
        try:
            found, missing, ambiguous = match_list(self.photos, read_list(source))
        except (ValueError, OSError) as exc:
            messagebox.showerror("导入选片", str(exc), parent=self)
            return
        summary = f"唯一匹配 {len(found)} 组，缺少 {missing} 组，同名歧义 {ambiguous} 组。"
        if not found:
            self.tell(summary)
            return
        if messagebox.askyesno(
            "导入选片", summary + "\n\n将匹配项的选择、星级或种类保存到本机工作台？", parent=self
        ):
            self.catalog.mark_many(found)
            self.refresh()
            self.tell(summary)

    def classic(self):
        if self.loading and self.photos:
            self.after_metadata = self.classic
            self.cancel.set()
            self.tell("正在结束当前评级读取，随后打开经典工具。")
            return
        if not self.album or not self.idle_ok():
            return

        def run():
            subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-STA",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(LEGACY / "start.ps1"),
                    "-Path",
                    str(self.album),
                ],
                creationflags=subprocess.CREATE_NEW_CONSOLE,
                check=True,
            )

        self.tell("经典工具已启动，退出后工作台会刷新照片目录。")
        self.worker(run, lambda _: self.open(self.album), cancellable=False)

    def compare(self):
        if self.current not in self.visible or len(self.visible) < 2:
            return
        i = self.visible.index(self.current)
        p = self.current
        q = self.visible[i + 1] if i + 1 < len(self.visible) else self.visible[i - 1]
        self.tell("正在载入两张照片…")

        def job():
            try:
                self.emit("compare", (p, q, [load_photo(x) for x in (p, q)], None))
            except Exception as e:
                self.emit("compare", (p, q, None, e))

        self.preview_pool.submit(job)

    def show_comparison(self, p, q, images):
        from PIL import ImageTk

        w = tk.Toplevel(self)
        w.title("邻片对比")
        w.transient(self)
        size = (min(620, (self.winfo_screenwidth() - 90) // 2), min(560, self.winfo_screenheight() - 150))
        for col, (photo, (im, _)) in enumerate(zip((p, q), images)):
            view = im.copy()
            view.thumbnail(size)
            frame = ttk.Frame(w, padding=6)
            frame.grid(row=0, column=col, sticky="n")
            t = ImageTk.PhotoImage(view)
            label = ttk.Label(frame, image=t)
            label.image = t
            label.pack()
            ttk.Label(frame, text=photo.primary.name).pack()
            ttk.Button(
                frame,
                text="保留这张",
                command=lambda x=photo: (self.catalog.mark(x, "pick", "保留"), self.refresh(), w.destroy()),
            ).pack()
        w.grab_set()

    def help(self):
        from tkinter.scrolledtext import ScrolledText

        path = HOME / "使用说明.md"
        win = tk.Toplevel(self)
        win.title("选片工作台 · 使用说明")
        win.geometry("780x580")
        body = ScrolledText(
            win, wrap="word", padx=18, pady=12, bg="#22292c", fg="#edf2ef", font=("Microsoft YaHei UI", 11)
        )
        body.pack(fill="both", expand=True)
        body.insert(
            "end",
            path.read_text(encoding="utf-8")
            if path.is_file()
            else "打开目录 → 自动初筛 → 筛选并复核 → 导出与归类。",
        )
        body.configure(state="disabled")

    def close(self):
        if self.busy:
            self.closing = True
            self.cancel.set()
            self.tell("正在保存并结束当前操作…")
            return
        self.closing = True
        if self.pump_job:
            self.after_cancel(self.pump_job)
            self.pump_job = None
        self.preview_pool.shutdown(wait=False, cancel_futures=True)
        if self.catalog:
            self.catalog.close()
        self.destroy()
