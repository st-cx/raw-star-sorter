from dataclasses import replace
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from culling_workflow import metadata
from delivery import stars_range, plan
from settings import PROFILES
import ui_theme as u


def dialog(app, title, width):
    w = tk.Toplevel(app)
    w.withdraw()
    w.title(title)
    w.configure(bg=u.BG)
    w.transient(app)
    panel = ttk.Frame(w, padding=(22, 16))
    panel.pack(fill="both", expand=True)
    panel.columnconfigure(0, weight=1)

    def show():
        if not w.winfo_exists():
            return
        w.update_idletasks()
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        ww = min(max(width, w.winfo_reqwidth()), sw - 28)
        wh = min(w.winfo_reqheight(), sh - 70)
        x = max(8, min(sw - ww - 8, app.winfo_rootx() + (app.winfo_width() - ww) // 2))
        y = max(8, min(sh - wh - 48, app.winfo_rooty() + (app.winfo_height() - wh) // 2))
        w.minsize(ww, wh)
        w.maxsize(sw - 16, sh - 55)
        w.geometry(f"+{x}+{y}")
        w.deiconify()
        w.grab_set()

    w.after_idle(show)
    w.bind("<Escape>", lambda _: w.destroy())
    return w, panel


def field(panel, row, title, widget):
    u.label(panel, title, color=u.MUTED).grid(row=row, column=0, sticky="w", padx=(0, 17), pady=5)
    widget.grid(row=row, column=1, sticky="ew", pady=5)
    return widget


def settings_dialog(app):
    w, p = dialog(app, "初筛流程", 548)
    s = app.settings
    u.label(p, "初筛流程", size=23, bold=True).grid(row=0, column=0, sticky="w", pady=(0, 12))
    notebook = ttk.Notebook(p)
    notebook.grid(row=1, column=0, sticky="nsew")
    flow = ttk.Frame(notebook, padding=(12, 10))
    advanced = ttk.Frame(notebook, padding=(12, 10))
    notebook.add(flow, text="分析项目")
    notebook.add(advanced, text="文件与扩展")
    flow.columnconfigure(1, weight=1)
    advanced.columnconfigure(1, weight=1)
    profile = tk.StringVar(w, value=s.profile)
    selector = field(
        flow,
        0,
        "流程预设",
        ttk.Combobox(flow, values=tuple(PROFILES), textvariable=profile, state="readonly"),
    )
    modules = {}
    switches = ttk.Frame(flow)
    switches.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(5, 10))
    for i, (key, title) in enumerate(
        (
            ("sharpness", "全图清晰度"),
            ("focus", "主体与对焦区"),
            ("exposure", "极端曝光"),
            ("subject", "检测主体类型"),
            ("center", "主体居中"),
            ("birds", "识别鸟种"),
        )
    ):
        modules[key] = tk.BooleanVar(w, value=getattr(s, key))
        ttk.Checkbutton(
            switches, text=title, variable=modules[key], command=lambda: profile.set("自定义")
        ).grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 24), pady=3)

    def preset(_):
        for name, value in PROFILES[profile.get()].items():
            modules[name].set(value)

    selector.bind("<<ComboboxSelected>>", preset)
    numbers = {}
    for row, (key, title, lo, hi, step) in enumerate(
        (
            ("blur_limit", "模糊阈值（越高越严格）", 2, 200, 2),
            ("center_radius", "居中半径（相对画幅）", 0.03, 0.5, 0.01),
            ("species_min", "种类最低分", 0.05, 0.99, 0.01),
        ),
        2,
    ):
        numbers[key] = tk.StringVar(w, value=str(getattr(s, key)))
        field(
            flow,
            row,
            title,
            ttk.Spinbox(flow, textvariable=numbers[key], from_=lo, to=hi, increment=step, width=9),
        )
    u.label(flow, "鸟种模型供个人等非商业用途。", size=12, color=u.DIM).grid(
        row=5, column=0, columnspan=2, sticky="w", pady=(8, 0)
    )
    recursive = tk.BooleanVar(w, value=s.recursive)
    gpu = tk.BooleanVar(w, value=s.gpu)
    ttk.Checkbutton(advanced, text="扫描子目录", variable=recursive).grid(
        row=0, column=0, columnspan=2, sticky="w", pady=6
    )
    ttk.Checkbutton(advanced, text="使用 DirectML 图形处理器", variable=gpu).grid(
        row=1, column=0, columnspan=2, sticky="w", pady=6
    )
    raw = tk.StringVar(w, value=s.extra_raw)
    field(advanced, 2, "其他 RAW 后缀", ttk.Entry(advanced, textvariable=raw))

    def file_field(row, title, current, desc, pattern):
        var = tk.StringVar(w, value=current)
        frame = ttk.Frame(advanced)
        ttk.Entry(frame, textvariable=var, width=22).pack(side="left", fill="x", expand=True)

        def browse():
            value = filedialog.askopenfilename(parent=w, title=title, filetypes=[(desc, pattern)])
            if value:
                var.set(value)

        ttk.Button(frame, text="浏览", command=browse).pack(side="left", padx=(4, 0))
        field(advanced, row, title, frame)
        return var

    editor = file_field(3, "外部图像编辑器", s.editor, "Windows 程序", "*.exe")
    classifier = file_field(4, "额外分类器", s.classifier, "ONNX 模型配置", "*.json")
    error = u.label(p, color=u.RED, wraplength=480)
    error.grid(row=2, column=0, sticky="w")
    actions = ttk.Frame(p)
    actions.grid(row=3, column=0, sticky="ew", pady=(12, 0))

    def save(start=False):
        try:
            t, c, b = (float(numbers[k].get()) for k in ("blur_limit", "center_radius", "species_min"))
            if not (2 <= t <= 200 and 0.03 <= c <= 0.5 and 0.05 <= b <= 0.99):
                raise ValueError
        except ValueError:
            notebook.select(flow)
            error.configure(text="模糊阈值可填 2–200，居中半径 0.03–0.5，种类最低分 0.05–0.99。")
            return
        if start and not any(v.get() for v in modules.values()) and not classifier.get().strip():
            notebook.select(flow)
            error.configure(text="选择至少一个分析项目后即可开始。")
            return
        rescan = s.recursive != recursive.get() or s.extra_raw != raw.get()
        for key, var in modules.items():
            setattr(s, key, var.get())
        s.profile, s.blur_limit, s.center_radius, s.species_min = profile.get(), t, c, b
        s.gpu, s.recursive, s.extra_raw, s.editor = (
            gpu.get(),
            recursive.get(),
            raw.get(),
            editor.get().strip(),
        )
        s.classifier = classifier.get().strip()
        s.save()
        w.destroy()
        app.changed_settings(rescan, start)

    ttk.Button(actions, text="取消", command=w.destroy, style="Ghost.TButton").pack(side="left")
    if app.album:
        ttk.Button(actions, text="保存并开始初筛", style="Accent.TButton", command=lambda: save(True)).pack(
            side="right"
        )
    ttk.Button(
        actions, text="保存流程", style="TButton" if app.album else "Accent.TButton", command=save
    ).pack(side="right", padx=5)
    return w


def delivery_dialog(app):
    w, outer = dialog(app, "导出与归类", 650)
    root = app.album
    title = u.label(outer, "导出与归类", size=23, bold=True)
    title.pack(anchor="w")
    scope_names = ("当前筛选结果", "已保留照片", "当前选中照片", "已有星级文件夹中的文件")
    default = (
        "已保留照片"
        if app.filter.get() == "全部照片"
        and not app.search.get().strip()
        and any(p.pick == "保留" for p in app.photos)
        else "当前筛选结果"
    )
    form = ttk.Frame(outer)
    form.pack(fill="both", expand=True, pady=(8, 0))
    form.columnconfigure(1, weight=1)
    review = ttk.Frame(outer)
    error = tk.StringVar(w)

    def choice(row, label, values, value=None):
        var = tk.StringVar(w, value=value or values[0])
        widget = ttk.Combobox(form, textvariable=var, values=values, state="readonly")
        caption = u.label(form, label, color=u.MUTED)
        caption.grid(row=row, column=0, sticky="w", padx=(0, 16), pady=4)
        widget.grid(row=row, column=1, sticky="ew", pady=4)
        return var, widget, caption

    scope, scope_box, _ = choice(0, "照片范围", scope_names, default)
    action, _, _ = choice(1, "处理方式", ("复制", "移动", "就地按星级移动"))
    layout, layout_box, layout_caption = choice(
        2, "目录布局", ("全部放一起", "按星级", "按主体", "按种类", "按人工标记")
    )
    formats = ("原文件及已有 XMP", "仅 RAW 和 XMP", "仅 JPG", "处理后 JPEG")
    fmt, format_box, format_caption = choice(3, "交付内容", formats)
    star = tk.StringVar(w)
    pairs = tk.BooleanVar(w)
    filters = ttk.Frame(form)
    field(form, 4, "星级范围", filters)
    ttk.Entry(filters, textvariable=star, width=8).pack(side="left")
    u.label(filters, "如 1-5 或 4,5", size=12, color=u.DIM).pack(side="left", padx=6)
    ttk.Checkbutton(filters, text="仅同名 JPG + RAW", variable=pairs).pack(side="left", padx=4)
    edge = tk.StringVar(w, value="2560")
    contrast = tk.BooleanVar(w)
    jpeg = ttk.Frame(form)
    jpeg.grid(row=5, column=0, columnspan=2, sticky="ew", pady=4)
    u.label(jpeg, "JPEG 长边（像素）", color=u.MUTED).pack(side="left")
    ttk.Entry(jpeg, textvariable=edge, width=8).pack(side="left", padx=8)
    ttk.Checkbutton(jpeg, text="自动对比度", variable=contrast).pack(side="left")
    destination = ttk.Frame(form)
    destination.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(6, 0))
    destination.columnconfigure(1, weight=1)
    parent = tk.StringVar(w, value=str(root.parent))
    folder = tk.StringVar(w, value=root.name + "-精选")
    browse_row = ttk.Frame(destination)
    ttk.Entry(browse_row, textvariable=parent).pack(side="left", fill="x", expand=True)

    def choose_dir():
        value = filedialog.askdirectory(
            parent=w, title="选择存放交付文件夹的位置", initialdir=parent.get(), mustexist=True
        )
        if value:
            parent.set(value)

    ttk.Button(browse_row, text="选择", command=choose_dir).pack(side="left", padx=(5, 0))
    field(destination, 0, "存放位置", browse_row)
    field(destination, 1, "新文件夹名", ttk.Entry(destination, textvariable=folder))
    note = u.label(form, color=u.MUTED, size=12, wraplength=571, justify="left")
    note.grid(row=7, column=0, columnspan=2, sticky="w", pady=(8, 2))
    u.label(form, textvariable=error, color=u.RED, wraplength=570).grid(
        row=8, column=0, columnspan=2, sticky="w"
    )
    actions = ttk.Frame(form)
    actions.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(8, 0))

    def dismiss():
        app.pending.pop("export", None)
        app.hold_queue = False
        w.destroy()

    w.protocol("WM_DELETE_WINDOW", dismiss)
    w.bind("<Escape>", lambda _: dismiss())
    ttk.Button(actions, text="取消", command=dismiss, style="Ghost.TButton").pack(side="left")

    def update(*_):
        sort = action.get() == "就地按星级移动"
        scope_box.configure(values=scope_names[:3] if sort else scope_names)
        if sort and scope.get() == scope_names[3]:
            scope.set(scope_names[0])
        format_box.configure(values=formats[:-1] if action.get() == "移动" else formats)
        if action.get() == "移动" and fmt.get() == formats[-1]:
            fmt.set(formats[0])
        for wid in (layout_box, layout_caption, format_box, format_caption, destination):
            if sort:
                wid.grid_remove()
            else:
                wid.grid()
        if not sort and fmt.get() == formats[-1]:
            jpeg.grid()
        else:
            jpeg.grid_remove()
        if (pairs.get() or scope.get() == scope_names[3]) and not star.get():
            star.set("1-5")
        if sort:
            note.configure(
                text="按已有星级整理到当前批次的 0–5 目录。配对 JPG 留在原位，已有 XMP 随原片移动。"
            )
        elif action.get() == "移动":
            note.configure(text="确认清单后，原文件会移入新目录。")
        else:
            note.configure(text="确认清单后，将副本写入新目录。")
        error.set("")

    for var in (scope, action, fmt, pairs):
        var.trace_add("write", update)
    update()

    def display_form():
        if not w.winfo_exists():
            return
        app.hold_queue = False
        review.pack_forget()
        for child in review.winfo_children():
            child.destroy()
        title.configure(text="导出与归类")
        form.pack(fill="both", expand=True, pady=(8, 0))

    def failure(exc):
        if w.winfo_exists():
            display_form()
            error.set(str(exc))

    def prepare():
        name, act, arr, format_name = scope.get(), action.get(), layout.get(), fmt.get()
        sort = act == "就地按星级移动"
        physical = root if name == scope_names[3] else None
        try:
            wanted = stars_range(star.get())
            if physical and not wanted:
                wanted = set(range(1, 6))
            maxedge = int(edge.get()) if not sort and format_name == formats[-1] else 0
            if not 0 <= maxedge <= 32000:
                raise ValueError("JPEG 长边可填 0–32000。")
            if sort:
                dest = None
                arr = "按星级"
                format_name = formats[0]
            else:
                leaf = folder.get().strip()
                if not parent.get().strip() or not Path(parent.get()).is_dir():
                    raise ValueError("请选择已有的存放位置。")
                if (
                    not leaf
                    or Path(leaf).name != leaf
                    or leaf in (".", "..")
                    or any(c in leaf for c in '<>:"/\\|?*')
                    or leaf.endswith((".", " "))
                ):
                    raise ValueError("请填写有效的新文件夹名。")
                dest = (Path(parent.get()) / leaf).absolute()
        except (ValueError, OSError) as exc:
            error.set(str(exc))
            return
        selected = {
            "已保留照片": [p for p in app.photos if p.pick == "保留"],
            "当前选中照片": [app.current] if app.current else [],
        }.get(name, list(app.photos))
        paired, enhance = pairs.get(), contrast.get()
        filter_name, query = app.filter.get(), app.search.get().strip().casefold()

        def calculate():
            photos = [replace(p) for p in selected]
            if wanted or sort or arr == "按星级" or filter_name == "有星级":
                metadata(photos, app.catalog, app.cancel, app.emit)
            if name == "当前筛选结果":
                photos = app.filtered(photos, filter_name, query)
            items = plan(root, photos, arr, format_name, act, dest, wanted, paired, physical)
            if not items:
                raise ValueError("此范围没有符合条件的文件。请调整照片范围或星级。")
            return items

        def confirm(items):
            if not w.winfo_exists():
                return
            app.hold_queue = True
            for child in review.winfo_children():
                child.destroy()
            title.configure(text="核对文件清单")
            count = len({i.photo.key for i in items})
            u.label(review, f"{act}   ·   {count:,} 组照片   /   {len(items):,} 个文件", bold=True).pack(
                anchor="w", pady=(0, 4)
            )
            u.label(review, "目标   " + str(dest or root), color=u.MUTED, size=12, wraplength=570).pack(
                anchor="w", pady=(0, 8)
            )
            table = ttk.Treeview(review, columns=("source", "target"), show="headings", height=6)
            table.heading("source", text="当前位置")
            table.heading("target", text="交付位置")
            for col in ("source", "target"):
                table.column(col, width=220, minwidth=90, stretch=True)
            table.pack(fill="both", expand=True)
            page = 0
            size = 6
            pages = (len(items) + size - 1) // size
            nav = ttk.Frame(review)
            nav.pack(fill="x", pady=5)
            pos = u.label(nav, color=u.DIM, size=12)

            def show(n):
                nonlocal page
                page = max(0, min(pages - 1, n))
                table.delete(*table.get_children())
                for item in items[page * size : (page + 1) * size]:
                    table.insert("", "end", values=(str(item.source.relative_to(root)), str(item.relative)))
                pos.configure(text=f"清单  {page + 1} / {pages} 页")
                prev.state(["disabled"] if page == 0 else ["!disabled"])
                nxt.state(["disabled"] if page + 1 == pages else ["!disabled"])

            prev = ttk.Button(nav, text="上一页", command=lambda: show(page - 1), style="Ghost.TButton")
            nxt = ttk.Button(nav, text="下一页", command=lambda: show(page + 1), style="Ghost.TButton")
            pos.pack(side="left")
            nxt.pack(side="right")
            prev.pack(side="right")
            show(0)
            bar = ttk.Frame(review)
            bar.pack(fill="x", pady=(8, 0))
            ttk.Button(bar, text="返回调整", command=display_form).pack(side="left")

            def commit():
                app.hold_queue = False
                w.destroy()
                app.deliver(items, dest, act, format_name, maxedge, enhance)

            ttk.Button(
                bar, text="确认" + ("移动" if sort else act), style="Accent.TButton", command=commit
            ).pack(side="right")

        def start():
            if w.winfo_exists():
                app.tell("正在核对交付清单…")
                app.worker(calculate, confirm, cancellable=False, on_error=failure)

        form.pack_forget()
        review.pack(fill="both", expand=True, pady=(12, 0))
        u.label(review, "正在准备清单", size=17, bold=True).pack(anchor="w")
        u.label(
            review,
            "后台任务结束后会显示可核对的文件。" if app.busy else "正在核对照片范围与目标路径。",
            color=u.MUTED,
        ).pack(anchor="w", pady=8)
        ttk.Button(review, text="取消交付", command=dismiss).pack(anchor="w")
        if app.busy:
            app.pending["export"] = start
        else:
            start()

    ttk.Button(actions, text="预览清单", command=prepare, style="Accent.TButton").pack(side="right")
    return w
