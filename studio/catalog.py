from collections import defaultdict
from dataclasses import dataclass, field
import hashlib
import json
import os
import re
from pathlib import Path
import sqlite3
import stat
from threading import RLock

from settings import RAW, JPEG, BITMAP, STATE


def linked(path):
    s = path.lstat()
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s, "st_file_attributes", 0) & 0x400)


def stamp(path):
    s = path.stat()
    return s.st_size, s.st_mtime_ns


def recognizes_other_raw(path):
    """Probe uncommon extensions by content, leaving known non-photo and backup files alone."""
    ext = path.suffix.lower().lstrip(".")
    if (
        (ext and not re.fullmatch("[a-z0-9]{1,10}", ext))
        or ext
        in {
            "csv",
            "json",
            "jsonl",
            "txt",
            "md",
            "xml",
            "html",
            "pdf",
            "psd",
            "psb",
            "ini",
            "db",
            "sqlite",
            "lnk",
            "exe",
            "dll",
            "bat",
            "cmd",
            "ps1",
            "py",
            "log",
            "zip",
            "7z",
            "rar",
            "tar",
            "gz",
            "mov",
            "mp4",
            "avi",
            "mkv",
            "m4v",
            "mts",
            "m2ts",
            "wav",
            "mp3",
            "aac",
            "docx",
            "xlsx",
            "bak",
            "tmp",
            "part",
        }
        or path.name.lower().endswith(("_original", "_exiftool_tmp"))
    ):
        return False
    import rawpy

    try:
        if linked(path) or not path.is_file() or path.stat().st_size < 256:
            return False
        with rawpy.RawPy() as raw:
            raw.open_file(str(path))
            return raw.sizes.raw_width > 0 and raw.sizes.raw_height > 0
    except (OSError, ValueError, RuntimeError, rawpy.LibRawError):
        return False


@dataclass
class Photo:
    raw: Path | None
    image: Path | None
    xmp: Path | None
    key: str = ""
    signature: str = ""
    meta: dict | None = None
    result: dict = field(default_factory=dict)
    recipe: str = ""
    stars: int | None = None
    pick: str = ""
    species: str = ""

    @property
    def primary(self):
        return self.raw or self.image

    @property
    def files(self):
        return tuple(p for p in (self.raw, self.image, self.xmp) if p)

    @property
    def rating(self):
        return self.stars if self.stars is not None else (self.meta or {}).get("rating")

    @property
    def kind(self):
        return self.species or self.result.get("species", "")

    def fingerprint(self):
        data = [(str(p), *stamp(p)) for p in self.files]
        return hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest()

    def identify(self, root):
        s = self.primary.stat()
        birth = getattr(s, "st_birthtime_ns", 0)
        identity = (
            [self.primary.name.casefold(), s.st_dev, s.st_ino, birth]
            if s.st_ino
            else [str(self.primary.relative_to(root)).casefold(), birth]
        )
        self.key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        self.signature = self.fingerprint()


def scan(root, settings, cancel=None):
    root = Path(root).absolute()
    if not root.is_dir() or linked(root):
        raise ValueError("请选择真实的照片文件夹。")
    extra = {
        ext.lower().strip(" .") for ext in settings.extra_raw.replace(",", " ").replace("，", " ").split()
    }
    if any(not re.fullmatch("[a-z0-9]{1,10}", ext) for ext in extra) or extra & (
        {"xmp", "exe", "bat", "cmd", "ps1", "lnk", "dll", "msi", "js", "vbs", "scr"} | JPEG | BITMAP
    ):
        raise ValueError("额外 RAW 后缀应为相机文件的扩展名。")
    raws = RAW | extra
    supported = raws | JPEG | BITMAP | {"xmp"}
    groups = defaultdict(lambda: defaultdict(list))
    result = []
    errors = []

    def walk_error(error):
        errors.append(str(error))

    for directory, dirs, names in os.walk(root, onerror=walk_error, followlinks=False):
        if cancel and cancel.is_set():
            raise InterruptedError("已停止扫描")
        parent = Path(directory)
        if parent != root and (parent / ".raw-star-export").is_file():
            dirs.clear()
            continue
        valid_dirs = []
        if settings.recursive:
            for name in sorted(dirs, key=str.casefold):
                if name.startswith((".", "$")):
                    continue
                try:
                    if not linked(parent / name):
                        valid_dirs.append(name)
                except OSError as error:
                    errors.append(str(error))
        dirs[:] = valid_dirs
        owner = parent
        if parent != root and (
            parent.name.lower() in raws | JPEG | set("012345")
            or parent.name.lower().startswith(("matched_", "unmatched_"))
        ):
            owner = parent.parent
        for name in names:
            path = parent / name
            ext = path.suffix.lower()[1:]
            if name.startswith("."):
                continue
            unlisted_raw = ext not in supported
            if unlisted_raw and not recognizes_other_raw(path):
                continue
            try:
                if linked(path) or not path.is_file():
                    continue
            except OSError as error:
                errors.append(str(error))
                continue
            if ext in BITMAP and ext not in raws:
                result.append(Photo(None, path, None))
                continue
            category = "xmp" if ext == "xmp" else "raw" if unlisted_raw or ext in raws else "jpg"
            stem = Path(path.stem) if ext == "xmp" else None
            basename = stem.stem if stem and stem.suffix.lower()[1:] in raws else path.stem
            groups[(owner, basename.casefold())][category].append(path)
    for group in groups.values():
        raw, jpg, xmp = (group[k] for k in ("raw", "jpg", "xmp"))
        if max(len(raw), len(jpg), len(xmp)) <= 1:
            if raw or jpg:
                result.append(Photo(next(iter(raw), None), next(iter(jpg), None), next(iter(xmp), None)))
            continue
        # A reused filename from another card must never take an unrelated JPEG or sidecar.
        for parent in {p.parent for p in raw + jpg}:
            rr, jj, xx = ([p for p in paths if p.parent == parent] for paths in (raw, jpg, xmp))
            if max(len(rr), len(jj), len(xx)) <= 1:
                result.append(Photo(next(iter(rr), None), next(iter(jj), None), next(iter(xx), None)))
            else:
                result.extend(Photo(p, None, None) for p in rr)
                result.extend(Photo(None, p, None) for p in jj)
        errors.append("同名歧义，按实际目录分开列出：" + (raw or jpg or xmp)[0].name)
    available = []
    seen_ids = set()
    for photo in sorted(result, key=lambda p: (p.primary.name.casefold(), str(p.primary).casefold())):
        try:
            photo.identify(root)
            if photo.key in seen_ids:
                photo.key = hashlib.sha256(
                    (photo.key + str(photo.primary.relative_to(root))).encode()
                ).hexdigest()
            seen_ids.add(photo.key)
            available.append(photo)
        except OSError as error:
            errors.append(str(error))
    return available, errors


