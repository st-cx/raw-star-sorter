import csv
from pathlib import Path
from collections import defaultdict

from settings import JPEG, RAW, BITMAP


def read_list(source):
    source = Path(source)
    if source.is_dir():
        paths = sorted(
            p for p in source.iterdir() if p.is_file() and p.suffix[1:].lower() in RAW | JPEG | BITMAP
        )
        return [(p.stem, {"pick": "保留"}) for p in paths]
    with source.open(encoding="utf-8-sig", newline="") as stream:
        if source.suffix.lower() != ".csv":
            return [
                (Path(line.strip().strip('"')).stem, {"pick": "保留"}) for line in stream if line.strip()
            ]
        reader = csv.DictReader(stream)
        name_field = next(
            (
                f
                for f in ("文件名", "编号", "Filename", "FileName", "filename")
                if f in (reader.fieldnames or [])
            ),
            None,
        )
        if not name_field:
            raise ValueError("CSV 需要「文件名」或「编号」列，另可带「星级」「人工标记」「种类」。")
        rows = []
        for row in reader:
            name = Path((row.get(name_field) or "").strip()).stem
            if not name:
                continue
            fields = {}
            if "人工标记" not in row:
                fields["pick"] = "保留"
            elif row["人工标记"] in ("保留", "淘汰"):
                fields["pick"] = row["人工标记"]
            rating = (row.get("星级") or "").strip()
            if rating in ("0", "1", "2", "3", "4", "5"):
                fields["stars"] = int(rating)
            species = (row.get("种类") or "").strip()
            if not species and row.get("判定状态") == "已辨认":
                species = (row.get("主要鸟种或类群") or "").strip()
            if species:
                fields["species"] = species
            if fields:
                rows.append((name, fields))
        return rows


def match_list(photos, rows):
    index = defaultdict(list)
    for p in photos:
        index[p.primary.stem.casefold()].append(p)
    requested = {}
    ambiguous = set()
    for name, fields in rows:
        key = name.casefold()
        if key in requested and requested[key] != fields:
            ambiguous.add(key)
        requested[key] = fields
    matched = []
    missing = 0
    for name, fields in requested.items():
        candidates = index[name]
        if len(candidates) > 1:
            ambiguous.add(name)
        if not candidates:
            missing += 1
        elif name not in ambiguous:
            matched.append((candidates[0], fields))
    return matched, missing, len(ambiguous)
