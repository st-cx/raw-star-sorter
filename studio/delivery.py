from dataclasses import dataclass
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from uuid import uuid4

from catalog import linked, stamp
from imaging import load_photo, processed_copy
from settings import HOME, LEGACY


def safe_name(name):
    value = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", str(name)).strip(" .")[:100].rstrip(" .")
    if not value or value.split(".")[0].upper() in {
        "CON",
        "NUL",
        "AUX",
        "PRN",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }:
        return "未分类"
    return value


def stars_range(text):
    if not text.strip():
        return None
    values = set()
    for part in text.replace("，", ",").replace("～", "-").replace("–", "-").split(","):
        match = re.fullmatch(r"([0-5])(?:-([0-5]))?", part.strip())
        if not match:
            raise ValueError("星级可填 1-5、4,5 或 0，留空表示全部。")
        low, high = int(match[1]), int(match[2] or match[1])
        if low > high:
            raise ValueError("星级范围应从小到大。")
        values.update(range(low, high + 1))
    return values


@dataclass
class Item:
    photo: object
    source: Path
    relative: Path
    size: int
    ns: int


def ensure_real(path):
    for p in [path, *path.parents]:
        if p.is_symlink() or (p.exists() and linked(p)):
            raise ValueError(f"路径中有链接，请选择真实的文件夹或照片：{p}")


def plan(root, photos, layout, fmt, action, destination=None, stars=None, pairs=False, physical=None):
    root = Path(root).absolute()
    if action != "就地按星级移动":
        if not destination:
            raise ValueError("请选择一个新的交付目录。")
        dst = Path(destination).absolute()
        ensure_real(dst)
        if dst.exists() or not dst.parent.is_dir() or dst.name.startswith("."):
            raise ValueError("目标须是现有父目录下的新文件夹。")
        if dst.is_relative_to(root) and any(
            p.startswith(".") or p in set("012345") or p.startswith(("matched_", "unmatched_"))
            for p in dst.relative_to(root).parts
        ):
            raise ValueError("请将交付目录放在星级、配对及备份目录之外。")
    items, occupied = [], set()
    for photo in photos:
        if pairs and not (photo.raw and photo.image):
            continue
        folder_stars = {
            int(p.parent.name)
            for p in (photo.raw, photo.image)
            if p and p.parent.parent == root and p.parent.name in set("012345")
        }
        rating = photo.rating
        if pairs and (physical or rating is None) and len(folder_stars) == 1:
            rating = next(iter(folder_stars))
        if pairs and stars is not None and folder_stars - stars:
            continue
        if ((not physical or pairs) and stars is not None and rating not in stars) or (
            physical and pairs and not folder_stars
        ):
            continue
        if photo.signature != photo.fingerprint():
            raise ValueError(f"{photo.primary.name} 在预览后发生变化，请刷新批次。")
        if action == "就地按星级移动":
            if photo.rating not in (0, 1, 2, 3, 4, 5):
                continue
            group = str(photo.rating)
            paths = [photo.raw or photo.image, photo.xmp]
        else:
            folders = {
                "全部放一起": "",
                "按星级": str(rating) if rating in range(6) else "未评分" if rating is None else "拒绝",
                "按主体": photo.result.get("subject") or "待确认",
                "按种类": photo.kind or "待确认",
                "按人工标记": photo.pick or "未复核",
            }
            group = folders[layout]
            if fmt == "处理后 JPEG":
                if action == "移动":
                    raise ValueError("生成处理后 JPEG 请选复制。")
                paths = [photo.primary]
            elif fmt == "仅 RAW 和 XMP":
                paths = [photo.raw, photo.xmp] if photo.raw else []
            elif fmt == "仅 JPG":
                paths = (
                    [photo.image]
                    if photo.image and photo.image.suffix.lower() in (".jpg", ".jpeg", ".jpe")
                    else []
                )
            else:
                paths = photo.files
        for src in filter(None, paths):
            if (
                physical
                and not pairs
                and (src.parent.parent != physical or src.parent.name not in {str(n) for n in stars})
            ):
                continue
            ensure_real(src)
            if not src.is_relative_to(root):
                raise ValueError("源文件超出当前批次")
            name = src.stem + ".jpg" if action != "就地按星级移动" and fmt == "处理后 JPEG" else src.name
            output_group = src.parent.name if physical and not pairs and layout == "按星级" else group
            relative = Path(safe_name(output_group)) / name if output_group else Path(name)
            if action == "就地按星级移动":
                target = root / relative
                if target == src:
                    continue
                if target.exists():
                    raise FileExistsError(f"目标已有同名照片：{target}")
            key = str(relative).casefold()
            if key in occupied:
                raise ValueError(f"所选照片在目标中重名：{relative}。请缩小筛选范围或更换布局。")
            occupied.add(key)
            items.append(Item(photo, src, relative, *stamp(src)))
    return items


