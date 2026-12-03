import csv
import json
from pathlib import Path

from imaging import load_photo, read_metadata
from vision import analyze, Models


FILTERS = (
    "全部照片",
    "未复核",
    "已保留",
    "已淘汰",
    "有星级",
    "废片候选",
    "疑似未合焦",
    "疑似糊片",
    "主体居中",
    "已有种类",
    "待人工识别",
    "无法预览",
)


def matches(p, name):
    if name == "全部照片":
        return True
    if name in ("未复核", "已保留", "已淘汰"):
        return p.pick == {"未复核": "", "已保留": "保留", "已淘汰": "淘汰"}[name]
    if name == "有星级":
        return (p.rating or 0) > 0
    if name == "已有种类":
        return bool(p.kind)
    if name == "待人工识别":
        return (
            bool(p.result)
            and not p.kind
            and (p.result.get("subject") == "鸟" or not p.result.get("subject"))
        )
    if name == "无法预览":
        return bool(p.result.get("error"))
    return name in p.result.get("flags", [])


def metadata(photos, catalog, cancel, emit):
    pending = [p for p in photos if p.meta is None or "error" in p.meta]
    for start in range(0, len(pending), 48):
        if cancel.is_set():
            return
        batch = pending[start : start + 48]
        rows = read_metadata(batch)
        saved = []
        for p, values in zip(batch, rows, strict=True):
            p.meta = values
            saved.append((json.dumps(values, ensure_ascii=False), p.key, p.signature))
        catalog.metadata(saved)
        emit(
            "progress",
            (
                f"读取已有评级  {min(start + 48, len(pending))} / {len(pending)}",
                start + len(batch),
                len(pending),
            ),
        )


def run_analysis(photos, catalog, settings, cancel, emit):
    signature = settings.analysis_key()
    if all(p.recipe == signature and p.result and not p.result.get("error") for p in photos):
        return f"初筛完成  ·  新分析 0 张，复用 {len(photos)} 张，待检查 0 张"
    model = Models(settings.gpu)
    if settings.classifier:
        model.configure_classifier(settings.classifier)
    # A missing model is one actionable batch error, not thousands of false rejects.
    if settings.subject or settings.center or settings.birds:
        emit("progress", ("载入离线主体检测模型", 0, len(photos)))
        model.session("subject")
    if settings.birds:
        emit("progress", ("载入离线鸟种模型", 0, len(photos)))
        model.session("birds")
    reused = errors = done = 0
    for i, p in enumerate(photos, 1):
        if cancel.is_set():
            break
        if p.recipe == signature and p.result and not p.result.get("error"):
            reused += 1
        else:
            try:
                image, source = load_photo(p)
                result = analyze(image, p.meta or {}, settings, model)
                result["source"] = source
                if p.signature != p.fingerprint():
                    raise ValueError("分析期间照片有改动，请重新打开批次。")
            except (OSError, ValueError, RuntimeError) as exc:
                result = {"error": str(exc), "flags": [], "reasons": [str(exc)]}
                errors += 1
            catalog.analyzed(p, signature, result)
            p.result, p.recipe = result, signature
            done += 1
        if i % 8 == 0 or i == len(photos) or i == 1:
            emit("progress", (f"自动初筛  {i} / {len(photos)}  ·  已复用 {reused} 张", i, len(photos)))
    return f"{'已暂停' if cancel.is_set() else '初筛完成'}  ·  新分析 {done} 张，复用 {reused} 张，待检查 {errors} 张"


def write_report(path, photos):
    def cell(value):
        text = str(value) if value is not None else ""
        return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else text

    with Path(path).open("x", encoding="utf-8-sig", newline="") as stream:
        out = csv.writer(stream)
        out.writerow(
            (
                "文件名",
                "RAW",
                "图像",
                "XMP",
                "星级",
                "星级来源",
                "人工标记",
                "主体",
                "种类",
                "鸟种前三候选",
                "自动标签",
                "判定依据",
                "全图清晰度",
                "局部清晰度",
                "对焦判断",
                "预览来源",
                "读取问题",
            )
        )
        for p in photos:
            r = p.result
            values = (
                p.primary.name,
                p.raw,
                p.image,
                p.xmp,
                p.rating,
                "工作台" if p.stars is not None else (p.meta or {}).get("rating_source"),
                p.pick,
                r.get("subject"),
                p.kind,
                " / ".join(f"{n} {s:.0%}" for n, s in r.get("candidates", [])),
                "、".join(r.get("flags", [])),
                "；".join(r.get("reasons", [])),
                r.get("sharp"),
                r.get("roi_sharp"),
                r.get("focus"),
                r.get("source"),
                r.get("error") or (p.meta or {}).get("error"),
            )
            out.writerow([cell(v) for v in values])
