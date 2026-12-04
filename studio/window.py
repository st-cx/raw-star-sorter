from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import queue
import sqlite3
import subprocess
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from catalog import Catalog, Photo, scan
from delivery import execute, transfer_engine
from dialogs import settings_dialog, delivery_dialog
from imaging import load_photo
from settings import HOME, LEGACY, Settings
import ui_theme as ui
from workspace_ui import Workspace, QUALITY
from culling_workflow import matches, metadata, run_analysis, write_report


class Studio(tk.Tk):
    def __init__(self, initial=None):
        super().__init__()
        self.title("选片工作台")
        self.geometry("1320x800")
        self.minsize(790, 540)
        self.settings = Settings.load()
        self.album = self.catalog = self.current = None
        self.photos = []
        self.by_id = {}
        self.positions = {}
        self.history = deque(maxlen=100)
        self.resume_key = None
        self.last_selected_key = None
        self.job_type = None
        self.search_job = None
        self.visible = []
        self.events = queue.Queue()
        self.preview_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="preview")
        self.preview_future = None
        self.cache = OrderedDict()
        self.preview_number = 0
        self.busy = self.closing = False
        self.loading = False
        self.pending = OrderedDict()
        self.hold_queue = False
        self.cancel = threading.Event()
        self.last_refresh = 0
        ui.install(self)
        self.filter = tk.StringVar(value="全部照片")
        self.search = tk.StringVar()
        self.ui = Workspace(self)
        self.viewer, self.status = self.ui.viewer, self.ui.status
        self.ui.show_mode("review")
        self.bind_keys()
        self.search.trace_add("write", self.search_changed)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.pump_job = self.after(60, self.pump)
        self.initial_job = None
        if initial:
            self.initial_job = self.after(100, lambda: self.open(initial))
        elif self.ui.recent:
            self.load_cover()

    def bind_keys(self):
        for key, fn in (
            ("Left", lambda: self.step(-1)),
            ("Right", lambda: self.step(1)),
            ("p", lambda: self.mark("pick", "保留", True)),
            ("x", lambda: self.mark("pick", "淘汰", True)),
            ("u", self.clear_mark),
            ("f", self.viewer.toggle),
            ("g", lambda: self.set_mode("grid")),
            ("e", lambda: self.set_mode("review")),
            ("Control-z", self.undo_mark),
            ("Up", lambda: self.grid_step(-1)),
            ("Down", lambda: self.grid_step(1)),
        ):
            self.bind("<" + key + ">", lambda ev, fn=fn: self.shortcut(ev, fn))
            if len(key) == 1 and key.isalpha():
                self.bind("<" + key.upper() + ">", lambda ev, fn=fn: self.shortcut(ev, fn))
        for n in range(6):
            self.bind(str(n), lambda ev, n=n: self.shortcut(ev, lambda: self.mark("stars", n)))
        self.bind("<Control-o>", lambda e: self.shortcut(e, self.choose))
        self.bind("<Control-f>", lambda e: self.shortcut(e, self.ui.searchbox.focus_set))
        self.ui.thumb.canvas.bind("<Return>", lambda e: self.set_mode("review"))
        self.bind(
            "<Escape>",
            lambda e: self.ui.toggle_info() if self.ui.inspect and not self.grab_current() else None,
        )

    def load_cover(self):
        recent = self.ui.recent
        stored = self.settings.last_preview

        def work():
            try:
                p = Path(stored) if stored else None
                if not p or not p.is_file() or not p.is_relative_to(recent):
                    for d in (recent / "matched_jpg", recent):
                        if d.is_dir():
                            p = next(
                                (f for f in d.iterdir() if f.suffix.lower() in {".jpg", ".jpeg"}), None
                            )
                            if p:
                                break
                if p and p.is_file():
                    photo = (
                        Photo(None, p, None)
                        if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
                        else Photo(p, None, None)
                    )
                    image, _ = load_photo(photo, max_edge=720)
                    self.emit("cover", image)
            except (OSError, ValueError, RuntimeError):
                pass

        self.preview_pool.submit(work)

    def remember(self):
        photo = self.current or self.by_id.get(self.last_selected_key)
        if self.catalog and photo:
            self.catalog.remember(photo.key)
            self.settings.last_preview = str(photo.image or photo.raw)
            self.settings.save()

    def search_changed(self, *_):
        if self.search_job:
            self.after_cancel(self.search_job)
        self.search_job = self.after(100, self.apply_search)

    def apply_search(self):
        self.search_job = None
        self.refresh()

    def reset_view(self):
        self.search.set("")
        self.quick_filter("全部照片")

    def set_mode(self, mode):
        if not self.album or self.ui.mode == mode:
            return
        self.ui.show_mode(mode)
        if mode == "review" and self.current and self.viewer.image_data is None:
            self.preview()
        self.ui.thumb.canvas.focus_set()
        self.refresh()

    def grid_step(self, direction):
        if self.ui.mode == "grid":
            self.step(direction * self.ui.thumb.columns)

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
        if self.busy and self.job_type not in ("analysis", "scan") and not self.idle_ok():
            return
        old = Path(self.settings.last_folder) if self.settings.last_folder else None
        folder = filedialog.askdirectory(
            parent=self, title="选择整批照片所在目录", initialdir=str(old) if old and old.is_dir() else None
        )
        if folder:
            self.open(folder)

    def dispatch_pending(self):
        if self.pending and not self.busy and not self.hold_queue and not self.closing:
            _, action = self.pending.popitem(last=False)
            action()

    def worker(self, fn, done, cancellable=True, kind=None, on_error=None):
        if self.busy:
            raise RuntimeError("当前任务尚未结束。")
        self.busy = True
        self.cancel = threading.Event()
        self.job_type = kind
        self.ui.job_view(True, cancellable)
        self.ui.progress.configure(value=0)
        self.sync_actions()

        def run():
            try:
                self.events.put(("done", (done, fn(), None, on_error)))
            except Exception as exc:
                self.events.put(("done", (done, None, exc, on_error)))

        threading.Thread(target=run, name="photo-job", daemon=False).start()

    def emit(self, kind, value):
        self.events.put((kind, value))

    def open(self, folder):
        root = Path(folder).absolute()
        if self.busy:
            if self.job_type in ("analysis", "scan"):
                self.pending.clear()
                self.pending["open"] = lambda: self.open(root)
                self.cancel.set()
                self.sync_actions()
                self.tell("正在结束当前任务，随后切换到 " + root.name)
            else:
                self.idle_ok()
            return
        if not root.is_dir():
            messagebox.showerror("打开照片", f"目录不存在：{root}", parent=self)
            return
        try:
            catalog = Catalog(root)
        except (OSError, RuntimeError, sqlite3.Error) as error:
            messagebox.showerror("打开照片", str(error), parent=self)
            return
        self.remember()
        if self.album and self.album != root:
            self.settings.last_preview = ""
        self.album = root
        self.settings.last_folder = str(root)
        self.settings.save()
        self.ui.show_album(root)
        options = replace(self.settings)
        if self.catalog:
            self.catalog.close()
        self.catalog = catalog
        self.resume_key = catalog.last_viewed()
        self.last_selected_key = None
        self.history.clear()
        self.filter.set("全部照片")
        self.search.set("")
        self.ui.show_mode("review")
        self.photos = []
        self.by_id = {}
        self.visible = []
        self.current = None
        self.cache.clear()
        self.preview_number += 1
        self.loading = True
        self.viewer.waiting()
        self.refresh()
        self.tell("正在列出照片…")
        self.pending.clear()

        def job():
            photos, issues = scan(root, options, self.cancel)
            self.catalog.load(photos)
            self.emit("album", photos)
            metadata(photos, self.catalog, self.cancel, self.emit)
            return f"已载入 {len(photos)} 组照片" + (
                f"  ·  {len(issues)} 项扫描提示，首项 {issues[0]}" if issues else ""
            )

        self.worker(job, self.tell, kind="scan")

    def pause(self):
        self.pending.clear()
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
                    fn, data, err, on_error = value
                    self.busy = False
                    self.loading = False
                    self.job_type = None
                    self.ui.job_view(False, False)
                    self.refresh()
                    if err:
                        self.tell(str(err))
                        if on_error and not self.closing:
                            on_error(err)
                        elif not self.closing and not isinstance(err, InterruptedError):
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
                    focus = self.focus_get()
                    if value and (focus is None or not focus.winfo_ismapped()):
                        self.ui.thumb.canvas.focus_set()
                    self.sync_actions()
                elif kind == "progress":
                    label, i, total = value
                    self.tell(label)
                    self.ui.progress.configure(value=100 * i / max(1, total))
                    if time.monotonic() - self.last_refresh > 0.8:
                        self.refresh()
                elif kind == "thumb":
                    self.ui.thumb.accept(*value)
                elif kind == "cover":
                    if not self.album:
                        self.ui.home_cover = value
                        self.ui.paint_cover()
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
            self.dispatch_pending()
        finally:
            if not (self.closing and not self.busy) and self.winfo_exists():
                self.pump_job = self.after(70, self.pump)

    def sync_actions(self):
        switching = "open" in self.pending or "rescan" in self.pending
        available = bool(self.photos) and not switching

        def enabled(widget, allowed):
            widget.state(["!disabled"] if allowed else ["disabled"])

        enabled(self.ui.open_btn, not self.busy or self.job_type in ("scan", "analysis"))
        enabled(self.ui.run_btn, available and (not self.busy or self.loading))
        enabled(self.ui.export_btn, available and (not self.busy or self.loading))
        enabled(self.ui.profile, not switching and (not self.busy or self.loading))

    def refresh(self):
        self.last_refresh = time.monotonic()
        query = self.search.get().strip().casefold()
        name = self.filter.get()
        old_key = self.current.key if self.current else None
        old_index = self.positions.get(old_key, 0)
        self.visible = self.filtered(self.photos, name, query)
        self.positions = {p.key: i for i, p in enumerate(self.visible)}
        selected = old_key if old_key in self.positions else None
        if self.resume_key and self.photos:
            if self.resume_key in self.positions:
                selected = self.resume_key
            self.resume_key = None
        if selected is None and self.visible:
            selected = self.visible[min(old_index, len(self.visible) - 1)].key
        self.ui.update_scope(self.photos, self.visible, name)
        self.ui.thumb.set_photos(self.visible, selected)
        if selected:
            self.select_key(selected)
        else:
            if self.current:
                self.current = None
                self.preview_number += 1
                self.viewer.waiting()
            self.ui.photo_info(None, -1, 0)
        self.sync_actions()
        if self.visible:
            self.ui.empty_state(None, "")
        elif self.loading and not self.photos:
            self.ui.empty_state("正在打开目录", "照片列出后就能开始复核。")
        elif not self.photos:
            self.ui.empty_state(
                "目录中没有照片", "可选择含有 RAW 或 JPG 的拍摄目录。", "打开其他目录", self.choose
            )
        elif query:
            self.ui.empty_state(
                "没有搜索结果", "试试其他文件名、主体或种类。", "清空搜索", lambda: self.search.set("")
            )
        elif name in QUALITY and (self.loading or self.job_type == "analysis"):
            self.ui.empty_state(
                "正在等待初筛结果", "符合条件的照片会陆续出现在这里。", "查看全部照片", self.reset_view
            )
        elif name == "未复核" and self.history:
            self.ui.empty_state(
                "这批照片已复核完",
                "可以导出已保留照片，或撤销刚才的人工标记。",
                "撤销上次标记",
                self.undo_mark,
            )
        else:
            self.ui.empty_state(
                "当前筛选没有照片",
                f"本批次共有 {len(self.photos):,} 组照片。",
                "查看全部照片",
                self.reset_view,
            )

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

    def select_key(self, key):
        if key not in self.positions:
            return
        p = self.by_id[key]
        self.last_selected_key = key
        if self.current is not p:
            self.current = p
            self.viewer.waiting(p)
            self.ui.thumb.select(key)
            self.preview_number += 1
            if self.ui.mode == "review":
                self.preview()
        self.ui.photo_info(p, self.positions[key], len(self.visible))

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

    def step(self, offset):
        if not self.current:
            return
        i = self.positions.get(self.current.key, -1) + offset
        if 0 <= i < len(self.visible):
            self.select_key(self.visible[i].key)

    def change_mark(self, p, fields, advance=False):
        before = {key: getattr(p, key) for key in fields}
        i = self.positions.get(p.key, -1)
        following = self.visible[i + 1].key if advance and 0 <= i < len(self.visible) - 1 else None
        if before != fields:
            self.catalog.mark_many([(p, fields)])
            self.history.append((p.key, before, dict(fields)))
        self.refresh()
        if following:
            self.select_key(following)

    def mark(self, field, value, advance=False):
        if self.current:
            self.change_mark(self.current, {field: value}, advance)

    def undo_mark(self):
        if not self.history:
            return
        key, before, after = self.history.pop()
        photo = self.by_id.get(key)
        if photo and all(getattr(photo, k) == v for k, v in after.items()):
            self.catalog.mark_many([(photo, before)])
            self.refresh()
            self.select_key(key)
            self.tell("已撤销人工标记  ·  " + photo.primary.name)
        else:
            self.refresh()

    def clear_mark(self):
        if self.current:
            self.change_mark(self.current, {"pick": "", "stars": None})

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
        if label not in QUALITY or (self.busy and not self.loading):
            return
        opts = replace(self.settings)
        module = {"主体居中": "center", "疑似未合焦": "focus", "疑似糊片": "sharpness"}.get(label)
        if module:
            setattr(opts, module, True)
        elif not (opts.sharpness or opts.exposure or opts.focus):
            opts.sharpness = True
        signature = opts.analysis_key()
        if (self.loading and not self.photos) or any(
            p.recipe != signature or not p.result for p in self.photos
        ):
            self.analyze(opts)

    def analyze(self, options=None):
        if self.loading:
            self.pending["analysis"] = lambda: self.analyze(options)
            self.tell("已安排初筛。读取已有评级后自动开始，可先看图。")
            return
        if not self.idle_ok():
            return
        if not self.photos:
            self.tell("先打开有照片的目录。")
            return
        opts = options or replace(self.settings)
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
        self.worker(job, lambda text: self.tell(text), kind="analysis")

    def configure_flow(self):
        if self.loading or self.idle_ok():
            settings_dialog(self)

    def changed_settings(self, rescan, start=False):
        self.ui.profile.configure(text=self.settings.profile + "  ▾")

        def apply():
            if rescan and self.album:
                self.open(self.album)
            if start:
                self.analyze()

        if rescan and self.loading:
            self.pending.clear()
            self.pending["rescan"] = apply
            self.cancel.set()
            self.sync_actions()
        else:
            apply()
        if not start and not rescan:
            self.tell("流程已保存。")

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
            self.history.clear()
            self.refresh()
            self.tell(summary)

    def classic(self):
        if self.loading and self.photos:
            self.pending.clear()
            self.pending["classic"] = self.classic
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
        p = self.current
        if not p or p.key not in self.positions or len(self.visible) < 2:
            return
        i = self.positions[p.key]
        q = self.visible[i + 1] if i + 1 < len(self.visible) else self.visible[i - 1]
        self.tell("正在载入两张照片…")

        def job():
            try:
                self.emit("compare", (p, q, [load_photo(x) for x in (p, q)], None))
            except Exception as e:
                self.emit("compare", (p, q, None, e))

        self.preview_pool.submit(job)

    def show_comparison(self, p, q, images):
        from PIL import ImageOps, ImageTk

        win = tk.Toplevel(self)
        self.tell("已打开邻片对比")
        win.title("邻片对比")
        win.transient(self)
        win.configure(bg=ui.BG)
        width = max(620, min(self.winfo_width() - 50, 1180))
        height = max(420, min(self.winfo_height() - 65, 715))
        win.geometry(
            f"{width}x{height}+{max(0, self.winfo_rootx() + 16)}+{max(0, self.winfo_rooty() + 12)}"
        )
        win.minsize(560, 360)
        win.grab_set()
        win.bind("<Escape>", lambda _: win.destroy())
        bar = tk.Frame(win, bg=ui.BG, padx=16, pady=12)
        bar.pack(fill="x")
        ui.label(bar, "邻片对比", size=21, bold=True).pack(side="left")
        ttk.Button(bar, text="返回复核", command=win.destroy, style="Ghost.TButton").pack(side="right")
        area = tk.Frame(win, bg=ui.BG, padx=8, pady=8)
        area.pack(fill="both", expand=True)
        area.rowconfigure(0, weight=1)

        def review(photo):
            win.destroy()
            self.select_key(photo.key)
            self.set_mode("review")

        def keep(photo):
            win.destroy()
            self.change_mark(photo, {"pick": "保留"})

        for col, (photo, (im, _)) in enumerate(zip((p, q), images)):
            area.columnconfigure(col, weight=1, uniform="photo")
            frame = tk.Frame(area, bg=ui.SIDE)
            frame.grid(row=0, column=col, sticky="nsew", padx=4)
            ui.label(frame, photo.primary.name, bg=ui.SIDE, bold=True).pack(anchor="w", padx=10, pady=8)
            controls = tk.Frame(frame, bg=ui.SIDE, padx=8, pady=7)
            controls.pack(side="bottom", fill="x")
            ttk.Button(
                controls, text="保留这张", style="Keep.TButton", command=lambda x=photo: keep(x)
            ).pack(side="left")
            ttk.Button(controls, text="单张复核", command=lambda x=photo: review(x)).pack(side="right")
            canvas = tk.Canvas(frame, bg=ui.CANVAS, bd=0, highlightthickness=0, width=1, height=1)
            canvas.pack(fill="both", expand=True)

            def draw(ev, image=im, view=canvas):
                box = (max(1, ev.width), max(1, ev.height))
                view.preview = ImageTk.PhotoImage(ImageOps.contain(image, box), master=view)
                view.delete("all")
                view.create_image(box[0] // 2, box[1] // 2, image=view.preview)

            canvas.bind("<Configure>", draw)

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
        if self.search_job:
            self.after_cancel(self.search_job)
        if self.initial_job:
            self.after_cancel(self.initial_job)
        self.ui.thumb.close()
        self.remember()
        self.preview_pool.shutdown(wait=False, cancel_futures=True)
        if self.catalog:
            self.catalog.close()
        self.destroy()
