"""Offline studio regressions. File operations stay in per-test temporary albums."""

import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from uuid import uuid4
import sys

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
from catalog import Catalog, scan
from culling_workflow import matches, run_analysis
from delivery import execute, plan, transfer_engine
from imaging import read_metadata
from picks import match_list, read_list
from settings import Settings
from vision import analyze, Models


def ignore(*args):
    pass


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "测试 批次"
        self.root.mkdir()
        self.settings = Settings()
        self.settings.preset("快速质检")
        state = patch("catalog.STATE", self.base / "state")
        state.start()
        self.addCleanup(state.stop)

    def file(self, relative, content=b"fixture"):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def read(self):
        return scan(self.root, self.settings)[0]

    def test_pairing_existing_sidecars_custom_raw_and_ambiguous_import(self):
        for name in (
            "card a/RAF/A.RAF",
            "card a/JPG/A.jpg",
            "card a/RAF/A.RAF.xmp",
            "card b/A.JPG",
            "卡/B.myraw",
            ".raw-star-sorter/A.NEF",
            "export/.raw-star-export",
            "export/E.NEF",
        ):
            self.file(name)
        self.settings.extra_raw = "myraw"
        photos = self.read()
        self.assertEqual(len(photos), 3)
        pair = next(p for p in photos if p.raw and p.image)
        self.assertEqual(pair.xmp.name, "A.RAF.xmp")
        picked, absent, ambiguous = match_list(
            photos, [("A", {"pick": "保留"}), ("B", {"stars": 5}), ("C", {})]
        )
        self.assertEqual((len(picked), absent, ambiguous), (1, 1, 1))
        self.assertEqual(picked[0][0].primary.name, "B.myraw")

    def test_rating_fallback_and_manual_persistence_without_sidecar_creation(self):
        for name in (
            "pair.NEF",
            "pair.JPG",
            "pair.xmp",
            "single.NEF",
            "single.xmp",
            "zero.ARW",
            "unrated.DNG",
        ):
            self.file(name)
        photos = self.read()
        scores = {
            "pair.JPG": 2,
            "pair.NEF": 4,
            "pair.xmp": 5,
            "single.NEF": 1,
            "single.xmp": 4,
            "zero.ARW": 0,
        }
        rows = [
            dict({"SourceFile": str(p)}, **({"XMP-xmp:Rating": scores[p.name]} if p.name in scores else {}))
            for group in photos
            for p in group.files
        ]
        with patch("imaging.exif") as exif:
            exif.return_value.stdout = json.dumps(rows).encode()
            for photo, meta in zip(photos, read_metadata(photos), strict=True):
                photo.meta = meta
        self.assertEqual(
            {p.primary.stem: p.rating for p in photos}, {"pair": 2, "single": 4, "zero": 0, "unrated": None}
        )
        initial_names = set(self.root.rglob("*"))
        catalog = Catalog(self.root)
        try:
            catalog.load(photos)
            current = photos[0]
            catalog.mark_many([(current, {"pick": "保留", "stars": 3, "species": "自定分类"})])
            new = self.read()
            catalog.load(new)
            self.assertEqual((new[0].rating, new[0].pick, new[0].kind), (3, "保留", "自定分类"))
            self.assertEqual(set(self.root.rglob("*")), initial_names)
        finally:
            catalog.close()

    def test_sharp_subject_local_defocus_motion_blur_and_center(self):
        rng = np.random.default_rng(72)
        texture = Image.fromarray(rng.integers(0, 255, (600, 840, 3), dtype=np.uint8))
        boxed = texture.copy()
        smooth = texture.filter(ImageFilter.GaussianBlur(8))
        gradient = Image.fromarray(np.tile(np.arange(226, dtype=np.uint8), (200, 1))).convert("RGB")
        boxed.paste(gradient, (300, 200))
        af = {"af": [0.38, 0.37, 0.6, 0.63]}
        model = Models()
        a = analyze(texture, af, self.settings, model)
        b = analyze(boxed, af, self.settings, model)
        # A blurred scene with structure retains enough contrast for quality assessment.
        scene = Image.fromarray(
            np.asarray(texture) // 3
            + np.tile(np.arange(840, dtype=np.uint16) % 190, (600, 1)).astype(np.uint8)[:, :, None] // 2
        )
        c = analyze(scene.filter(ImageFilter.GaussianBlur(6)), af, self.settings, model)
        self.assertEqual(a["focus"], "局部细节清晰")
        self.assertIn("疑似未合焦", b["flags"])
        self.assertIn("疑似糊片", c["flags"])
        self.assertIn("废片候选", c["flags"])
        self.assertFalse(analyze(smooth, {}, self.settings, model)["flags"])
        self.settings.preset("通用摄影")
        for box, expected in [([0.4, 0.3, 0.6, 0.7], True), ([0, 0.1, 0.15, 0.3], False)]:
            with patch.object(model, "detect", return_value=[dict(name="鸟", box=box, score=0.93)]):
                self.assertEqual(
                    "主体居中" in analyze(texture, {}, self.settings, model)["flags"], expected
                )

    def test_bad_raw_is_reviewable_and_successful_analysis_is_cached(self):
        self.file("bad.NEF")
        Image.new("RGB", (340, 300), "black").save(self.root / "good.jpg")
        photos = self.read()
        for p in photos:
            p.meta = {}
        catalog = Catalog(self.root)
        try:
            catalog.load(photos)
            with patch("imaging.exif", side_effect=FileNotFoundError):
                run_analysis(photos, catalog, self.settings, threading.Event(), ignore)
            broken, good = photos
            self.assertTrue(matches(broken, "无法预览"))
            self.assertFalse(matches(broken, "废片候选"))
            self.assertTrue(matches(good, "废片候选"))
            with patch("culling_workflow.load_photo", side_effect=AssertionError("cache miss")):
                self.assertIn(
                    "复用 1 张", run_analysis([good], catalog, self.settings, threading.Event(), ignore)
                )
        finally:
            catalog.close()

    def test_existing_star_folders_select_complete_pairs_and_exclude_zero(self):
        for name in ("4/A.NEF", "matched_jpg/A.jpg", "4/A.xmp", "0/B.NEF", "matched_jpg/B.jpg", "5/C.ARW"):
            self.file(name)
        photos = self.read()
        for p in photos:
            p.meta = {"rating": 4}  # The zero folder still excludes its entire pair.
        for layout in ("全部放一起", "按星级"):
            out = self.base / layout
            items = plan(
                self.root,
                photos,
                layout,
                "原文件及已有 XMP",
                "复制",
                out,
                set(range(1, 6)),
                True,
                self.root,
            )
            self.assertEqual({i.source.name for i in items}, {"A.NEF", "A.jpg", "A.xmp"})
            self.assertEqual({str(i.relative.parent) for i in items}, {"4" if layout == "按星级" else "."})
        items = plan(
            self.root,
            photos,
            "按星级",
            "原文件及已有 XMP",
            "复制",
            self.base / "out",
            {5},
            False,
            self.root,
        )
        self.assertEqual([str(i.relative) for i in items], [str(Path("5/C.ARW"))])

    def test_processed_export_refuses_overwrite_and_preserves_input(self):
        src = self.root / "A.JPG"
        Image.new("RGB", (600, 400), "red").save(src)
        before = hashlib.sha256(src.read_bytes()).digest()
        photo = self.read()[0]
        photo.species = "园林"
        output = self.base / "精选"
        items = plan(self.root, [photo], "按种类", "处理后 JPEG", "复制", output)
        execute(self.root, items, output, "复制", "处理后 JPEG", 180, True, ignore)
        with Image.open(output / "园林" / "A.jpg") as im:
            self.assertEqual(im.size, (180, 120))
        with self.assertRaises(FileExistsError):
            execute(self.root, items, output, "复制", "处理后 JPEG", 180, False, ignore)
        self.assertEqual(before, hashlib.sha256(src.read_bytes()).digest())
        picks = self.base / "list.txt"
        picks.write_text("A.JPG", encoding="utf-8")
        self.assertEqual(read_list(picks), [("A", {"pick": "保留"})])

    @unittest.skipUnless(os.name == "nt", "Windows transfer engine")
    def test_real_star_sort_undo_and_delivery_move(self):
        contents = {
            name: name.encode()
            for name in (
                "images/A.ARW",
                "images/A.jpg",
                "images/A.ARW.xmp",
                "solo.NEF",
                "zero.xmp",
                "zero.NEF",
                "never.NEF",
            )
        }
        for name, data in contents.items():
            self.file(name, data)
        photos = self.read()
        for p in photos:
            p.meta = {"rating": {"A": 4, "solo": 3, "zero": 0}.get(p.primary.stem)}
        items = plan(self.root, photos, "按星级", "原文件及已有 XMP", "就地按星级移动")
        execute(self.root, items, None, "就地按星级移动", "原文件及已有 XMP", 0, False, ignore)
        for loc in (
            "4/A.ARW",
            "4/A.ARW.xmp",
            "3/solo.NEF",
            "0/zero.NEF",
            "0/zero.xmp",
            "never.NEF",
            "images/A.jpg",
        ):
            self.assertTrue((self.root / loc).is_file(), loc)
        transfer_engine(self.root, "Undo")
        for name, data in contents.items():
            self.assertEqual((self.root / name).read_bytes(), data)
        target = self.base / "按主体交付"
        p = next(p for p in self.read() if p.primary.name == "A.ARW")
        p.result = {"subject": "鸟"}
        items = plan(self.root, [p], "按主体", "原文件及已有 XMP", "移动", target)
        execute(self.root, items, target, "移动", "原文件及已有 XMP", 0, False, ignore)
        for i in items:
            self.assertFalse(i.source.exists())
            self.assertEqual(
                (target / i.relative).read_bytes(),
                contents[str(i.source.relative_to(self.root)).replace(os.sep, "/")],
            )
        self.assertTrue((target / ".raw-star-export").is_file())

    @unittest.skipUnless(os.name == "nt", "Windows transfer engine")
    def test_unpublished_move_can_resume_or_restore(self):
        for action in ("Resume", "Restore"):
            name = action + ".NEF"
            source = self.file(name, name.encode())
            target = self.base / ("output-" + action)
            token = uuid4().hex
            stage = self.base / (".raw-star-merge-" + token)
            stage.mkdir()
            (stage / stage.name).write_text(stage.name)
            st = source.stat()
            history = self.root / ".raw-star-sorter"
            history.mkdir(exist_ok=True)
            pending = history / "studio-merge-pending.json"
            pending.write_text(
                json.dumps(
                    dict(
                        Version=2,
                        Id=token,
                        Root=str(self.root),
                        Destination=str(target),
                        Extensions=[".nef"],
                        Items=[
                            dict(
                                From=str(source),
                                Relative=name,
                                Length=st.st_size,
                                Ticks=st.st_mtime_ns // 100 + 621355968000000000,
                            )
                        ],
                    )
                ),
                encoding="utf-8",
            )
            source.rename(stage / name)
            transfer_engine(self.root, action)
            result = target / name if action == "Resume" else source
            self.assertEqual(result.read_bytes(), name.encode())
            self.assertFalse(pending.exists())
            self.assertFalse(stage.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
