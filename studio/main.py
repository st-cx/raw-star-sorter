"""Interactive desktop and unattended catalog analysis share the same workflow."""

import argparse
import json
import multiprocessing
from pathlib import Path
import sys
import threading
import traceback

from catalog import Catalog, scan
from settings import EXIF, HOME, LEGACY, MODELS, PROFILES, STATE, Settings
from culling_workflow import metadata, run_analysis, write_report


def main(argv=None):
    parser = argparse.ArgumentParser(description="本地 RAW 选片工作台")
    parser.add_argument("folder", nargs="?", type=Path)
    parser.add_argument("--analyze", action="store_true", help="后台分析并保存目录结果")
    parser.add_argument("--profile", choices=tuple(PROFILES))
    parser.add_argument("--csv", type=Path, help="保存到新的 CSV 文件")
    parser.add_argument("--diagnostics", type=Path, help="核验本机安装并将结果保存为 JSON")
    args = parser.parse_args(argv)
    if args.diagnostics:
        from window import Studio
        import rawpy

        app = Studio()
        app.withdraw()
        app.update_idletasks()
        from vision import Models

        m = Models()
        result = {
            "gui": app.title(),
            "libraw": rawpy.libraw_version,
            "exiftool": EXIF.is_file(),
            "legacy": (LEGACY / "start.ps1").is_file(),
            "transfer": (HOME / "studio-transfer.ps1").is_file(),
            "subject": m.session("subject").get_inputs()[0].shape,
            "birds": m.session("birds").get_outputs()[0].shape,
            "labels": len(json.loads((MODELS / "birds.json").read_text(encoding="utf-8"))),
        }
        app.close()
        with args.diagnostics.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
        return
    if args.analyze or args.csv:
        if not args.folder:
            parser.error("批处理需要照片目录。")
        root = args.folder.resolve(strict=True)
        opts = Settings.load()
        if args.profile:
            opts.preset(args.profile)
        stop = threading.Event()

        def emit(kind, value):
            if sys.stdout:
                print(value[0], flush=True)

        photos, issues = scan(root, opts)
        catalog = Catalog(root)
        try:
            catalog.load(photos)
            metadata(photos, catalog, stop, emit)
            if args.analyze:
                run_analysis(photos, catalog, opts, stop, emit)
            if args.csv:
                write_report(args.csv, photos)
            if issues and sys.stderr:
                print("\n".join(issues[:10]), file=sys.stderr)
        finally:
            catalog.close()
        return
    from window import Studio

    app = Studio(args.folder)
    app.mainloop()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    try:
        main()
    except Exception as error:
        STATE.mkdir(parents=True, exist_ok=True)
        (STATE / "last-error.log").write_text(traceback.format_exc(), encoding="utf-8")
        if sys.stderr:
            traceback.print_exc()
        elif not any(arg in sys.argv for arg in ("--analyze", "--csv", "--diagnostics")):
            from tkinter import messagebox

            messagebox.showerror("选片工作台", f"{error}\n\n诊断记录在 {STATE}")
        raise SystemExit(1)
