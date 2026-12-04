"""Exercise the desktop entry points against a temporary photo album."""

import hashlib
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from tkinter import Toplevel, ttk
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
from window import Studio
from dialogs import delivery_dialog


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def button(widget, text):
    return next(
        child
        for child in descendants(widget)
        if isinstance(child, ttk.Button) and child.cget("text") == text
    )


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.album = self.base / "第一批"
        self.album.mkdir()
        for name, color in (("A", "green"), ("B", "navy"), ("C", "black")):
            Image.new("RGB", (680, 460), color).save(self.album / (name + ".jpg"))
        for target in ("settings.STATE", "catalog.STATE"):
            m = patch(target, self.base / "state")
            m.start()
            self.addCleanup(m.stop)
        self.errors = []
        m = patch("window.messagebox.showerror", side_effect=lambda *a, **k: self.errors.append(a))
        m.start()
        self.addCleanup(m.stop)
        self.app = Studio()
        if os.environ.get("RAW_STAR_TEST_MAPPED"):
            self.app.geometry("1120x700+24+24")
        else:
            self.app.withdraw()
        self.app.report_callback_exception = lambda typ, err, tb: self.errors.append(str(err))
        self.app.settings.preset("快速质检")
        self.app.open(self.album)
        self.wait(lambda: not self.app.busy)

    def tearDown(self):
        if self.app.busy:
            self.app.cancel.set()
            self.wait(lambda: not self.app.busy)
        self.app.close()
        self.assertEqual(self.errors, [])

    def wait(self, test, seconds=30):
        end = time.monotonic() + seconds
        while not test():
            self.app.update()
            if self.errors:
                self.fail(str(self.errors))
            if time.monotonic() > end:
                self.fail(self.app.status.cget("text"))
            time.sleep(0.008)
        self.app.update_idletasks()

    def test_review_undo_filter_and_resume(self):
        a = self.app
        one, two, three = a.photos
        with patch.object(a, "analyze") as run:
            a.quick_filter("未复核")
            a.mark("stars", 4)
            a.mark("pick", "保留", True)
            self.assertIs(a.current, two)
            a.mark("pick", "淘汰", True)
            self.assertIs(a.current, three)
            a.undo_mark()
            self.assertIs(a.current, two)
            self.assertEqual((one.rating, one.pick, two.pick), (4, "保留", ""))
            a.quick_filter("全部照片")
            run.assert_not_called()
        a.set_mode("grid")
        a.select_key(three.key)
        a.set_mode("review")
        self.wait(lambda: a.viewer.image_data is not None)
        a.open(self.album)
        self.wait(lambda: not a.busy)
        self.assertEqual(a.current.key, three.key)
        self.assertEqual(a.photos[0].pick, "保留")
        self.assertFalse(a.history)

    def test_ai_filter_keeps_saved_recipe_and_opens_empty_search(self):
        a = self.app
        a.settings.sharpness = False
        with patch.object(a, "analyze") as run:
            a.quick_filter("疑似糊片")
            run.assert_called_once()
            self.assertTrue(run.call_args.args[0].sharpness)
            self.assertFalse(a.settings.sharpness)
        a.search.set("absent-name")
        self.wait(lambda: a.search_job is None)
        self.assertFalse(a.visible)
        a.reset_view()
        self.assertEqual(len(a.visible), 3)

    def test_switch_batch_while_reading_does_not_leak_filter_or_old_marks(self):
        a = self.app
        other = self.base / "第二批"
        other.mkdir()
        Image.new("RGB", (400, 300), "gray").save(other / "D.JPG")
        started = threading.Event()
        go = threading.Event()

        def blocked(*args):
            if not started.is_set():
                started.set()
                if not go.wait(8):
                    raise RuntimeError("test timeout")

        with patch("window.metadata", side_effect=blocked):
            a.open(self.album)
            self.wait(lambda: started.is_set() and len(a.photos) == 3)
            a.mark("pick", "保留")
            a.quick_filter("已保留")
            a.open(other)
            go.set()
            self.wait(lambda: not a.busy and a.album == other)
        self.assertEqual(
            (a.filter.get(), a.search.get(), a.current.primary.name), ("全部照片", "", "D.JPG")
        )
        self.assertEqual(a.current.pick, "")

    def test_compare_neighbour_includes_both_photos_and_can_keep_the_second(self):
        a = self.app
        first, second = a.photos[:2]
        a.select_key(first.key)
        a.compare()
        self.wait(lambda: any(isinstance(w, Toplevel) for w in a.winfo_children()))
        win = next(w for w in a.winfo_children() if isinstance(w, Toplevel))
        self.assertEqual(win.title(), "邻片对比")
        buttons = [w for w in descendants(win) if isinstance(w, ttk.Button) and w.cget("text") == "保留这张"]
        self.assertEqual(len(buttons), 2)
        buttons[1].invoke()
        self.assertEqual((first.pick, second.pick), ("", "保留"))
        a.undo_mark()
        self.assertIs(a.current, second)
        self.assertEqual(second.pick, "")

    def test_delivery_preview_back_copy_and_original_bytes(self):
        a = self.app
        before = {p.name: hashlib.sha256(p.read_bytes()).digest() for p in self.album.iterdir()}
        a.mark("pick", "保留")
        w = delivery_dialog(a)
        a.update()
        boxes = [child for child in descendants(w) if isinstance(child, ttk.Combobox)]
        scope, action, layout, fmt = boxes
        self.assertEqual(scope.get(), "已保留照片")
        action.set("就地按星级移动")
        a.update()
        self.assertFalse(layout.winfo_manager())
        self.assertFalse(fmt.winfo_manager())
        action.set("移动")
        a.update()
        self.assertNotIn("处理后 JPEG", fmt.cget("values"))
        action.set("复制")
        fmt.set("处理后 JPEG")
        a.update()
        button(w, "预览清单").invoke()
        self.wait(lambda: a.hold_queue)
        self.assertFalse((self.base / "第一批-精选").exists())
        button(w, "返回调整").invoke()
        self.assertEqual(fmt.get(), "处理后 JPEG")
        layout.set("按人工标记")
        button(w, "预览清单").invoke()
        self.wait(lambda: a.hold_queue)
        table = next(child for child in descendants(w) if isinstance(child, ttk.Treeview))
        self.assertEqual(len(table.get_children()), 1)
        button(w, "确认复制").invoke()
        self.wait(lambda: not a.busy)
        self.assertTrue((self.base / "第一批-精选/保留/A.jpg").is_file())
        self.assertEqual(
            before, {p.name: hashlib.sha256(p.read_bytes()).digest() for p in self.album.iterdir()}
        )

    def test_queued_analysis_then_export_stays_serial_and_cancel_leaves_folder(self):
        a = self.app
        gate = threading.Event()

        def delayed(photos, catalog, cancel, emit):
            if not gate.wait(8):
                raise RuntimeError("test timeout")

        with patch("window.metadata", side_effect=delayed):
            a.open(self.album)
            self.wait(lambda: len(a.photos) == 3 and a.loading)
            a.analyze()
            w = delivery_dialog(a)
            a.update()
            button(w, "预览清单").invoke()
            self.assertEqual(list(a.pending), ["analysis", "export"])
            gate.set()
            self.wait(lambda: a.hold_queue and not a.busy)
        self.assertTrue(all(p.result for p in a.photos))
        button(w, "返回调整").invoke()
        button(w, "取消").invoke()
        self.assertFalse(a.hold_queue)
        self.assertFalse((self.base / "第一批-精选").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
