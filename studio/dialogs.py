import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from delivery import stars_range, plan
from culling_workflow import metadata
from settings import PROFILES


def make_dialog(app, title):
    win = tk.Toplevel(app)
    win.title(title)
    win.transient(app)
    win.resizable(True, True)
    win.grab_set()
    panel = ttk.Frame(win, padding=18)
    panel.pack(fill="both", expand=True)
    panel.columnconfigure(1, weight=1)
    win.bind("<Escape>", lambda e: win.destroy())
    return win, panel


def settings_dialog(app):
    win, p = make_dialog(app, "调整初筛流程")
    s = app.settings
    profile = tk.StringVar(value=s.profile)
    ttk.Label(p, text="流程预设").grid(row=0, column=0, sticky="w")
    box = ttk.Combobox(p, values=tuple(PROFILES), textvariable=profile, state="readonly", width=28)
    box.grid(row=0, column=1, sticky="ew", pady=4)
    modules = {}
    for n, (key, label) in enumerate(
        [
            ("sharpness", "全图清晰度／疑似糊片"),
            ("focus", "主体与对焦区清晰度"),
            ("exposure", "严重过曝或欠曝"),
            ("subject", "主体类型与检测框"),
            ("center", "主体是否居中"),
            ("birds", "鸟种前三候选（个人非商业模型）"),
        ]
    ):
        modules[key] = tk.BooleanVar(value=getattr(s, key))
        ttk.Checkbutton(p, text=label, variable=modules[key], command=lambda: profile.set("自定义")).grid(
            row=1 + n // 2, column=n % 2, sticky="w", padx=(0, 12), pady=3
        )

    def preset(ev):
        for k, v in PROFILES[profile.get()].items():
            modules[k].set(v)

    box.bind("<<ComboboxSelected>>", preset)
    vals = {}
    for n, (key, title, low, high, step) in enumerate(
        [
            ("blur_limit", "模糊阈值（越高越严格）", 2, 200, 2),
            ("center_radius", "居中半径（相对画幅）", 0.03, 0.5, 0.01),
            ("species_min", "鸟种候选最低分", 0.05, 0.99, 0.01),
        ]
    ):
        ttk.Label(p, text=title).grid(row=5 + n, column=0, sticky="w", pady=4)
        vals[key] = tk.StringVar(value=str(getattr(s, key)))
        ttk.Spinbox(p, textvariable=vals[key], from_=low, to=high, increment=step, width=10).grid(
            row=5 + n, column=1, sticky="w"
        )
    gpu = tk.BooleanVar(value=s.gpu)
    recursive = tk.BooleanVar(value=s.recursive)
    ttk.Checkbutton(p, text="使用 DirectML 图形处理器", variable=gpu).grid(row=8, column=0, sticky="w")
    ttk.Checkbutton(p, text="扫描子目录", variable=recursive).grid(row=8, column=1, sticky="w")
    extra = tk.StringVar(value=s.extra_raw)
    ttk.Label(p, text="其他 RAW 后缀（空格分隔）").grid(row=9, column=0, sticky="w", pady=5)
    ttk.Entry(p, textvariable=extra).grid(row=9, column=1, sticky="ew")
    editor = tk.StringVar(value=s.editor)
    ttk.Label(p, text="外部图像编辑器").grid(row=10, column=0, sticky="w")
    ed = ttk.Frame(p)
    ed.grid(row=10, column=1, sticky="ew")
    ttk.Entry(ed, textvariable=editor, width=30).pack(side="left", fill="x", expand=True)

    def browse():
        name = filedialog.askopenfilename(parent=win, filetypes=[("Windows 程序", "*.exe")])
        if name:
            editor.set(name)

    ttk.Button(ed, text="浏览", command=browse).pack(side="left")
    custom = tk.StringVar(value=s.classifier)
    ttk.Label(p, text="额外分类器（ONNX 配置）").grid(row=11, column=0, sticky="w")
    extra_model = ttk.Frame(p)
    extra_model.grid(row=11, column=1, sticky="ew", pady=4)
    ttk.Entry(extra_model, textvariable=custom, width=30).pack(side="left", fill="x", expand=True)

    def choose_model():
        name = filedialog.askopenfilename(parent=win, filetypes=[("分类器配置", "*.json")])
        if name:
            custom.set(name)

    ttk.Button(extra_model, text="浏览", command=choose_model).pack(side="left")

    def save():
        try:
            t, c, b = [float(vals[k].get()) for k in ("blur_limit", "center_radius", "species_min")]
            if not (2 <= t <= 200 and 0.03 <= c <= 0.5 and 0.05 <= b <= 0.99):
                raise ValueError
        except ValueError:
            messagebox.showerror(
                "参数", "模糊阈值为 2–200，居中半径为 0.03–0.5，鸟种最低分为 0.05–0.99。", parent=win
            )
            return
        must_scan = s.recursive != recursive.get() or s.extra_raw != extra.get()
        for k, var in modules.items():
            setattr(s, k, var.get())
        s.profile, s.blur_limit, s.center_radius, s.species_min = profile.get(), t, c, b
        s.gpu, s.recursive, s.extra_raw, s.editor = gpu.get(), recursive.get(), extra.get(), editor.get()
        s.classifier = custom.get().strip()
        s.save()
        win.destroy()
        app.changed_settings(must_scan)

    ttk.Button(p, text="保存流程", command=save, style="Accent.TButton").grid(
        row=12, column=1, sticky="e", pady=(14, 0)
    )