class Catalog:
    def __init__(self, root):
        key = hashlib.sha256(os.path.normcase(str(Path(root).resolve())).encode()).hexdigest()[:24]
        folder = STATE / "albums" / key
        folder.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()
        self.db = sqlite3.connect(folder / "catalog.sqlite", timeout=15, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS photos (
          id TEXT PRIMARY KEY, sig TEXT, meta TEXT, recipe TEXT, result TEXT,
          stars INTEGER, pick TEXT DEFAULT '', species TEXT DEFAULT '')""")

        self.db.execute(
            "CREATE TABLE IF NOT EXISTS review_position (slot INTEGER PRIMARY KEY, photo_id TEXT)"
        )

    def last_viewed(self):
        with self.lock:
            row = self.db.execute("SELECT photo_id FROM review_position WHERE slot=1").fetchone()
        return row[0] if row else None

    def remember(self, key):
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO review_position(slot,photo_id) VALUES(1,?)", (key,))

    def load(self, photos):
        with self.lock, self.db:
            stored = {
                r[0]: r
                for r in self.db.execute("SELECT id,sig,meta,recipe,result,stars,pick,species FROM photos")
            }
            fresh = []
            for p in photos:
                row = stored.get(p.key)
                if row:
                    p.stars, p.pick, p.species = row[5:]
                    if row[1] == p.signature:
                        p.meta = json.loads(row[2]) if row[2] else None
                        p.recipe = row[3] or ""
                        p.result = json.loads(row[4]) if row[4] else {}
                        continue
                fresh.append((p.key, p.signature))
            self.db.executemany(
                """INSERT INTO photos(id,sig) VALUES(?,?) ON CONFLICT(id)
                 DO UPDATE SET sig=excluded.sig,meta=NULL,recipe=NULL,result=NULL""",
                fresh,
            )

    def metadata(self, rows):
        with self.lock, self.db:
            self.db.executemany("UPDATE photos SET meta=? WHERE id=? AND sig=?", rows)

    def analyzed(self, p, recipe, result):
        with self.lock, self.db:
            self.db.execute(
                "UPDATE photos SET recipe=?,result=? WHERE id=? AND sig=?",
                (recipe, json.dumps(result, ensure_ascii=False), p.key, p.signature),
            )

    def mark(self, p, column, value):
        if column not in {"stars", "pick", "species"}:
            raise ValueError("无效标记")
        with self.lock, self.db:
            self.db.execute(f"UPDATE photos SET {column}=? WHERE id=?", (value, p.key))
        setattr(p, column, value)

    def close(self):
        with self.lock:
            self.db.close()

    def mark_many(self, updates):
        with self.lock, self.db:
            for photo, fields in updates:
                for column, value in fields.items():
                    if column not in {"stars", "pick", "species"}:
                        raise ValueError("无效标记")
                    self.db.execute(f"UPDATE photos SET {column}=? WHERE id=?", (value, photo.key))
        for photo, fields in updates:
            for column, value in fields.items():
                setattr(photo, column, value)