def transfer_engine(root, action, items=(), dest=None):
    script = HOME / "studio-transfer.ps1"
    command = [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
        "-Path",
        str(root),
        "-Engine",
        str(LEGACY),
        "-Action",
        action,
    ]
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", encoding="utf-8", delete=False) as f:
        job = {
            "Root": str(root),
            "Destination": str(dest or ""),
            "Extensions": sorted({i.source.suffix.lower() for i in items}),
            "Items": [
                {
                    "From": str(i.source),
                    "Relative": str(i.relative),
                    "Group": i.photo.key,
                    "Length": i.size,
                    "Ticks": i.ns // 100 + 621355968000000000,
                }
                for i in items
            ],
        }
        json.dump(job, f, ensure_ascii=False)
        filename = f.name
    try:
        proc = subprocess.run(
            command + ["-Plan", filename],
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode:
            raise RuntimeError((proc.stderr or proc.stdout).decode("utf-8", "replace")[:1400])
    finally:
        Path(filename).unlink(missing_ok=True)


def execute(root, items, dest, action, fmt, edge, contrast, progress):
    if not items:
        return
    for item in items:
        ensure_real(item.source)
        if stamp(item.source) != (item.size, item.ns):
            raise ValueError("预览后照片已变化：" + str(item.source))
    if action in ("就地按星级移动", "移动"):
        progress("正在按已确认的清单移动文件", 0, len(items))
        transfer_engine(root, "Sort" if action == "就地按星级移动" else "Move", items, dest)
        return
    dest = Path(dest).absolute()
    ensure_real(dest)
    if dest.exists():
        raise FileExistsError("交付目录已经存在")
    stage = dest.parent / (".raw-star-copy-" + uuid4().hex)
    stage.mkdir()
    try:
        (stage / ".raw-star-export").write_text("RawStarStudio", encoding="ascii")
        for i, item in enumerate(items, 1):
            ensure_real(item.source)
            if stamp(item.source) != (item.size, item.ns):
                raise ValueError("源文件发生变化：" + str(item.source))
            output = stage / item.relative
            output.parent.mkdir(parents=True, exist_ok=True)
            if fmt == "处理后 JPEG":
                image, _ = load_photo(item.photo, full=True)
                processed_copy(image, edge, contrast).save(output, quality=92, subsampling=0)
                if item.photo.fingerprint() != item.photo.signature:
                    raise ValueError("生成 JPEG 期间原片或配对文件发生变化：" + str(item.source))
            else:
                shutil.copy2(item.source, output)
            if stamp(item.source) != (item.size, item.ns):
                raise ValueError("复制期间源文件发生变化：" + str(item.source))
            progress(f"交付 {i} / {len(items)}", i, len(items))
        # Windows rename refuses an existing destination, including a concurrently published folder.
        stage.rename(dest)
    except Exception as exc:
        raise RuntimeError(f"交付未发布，临时副本在 {stage}。{exc}") from exc
