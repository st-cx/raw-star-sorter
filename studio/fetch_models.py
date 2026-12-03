"""Download pinned offline image models. No photo or catalog is accessed."""

import argparse
import hashlib
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4


YOLOX = (
    "https://huggingface.co/opencv/object_detection_yolox/resolve/78c368f74ce73ee28fc7a1be418a598c71b58b52/"
)
BIRDS = "https://huggingface.co/warden123/BirdTrace-FastViT-MA36-10K/resolve/134a1f8702fe439e99cf936e496777ec8464b352/"
ASSETS = [
    (
        YOLOX + "object_detection_yolox_2022nov.onnx",
        "subject.onnx",
        35858002,
        "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063",
    ),
    (BIRDS + "classes.json", "birds.json", 1000770, "88dd159e93f8701859cc3b87f82930359d1da57b"),
    (
        BIRDS + "model.onnx",
        "birds.onnx",
        222385590,
        "0f2c02591ac1e85146b8964d33a174f29ecfb52334bf42e3e3bcf91743a46e31",
    ),
    (
        YOLOX + "LICENSE",
        "YOLOX-LICENSE.txt",
        11371,
        "0ec3668d3274bcf29e8a29e9576d5a2cd96fc78d3c5bec4387355a796e5d9088",
    ),
    (
        BIRDS + "README.md",
        "BirdTrace-README.md",
        8302,
        "05350654406bff6d06b67776fdc53d78b6678817b76a6d549c940a76f9abebeb",
    ),
]


def verified(path, size, expected):
    if not path.is_file() or path.stat().st_size != size:
        return False
    digest = hashlib.sha256() if len(expected) == 64 else hashlib.sha1(f"blob {size}\0".encode())
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest() == expected


def fetch(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for url, name, size, checksum in ASSETS:
        target = folder / name
        if verified(target, size, checksum):
            continue
        temporary = folder / (name + "." + uuid4().hex + ".part")
        try:
            request = Request(url + "?download=true", headers={"User-Agent": "RawStarStudio/2"})
            with urlopen(request, timeout=90) as source, temporary.open("xb") as dest:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    dest.write(chunk)
            if not verified(temporary, size, checksum):
                raise ValueError(f"Download failed integrity check: {name}")
            temporary.replace(target)
            print("Verified", name, size, flush=True)
        finally:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    fetch(parser.parse_args().directory)
