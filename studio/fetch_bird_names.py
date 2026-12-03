"""Join Cornell eBird's English and simplified Chinese names by stable species code."""

from collections import defaultdict
import argparse
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen

from urllib.parse import urlencode


def taxonomy(locale):
    url = "https://api.ebird.org/v2/ref/taxonomy/ebird?" + urlencode(
        dict(fmt="json", locale=locale, cat="species")
    )
    with urlopen(Request(url, headers={"User-Agent": "RawStarStudio/2"}), timeout=45) as response:
        return {r["speciesCode"]: r["comName"] for r in json.load(response)}


def collect(folder):
    en, zh = taxonomy("en"), taxonomy("zh_SIM")
    names = defaultdict(set)
    for code, name in en.items():
        if code in zh:
            names[re.sub(r"[^a-z0-9]", "", name.lower())].add(zh[code])
    mapping = {en: next(iter(labels)) for en, labels in names.items() if len(labels) == 1}
    labels = json.loads((folder / "birds.json").read_text(encoding="utf-8"))
    keys = {re.sub(r"[^a-z0-9]", "", r["species_name"].lower()) for r in labels}
    mapping = {k: v for k, v in mapping.items() if k in keys}
    (folder / "birds-zh.json").write_text(json.dumps(mapping, ensure_ascii=False), encoding="utf-8")
    print(f"Matched {len(mapping)} English class names to simplified Chinese names")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    collect(parser.parse_args().directory)