def delivery_dialog(app):
    win, p = make_dialog(app, "导出与归类")
    options = {}

    def choice(row, key, label, values):
        ttk.Label(p, text=label).grid(row=row, column=0, sticky="w", pady=5, padx=(0, 16))
        var = tk.StringVar(value=values[0])
        opts = ttk.Combobox(p, textvariable=var, values=values, state="readonly", width=31)
        opts.grid(row=row, column=1, sticky="ew", pady=3)
        options[key] = var
        return opts

    choice(0, "scope", "照片范围", ["当前筛选结果", "已保留照片", "当前选中照片", "已有星级文件夹中的文件"])
    choice(1, "action", "处理方式", ["复制", "移动", "就地按星级移动"])
    choice(2, "layout", "目录布局", ["全部放一起", "按星级", "按主体", "按种类", "按人工标记"])
    choice(3, "format", "交付内容", ["原文件及已有 XMP", "仅 RAW 和 XMP", "仅 JPG", "处理后 JPEG"])
    pairs = tk.BooleanVar()
    ttk.Checkbutton(p, text="只选同名 JPG + RAW 配对", variable=pairs).grid(
        row=4, column=0, columnspan=2, sticky="w"
    )
    star = tk.StringVar()
    ttk.Label(p, text="只选星级（如 1-5 或 4,5）").grid(row=5, column=0, sticky="w")
    ttk.Entry(p, textvariable=star, width=15).grid(row=5, column=1, sticky="w")

    def paired_default(*args):
        if pairs.get() and not star.get():
            star.set("1-5")

    pairs.trace_add("write", paired_default)
    edge = tk.StringVar(value="2560")
    contrast = tk.BooleanVar()
    ttk.Label(p, text="JPEG 长边（0 为原尺寸）").grid(row=6, column=0, sticky="w", pady=5)
    opts = ttk.Frame(p)
    opts.grid(row=6, column=1, sticky="w")
    ttk.Entry(opts, textvariable=edge, width=8).pack(side="left")
    ttk.Checkbutton(opts, text="自动对比度", variable=contrast).pack(side="left", padx=6)
    destination = tk.StringVar()
    ttk.Label(p, text="交付到新文件夹").grid(row=7, column=0, sticky="w")
    target = ttk.Frame(p)
    target.grid(row=7, column=1, sticky="ew")
    ttk.Entry(target, textvariable=destination, width=32).pack(side="left", expand=True, fill="x")

    def choose():
        name = filedialog.asksaveasfilename(
            parent=win,
            title="给新交付文件夹命名",
            initialdir=str(app.album.parent),
            initialfile=app.album.name + "-精选",
            confirmoverwrite=False,
        )
        if name:
            destination.set(name)

    ttk.Button(target, text="选择", command=choose).pack(side="left")

    def prepare():
        from pathlib import Path

        try:
            if app.busy and not app.loading:
                raise ValueError("后台任务正在运行，完成后再预览清单。")
            scope, action, layout, fmt = (options[k].get() for k in ("scope", "action", "layout", "format"))
            selected = {
                "当前筛选结果": app.photos,
                "已保留照片": [x for x in app.photos if x.pick == "保留"],
                "当前选中照片": [app.current] if app.current else [],
                "已有星级文件夹中的文件": app.photos,
            }[scope]
            wanted = stars_range(star.get())
            maxedge = int(edge.get()) if fmt == "处理后 JPEG" else 0
            if maxedge < 0 or maxedge > 32000:
                raise ValueError("JPEG 长边可填 0–32000。")
            dest = Path(destination.get()).absolute() if destination.get() else None
            folder_mode = scope == "已有星级文件夹中的文件"
            if folder_mode and not wanted:
                wanted = set(range(1, 6))
            if folder_mode and action == "就地按星级移动":
                raise ValueError("已有星级目录中的文件可选择复制或移动交付。")
            if action != "就地按星级移动" and not dest:
                raise ValueError("请选择新的交付目录。")
        except (ValueError, OSError) as e:
            messagebox.showerror("交付预览", str(e), parent=win)
            return
        from dataclasses import replace

        selected = list(selected)
        filter_name, query = app.filter.get(), app.search.get().strip().casefold()
        root, paired, enhance = app.album, pairs.get(), contrast.get()

        def calculate():
            photos = [replace(p) for p in selected]
            if wanted or action == "就地按星级移动" or layout == "按星级" or filter_name == "有星级":
                metadata(photos, app.catalog, app.cancel, app.emit)
            if scope == "当前筛选结果":
                photos = app.filtered(photos, filter_name, query)
            items = plan(
                root, photos, layout, fmt, action, dest, wanted, paired, root if folder_mode else None
            )
            if not items:
                raise ValueError("此范围没有符合条件的文件。")
            return items

        def confirm(items):
            summary = f"{action} {len(items)} 个文件，共 {len({r.photo.key for r in items})} 组。\n目标   {root if action == '就地按星级移动' else dest}\n\n"
            summary += "\n".join(f"{i.source.name}  →  {i.relative}" for i in items[:8])
            if action == "移动":
                summary += "\n\n确认后原文件移至交付目录。"
            if action == "就地按星级移动":
                summary += "\n\n配对 JPG 留在原处。可从工具菜单撤销星级移动。"
            if messagebox.askyesno("核对交付计划", summary, parent=app):
                app.deliver(items, dest, action, fmt, maxedge, enhance)
            else:
                app.tell("已取消交付。")

        def start_plan():
            app.tell("正在核对交付清单…")
            app.worker(calculate, confirm, cancellable=False)

        win.destroy()
        if app.loading:
            app.after_metadata = start_plan
            app.tell("已安排交付预览，当前批次评级读完后会显示核对清单。")
        else:
            start_plan()

    ttk.Button(p, text="预览清单", style="Accent.TButton", command=prepare).grid(
        row=8, column=1, sticky="e", pady=(16, 0)
    )
