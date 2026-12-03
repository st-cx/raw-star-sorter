import json
import math
import os
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from settings import MODELS


CLASSES = (
    "人物 自行车 汽车 摩托车 飞机 巴士 火车 卡车 船 红绿灯 消防栓 停车标志 停车计时器 长椅 "
    "鸟 猫 狗 马 羊 牛 大象 熊 斑马 长颈鹿 背包 雨伞 手提包 领带 行李箱 飞盘 滑雪板 单板滑雪板 "
    "运动球 风筝 球棒 棒球手套 滑板 冲浪板 网球拍 瓶子 酒杯 杯子 叉 刀 勺 碗 香蕉 苹果 三明治 "
    "橙子 西兰花 胡萝卜 热狗 披萨 甜甜圈 蛋糕 椅子 沙发 盆栽 床 餐桌 马桶 电视 笔记本电脑 鼠标 "
    "遥控器 键盘 手机 微波炉 烤箱 烤面包机 水槽 冰箱 书 钟 花瓶 剪刀 玩具熊 吹风机 牙刷"
).split()


def crop_region(im, box, pad=0, min_side=0):
    w, h = im.size
    x1, y1, x2, y2 = box
    cx, cy = (x1 + x2) * w / 2, (y1 + y2) * h / 2
    sw, sh = max((x2 - x1) * w, min_side) * (1 + pad), max((y2 - y1) * h, min_side) * (1 + pad)
    return im.crop(
        (
            max(0, int(cx - sw / 2)),
            max(0, int(cy - sh / 2)),
            min(w, math.ceil(cx + sw / 2)),
            min(h, math.ceil(cy + sh / 2)),
        )
    )


def metric(gray):
    if min(gray.shape) < 5:
        return 0.0
    inner = gray[1:-1, 1:-1]
    lap = 4 * inner - gray[:-2, 1:-1] - gray[2:, 1:-1] - gray[1:-1, :-2] - gray[1:-1, 2:]
    return float(np.mean(np.minimum(lap * lap, 12000)))


def iou(box, other):
    x1, y1, x2, y2 = box
    a, b, c, d = other
    intersection = max(0, min(x2, c) - max(x1, a)) * max(0, min(y2, d) - max(y1, b))
    return intersection / max(1e-9, (x2 - x1) * (y2 - y1) + (c - a) * (d - b) - intersection)


