from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener
import rawpy

from settings import EXIF

register_heif_opener()


TAGS = (
    "-XMP-xmp:Rating",
    "-IFD0:Rating",
    "-Orientation",
    "-Model",
    "-DateTimeOriginal",
    "-AFImageWidth",
    "-AFImageHeight",
    "-AFAreaXPosition",
    "-AFAreaYPosition",
    "-AFAreaWidth",
    "-AFAreaHeight",
    "-AFCoordinatesAvailable",
    "-AFAreaMode",
)
TRANSPOSE = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}


def exif(args, paths, timeout=70):
    if not EXIF.is_file():
        raise FileNotFoundError("缺少 ExifTool，请检查程序目录。")
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".args", delete=False) as f:
        f.write("\n".join(["-charset", "filename=UTF8", *args, *(str(p) for p in paths)]) + "\n")
        name = f.name
    try:
        return subprocess.run(
            [str(EXIF), "-@", name],
            capture_output=True,
            timeout=timeout,
            env=dict(os.environ, LC_ALL="C", LANG="C", LC_CTYPE="C"),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    finally:
        Path(name).unlink(missing_ok=True)


def point_transform(x, y, orientation):
    return {
        2: (1 - x, y),
        3: (1 - x, 1 - y),
        4: (x, 1 - y),
        5: (y, x),
        6: (1 - y, x),
        7: (1 - y, 1 - x),
        8: (y, 1 - x),
    }.get(orientation, (x, y))


def focus_area(row, orientation):
    try:
        w, h, x, y, fw, fh = [
            float(row["Nikon:" + name])
            for name in (
                "AFImageWidth",
                "AFImageHeight",
                "AFAreaXPosition",
                "AFAreaYPosition",
                "AFAreaWidth",
                "AFAreaHeight",
            )
        ]
        if (
            not (w > 0 and h > 0 and 0 < x < w and 0 < y < h and fw > 0 and fh > 0)
            or row.get("Nikon:AFCoordinatesAvailable") == 0
        ):
            return None
        a = point_transform((x - fw / 2) / w, (y - fh / 2) / h, orientation)
        b = point_transform((x + fw / 2) / w, (y + fh / 2) / h, orientation)
        return [
            max(0, min(a[0], b[0])),
            max(0, min(a[1], b[1])),
            min(1, max(a[0], b[0])),
            min(1, max(a[1], b[1])),
        ]
    except (KeyError, ValueError, TypeError):
        return None


def read_metadata(photos):
    paths = list(dict.fromkeys(p for photo in photos for p in photo.files))
    if not paths:
        return []
    response = exif(["-json", "-n", "-G1", *TAGS], paths)
    try:
        rows = {
            os.path.normcase(os.path.normpath(r["SourceFile"])): r
            for r in json.loads(response.stdout.decode("utf-8-sig"))
        }
    except (ValueError, KeyError) as exc:
        raise ValueError("未能读取照片元数据：" + response.stderr.decode("utf-8", "replace")[:180]) from exc

    def row(path):
        return rows.get(os.path.normcase(str(path)), {}) if path else {}

    values = []
    for p in photos:
        raw, img, side = row(p.raw), row(p.image), row(p.xmp)
        if not raw and not img:
            values.append({"error": "文件未能读取元数据"})
            continue
        rating, source = None, ""
        for label, tags in [("JPG/图像", img)] if p.image else [("XMP", side), ("RAW", raw)]:
            for prop in ("XMP-xmp:Rating", "IFD0:Rating"):
                value = tags.get(prop)
                if value in (-1, 0, 1, 2, 3, 4, 5):
                    rating, source = int(value), label
                    break
            if rating is not None:
                break
        orient = (raw or img).get("IFD0:Orientation", 1)
        image_orient = img.get("IFD0:Orientation", orient)
        af = focus_area(raw or img, orient)
        if p.image and image_orient != orient:
            af = None
        values.append(
            dict(
                rating=rating,
                rating_source=source,
                af=af,
                orientation=orient,
                camera=(raw or img).get("IFD0:Model", ""),
                time=(raw or img).get("ExifIFD:DateTimeOriginal", ""),
            )
        )
    return values


def oriented_bitmap(source, default=1, max_edge=0):
    with Image.open(source) as image:
        orient = image.getexif().get(274, default)
        if max_edge and image.format == "JPEG":
            image.draft("RGB", (max_edge, max_edge))
        out = image.convert("RGB")
        if orient in TRANSPOSE:
            out = out.transpose(TRANSPOSE[orient])
        if max_edge:
            out.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
        return out


def load_photo(photo, full=False, max_edge=1600):
    edge = 0 if full else max_edge
    errors = []
    if photo.image and (not full or not photo.raw):
        try:
            return oriented_bitmap(photo.image, max_edge=edge), photo.image.suffix.upper().lstrip(".")
        except (OSError, ValueError, UnidentifiedImageError) as exc:
            errors.append(str(exc))
    orient = (photo.meta or {}).get("orientation", 1)
    if photo.raw:
        try:
            with rawpy.RawPy() as raw:
                raw.open_file(str(photo.raw))
                raw_orientation = {3: 3, 5: 8, 6: 6}.get(raw.sizes.flip, 1)
                orientation = (photo.meta or {}).get("orientation", raw_orientation)
                if not full:
                    try:
                        thumb = raw.extract_thumb()
                        if thumb.format == rawpy.ThumbFormat.JPEG:
                            im = oriented_bitmap(BytesIO(thumb.data), orientation, max_edge=edge)
                        else:
                            im = Image.fromarray(thumb.data).convert("RGB")
                            if orientation in TRANSPOSE:
                                im = im.transpose(TRANSPOSE[orientation])
                        if max(im.size) >= min(edge, 960):
                            im.thumbnail((edge, edge))
                            return im, "RAW 内嵌预览"
                    except (rawpy.LibRawError, OSError, ValueError):
                        pass
                data = raw.postprocess(use_camera_wb=True, half_size=not full, output_bps=8)
                im = Image.fromarray(data)
                if edge:
                    im.thumbnail((edge, edge), Image.Resampling.LANCZOS)
                return im, "RAW 解码"
        except (rawpy.LibRawError, OSError, ValueError, RuntimeError) as exc:
            errors.append(str(exc))
        for tag in ("-JpgFromRaw", "-PreviewImage", "-OtherImage", "-ThumbnailImage"):
            try:
                data = exif(["-b", tag], [photo.raw], 25).stdout
                if data:
                    return oriented_bitmap(BytesIO(data), orient, edge), "ExifTool 内嵌预览"
            except (OSError, ValueError, subprocess.TimeoutExpired):
                continue
    if full and photo.image and photo.raw:
        return oriented_bitmap(photo.image), "同名 JPG 原尺寸"
    raise ValueError("无法生成预览，可保留原片并用外部编辑器打开。" + " ".join(errors)[:120])


def processed_copy(image, longest, contrast=False):
    out = image.convert("RGB")
    if longest:
        out.thumbnail((longest, longest), Image.Resampling.LANCZOS)
    return ImageOps.autocontrast(out, cutoff=0.5) if contrast else out
