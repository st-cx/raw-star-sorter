from dataclasses import asdict, dataclass, fields
import hashlib
import json
import os
from pathlib import Path
import sys
from uuid import uuid4


HOME = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
STATE = Path(
    os.environ.get("RAW_STAR_STATE", Path(os.environ.get("LOCALAPPDATA", Path.home())) / "RawStarStudio")
)
MODELS = Path(os.environ.get("RAW_STAR_MODELS", HOME / "models"))
LEGACY = Path(os.environ.get("RAW_STAR_LEGACY", HOME / "legacy"))
if not LEGACY.exists() and not getattr(sys, "frozen", False):
    LEGACY = HOME.parent / "toolkit"
EXIF = Path(os.environ.get("RAW_STAR_EXIF", LEGACY / "tools/exiftool/exiftool.exe"))
RAW = frozenset(
    "3fr ari arq arw bay bmq cap cine cr2 cr3 crw cs1 dc2 dcr dcs dng drf eip erf fff gpr ia iqf iiq k25 kc2 kdc mdc mef mos mrw nef nrw orf ori pef ptx pxn qtk r3d raf raw rdc rw1 rw2 rwl rwz sr2 srf srw sti x3f crn mfw obm rpf".split()
)
JPEG = {"jpg", "jpeg", "jpe"}
BITMAP = {"tif", "tiff", "png", "bmp", "webp", "avif", "heic", "heif", "jxl"}
PROFILES = {
    "快速质检": dict(sharpness=True, focus=True, exposure=True, subject=False, center=False, birds=False),
    "通用摄影": dict(sharpness=True, focus=True, exposure=True, subject=True, center=True, birds=False),
    "鸟类摄影": dict(sharpness=True, focus=True, exposure=True, subject=True, center=True, birds=True),
    "只做分类": dict(sharpness=False, focus=False, exposure=False, subject=True, center=False, birds=True),
}


@dataclass
class Settings:
    profile: str = "通用摄影"
    sharpness: bool = True
    focus: bool = True
    exposure: bool = True
    subject: bool = True
    center: bool = True
    birds: bool = False
    blur_limit: float = 27.0
    center_radius: float = 0.20
    species_min: float = 0.62
    gpu: bool = False
    recursive: bool = True
    extra_raw: str = ""
    editor: str = ""
    classifier: str = ""
    last_folder: str = ""
    last_preview: str = ""

    def preset(self, name):
        self.profile = name
        for key, value in PROFILES[name].items():
            setattr(self, key, value)

    def analysis_key(self):
        data = asdict(self)
        data["blur_limit"] = float(self.blur_limit)
        for key in ("profile", "editor", "last_folder", "last_preview", "recursive", "extra_raw"):
            data.pop(key)
        for name in ("subject.onnx", "birds.onnx", "birds.json", "birds-zh.json"):
            path = MODELS / name
            data[name] = [path.stat().st_size, path.stat().st_mtime_ns] if path.is_file() else None
        if self.classifier:
            manifest = Path(self.classifier)
            try:
                raw = manifest.read_bytes()
                data["custom_config"] = hashlib.sha256(raw).hexdigest()
                cfg = json.loads(raw)
                for field in ("model", "labels"):
                    if isinstance(cfg.get(field), str):
                        asset = manifest.parent / cfg[field]
                        data["custom_" + field] = [asset.stat().st_size, asset.stat().st_mtime_ns]
            except (OSError, ValueError, AttributeError):
                data["custom_config"] = "unavailable"
        return hashlib.sha256(("analysis-v2.2:" + json.dumps(data, sort_keys=True)).encode()).hexdigest()

    def save(self):
        STATE.mkdir(parents=True, exist_ok=True)
        pending = STATE / ("settings-" + uuid4().hex + ".tmp")
        try:
            pending.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(pending, STATE / "settings.json")
        finally:
            pending.unlink(missing_ok=True)

    @classmethod
    def load(cls):
        obj = cls()
        try:
            data = json.loads((STATE / "settings.json").read_text(encoding="utf-8"))
            for f in fields(obj):
                val = data.get(f.name)
                if type(val) is type(getattr(obj, f.name)) or (
                    f.name == "blur_limit" and type(val) in (float, int)
                ):
                    setattr(obj, f.name, val)
            obj.blur_limit = max(2, min(200, obj.blur_limit))
            obj.center_radius = max(0.03, min(0.5, obj.center_radius))
            obj.species_min = max(0.05, min(0.99, obj.species_min))
        except (OSError, ValueError, AttributeError):
            pass
        return obj