class Models:
    def __init__(self, gpu=False):
        self.gpu = gpu
        self.sessions = {}
        self.labels = []
        self.translations = {}
        self.custom = None
        self.grid = np.concatenate(
            [
                np.stack(np.meshgrid(np.arange(640 // s), np.arange(640 // s)), axis=-1).reshape(-1, 2)
                for s in (8, 16, 32)
            ]
        )
        self.strides = np.concatenate([np.full(((640 // s) ** 2, 1), s) for s in (8, 16, 32)])

    def session(self, name):
        if name not in self.sessions:
            import onnxruntime as ort

            path = self.custom["path"] if name == "custom" else MODELS / (name + ".onnx")
            if not path.is_file():
                raise FileNotFoundError(f"缺少离线模型 {path.name}")
            options = ort.SessionOptions()
            options.intra_op_num_threads = min(os.cpu_count() or 2, 4)
            options.inter_op_num_threads = 1
            options.log_severity_level = 3
            providers = ["CPUExecutionProvider"]
            if self.gpu and "DmlExecutionProvider" in ort.get_available_providers():
                options.enable_mem_pattern = False
                options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
                providers.insert(0, "DmlExecutionProvider")
            self.sessions[name] = ort.InferenceSession(str(path), options, providers=providers)
        return self.sessions[name]

    def infer(self, name, array):
        model = self.session(name)
        tensor = np.ascontiguousarray(array.transpose(2, 0, 1)[None], dtype=np.float32)
        return model.run(None, {model.get_inputs()[0].name: tensor})[0][0]

    def detect(self, image):
        w, h = image.size
        scale = min(640 / w, 640 / h)
        size = max(1, round(w * scale)), max(1, round(h * scale))
        pad = np.full((640, 640, 3), 114, dtype=np.float32)
        pad[: size[1], : size[0]] = np.asarray(image.resize(size, Image.Resampling.BILINEAR))
        output = self.infer("subject", pad)
        scores = output[:, 4] * output[:, 5:].max(axis=1)
        found = []
        for idx in np.flatnonzero(scores >= 0.30)[np.argsort(-scores[scores >= 0.30])][:150]:
            label = CLASSES[int(np.argmax(output[idx, 5:]))]
            cx, cy = (output[idx, :2] + self.grid[idx]) * self.strides[idx]
            sw, sh = np.exp(np.clip(output[idx, 2:4], -12, 12)) * self.strides[idx]
            box = [
                max(0, float((cx - sw / 2) / size[0])),
                max(0, float((cy - sh / 2) / size[1])),
                min(1, float((cx + sw / 2) / size[0])),
                min(1, float((cy + sh / 2) / size[1])),
            ]
            if (
                box[2] <= box[0]
                or box[3] <= box[1]
                or any(d["name"] == label and iou(d["box"], box) > 0.5 for d in found)
            ):
                continue
            found.append(dict(name=label, box=box, score=round(float(scores[idx]), 3)))
            if len(found) == 12:
                break
        return found

    def birds(self, im):
        if not self.labels:
            labels = json.loads((MODELS / "birds.json").read_text(encoding="utf-8"))
            self.labels = [
                row["species_name"].replace("_", " ") for row in sorted(labels, key=lambda x: x["index"])
            ]
            path = MODELS / "birds-zh.json"
            if path.is_file():
                self.translations = json.loads(path.read_text(encoding="utf-8"))
        crop = ImageOps.pad(im, (384, 384), method=Image.Resampling.BICUBIC, color=(122, 116, 104))
        logits = self.infer("birds", np.asarray(crop, dtype=np.float32) / 255)
        probs = np.exp(logits - logits.max())
        probs /= probs.sum()
        candidates = []
        for i in np.argsort(-probs)[:3]:
            name = self.labels[i]
            norm = re.sub(r"[^a-z0-9]", "", name.lower())
            candidates.append([self.translations.get(norm, name), round(float(probs[i]), 4)])
        return candidates

    def configure_classifier(self, manifest):
        manifest = Path(manifest)
        cfg = json.loads(manifest.read_text(encoding="utf-8-sig"))
        labels = cfg["labels"]
        if isinstance(labels, str):
            labels = json.loads((manifest.parent / labels).read_text(encoding="utf-8-sig"))
        if (
            not isinstance(labels, list)
            or not labels
            or not all(isinstance(s, str) and s.strip() for s in labels)
        ):
            raise ValueError("自定义分类器的 labels 应为按输出顺序排列的名称列表。")
        side = int(cfg.get("size", 224))
        if not 32 <= side <= 2048:
            raise ValueError("分类器输入边长须在 32 到 2048 之间。")
        mean = np.asarray(cfg.get("mean", [0, 0, 0]), dtype=np.float32)
        std = np.asarray(cfg.get("std", [1, 1, 1]), dtype=np.float32)
        subjects = cfg.get("subjects", [])
        if mean.shape != (3,) or std.shape != (3,) or np.any(std <= 0) or not isinstance(subjects, list):
            raise ValueError("请检查分类器的 RGB 预处理参数和适用主体。")
        self.custom = dict(
            path=manifest.parent / cfg["model"],
            labels=labels,
            size=side,
            mean=mean,
            std=std,
            subjects=subjects,
        )
        self.session("custom")

    def classify(self, image):
        cfg = self.custom
        crop = ImageOps.fit(image, (cfg["size"], cfg["size"]), method=Image.Resampling.BICUBIC)
        array = (np.asarray(crop, dtype=np.float32) / 255.0 - cfg["mean"]) / cfg["std"]
        logits = self.infer("custom", array).reshape(-1)
        if len(logits) != len(cfg["labels"]):
            raise ValueError("自定义分类器的输出数量与标签数量不一致。")
        scores = np.exp(logits - logits.max())
        scores /= scores.sum()
        return [[cfg["labels"][i], round(float(scores[i]), 4)] for i in np.argsort(-scores)[:3]]


def scale_box(box, region):
    a, b, c, d = region
    return [a + box[0] * (c - a), b + box[1] * (d - b), a + box[2] * (c - a), b + box[3] * (d - b)]


def analyze(image, meta, opts, models):
    reasons, flags = [], []
    result = {"flags": flags, "reasons": reasons}
    af = meta.get("af")
    center = ((af[0] + af[2]) / 2, (af[1] + af[3]) / 2) if af else None
    primary = None
    if opts.subject or opts.center or opts.birds or (models.custom and models.custom["subjects"]):
        objects = models.detect(image)
        if opts.birds and center and not any(obj["name"] == "鸟" for obj in objects):
            # On distant subjects a second pass around the recorded AF point retains more pixels.
            x, y = center
            a, b = max(0, min(0.55, x - 0.225)), max(0, min(0.55, y - 0.225))
            region = [a, b, a + 0.45, b + 0.45]
            for obj in models.detect(crop_region(image, region)):
                if obj["name"] == "鸟":
                    objects.append(dict(obj, box=scale_box(obj["box"], region)))

        def priority(obj):
            a, b, c, d = obj["box"]
            contains = center and a <= center[0] <= c and b <= center[1] <= d
            return (
                opts.birds and obj["name"] == "鸟",
                bool(contains),
                obj["score"] * math.sqrt((c - a) * (d - b)),
            )

        if objects:
            primary = max(objects, key=priority)
            box = primary["box"]
            result.update(subject=primary["name"], box=box, confidence=primary["score"], objects=objects)
            if opts.center:
                offset = math.hypot((box[0] + box[2]) / 2 - 0.5, (box[1] + box[3]) / 2 - 0.5)
                result["offset"] = round(offset, 3)
                if offset <= opts.center_radius:
                    flags.append("主体居中")
        else:
            reasons.append("未检测到可靠主体")
        if opts.birds and primary and primary["name"] == "鸟":
            candidates = models.birds(crop_region(image, primary["box"], pad=0.24, min_side=32))
            result["candidates"] = candidates
            if candidates[0][1] >= opts.species_min:
                result["species"] = candidates[0][0]
            else:
                reasons.append("鸟种候选分数较低")
    if models.custom and (
        not models.custom["subjects"] or result.get("subject") in models.custom["subjects"]
    ):
        crop = crop_region(image, primary["box"], pad=0.15, min_side=24) if primary else image
        labels = models.classify(crop)
        result["custom_candidates"] = labels
        if labels[0][1] >= opts.species_min:
            result["species"] = labels[0][0]
    if opts.sharpness or opts.focus or opts.exposure:
        scaled = image.copy()
        scaled.thumbnail((1440, 1440), Image.Resampling.LANCZOS)
        gray = np.asarray(scaled.convert("L"), dtype=np.float32)
        if opts.exposure:
            low, high = float((gray < 10).mean()), float((gray > 246).mean())
            result.update(dark=round(low, 3), light=round(high, 3))
            if low >= 0.94 or high >= 0.94:
                flags.append("严重欠曝" if low >= 0.94 else "严重过曝")
                reasons.append(f"极暗像素 {low:.0%}" if low >= 0.94 else f"极亮像素 {high:.0%}")
        if opts.sharpness or opts.focus:
            sharp = metric(gray)
            tiles = [
                metric(t)
                for stripe in np.array_split(gray, 6, axis=0)
                for t in np.array_split(stripe, 6, axis=1)
            ]
            background = float(np.percentile(tiles, 85))
            # Two independent detailed tiles establish a sharper plane, even against strong bokeh.
            focus_reference = sorted(tiles)[-2]
            result["sharp"] = round(sharp, 1)
            if min(gray.shape) < 220 or gray.std() < 6:
                reasons.append("可评估细节不足")
                result["focus"] = "证据不足"
            else:
                if opts.focus:
                    roi = primary["box"] if primary else af
                    if roi:
                        if (
                            primary
                            and center
                            and roi[0] <= center[0] <= roi[2]
                            and roi[1] <= center[1] <= roi[3]
                        ):
                            roi = af
                        area = crop_region(scaled, roi, min_side=50)
                        pixels = np.asarray(area.convert("L"), dtype=np.float32)
                        score = metric(pixels)
                        result["roi_sharp"] = round(score, 1)
                        result["focus"] = "证据不足"
                        if pixels.std() >= 6:
                            if score < opts.blur_limit and focus_reference > max(
                                2 * opts.blur_limit, 3 * score
                            ):
                                result["focus"] = "疑似未合焦"
                                flags.append("疑似未合焦")
                                reasons.append(
                                    f"主体或对焦区细节 {score:.0f}，画面高细节区域 {focus_reference:.0f}"
                                )
                            elif score >= opts.blur_limit:
                                result["focus"] = "局部细节清晰"
                    else:
                        result["focus"] = "缺少主体或对焦框"
                if (
                    opts.sharpness
                    and sharp < opts.blur_limit
                    and background < opts.blur_limit * 1.7
                    and result.get("roi_sharp", 0) < opts.blur_limit
                    and focus_reference < 2 * opts.blur_limit
                ):
                    flags.append("疑似糊片")
                    reasons.append(f"全图与高细节区域均偏软（{sharp:.0f} / {background:.0f}）")
    if any(flag in flags for flag in ("疑似糊片", "疑似未合焦", "严重欠曝", "严重过曝")):
        flags.append("废片候选")
    return result
