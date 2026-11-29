"""Copy data/assets into build/assets_webp with every PNG turned into lossless WebP (~25% smaller, same pixels).

Used by DOS2Builder.spec for the bundled build. Files that did not change since the last run are skipped.
Each converted image is decoded again and compared with the PNG pixel by pixel; a mismatch keeps the PNG.
"""
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SRC = os.path.join(ROOT, "data", "assets")
DST = os.path.join(ROOT, "build", "assets_webp")


def _fresh(src: str, dst: str) -> bool:
    return os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src)


def _convert(src: str, dst_base: str) -> str:
    webp, png = dst_base + ".webp", dst_base + ".png"
    if _fresh(src, webp) or _fresh(src, png):
        return "skip"
    with Image.open(src) as im:
        im.load()
        im.save(webp, "WEBP", lossless=True, quality=80, method=4, exact=True)
        ref = im.convert("RGBA").tobytes()
    with Image.open(webp) as back:
        same = back.convert("RGBA").tobytes() == ref
    if same and os.path.getsize(webp) < os.path.getsize(src):
        return "webp"
    os.remove(webp)   # not identical or not smaller: ship the PNG
    shutil.copy2(src, png)
    return "png"


def build(src: str = SRC, dst: str = DST) -> str:
    jobs = []
    keep = set()
    for folder, _dirs, files in os.walk(src):
        out = os.path.join(dst, os.path.relpath(folder, src))
        os.makedirs(out, exist_ok=True)
        for name in files:
            s = os.path.join(folder, name)
            if name.lower().endswith(".png"):
                base = os.path.join(out, name[:-4])
                keep.update({base + ".webp", base + ".png"})
                jobs.append((s, base))
            else:
                d = os.path.join(out, name)
                keep.add(d)
                if not _fresh(s, d):
                    shutil.copy2(s, d)
    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as pool:
        results = list(pool.map(lambda j: _convert(*j), jobs))
    for folder, _dirs, files in os.walk(dst):   # drop files whose source is gone
        for name in files:
            p = os.path.join(folder, name)
            if p not in keep:
                os.remove(p)
    print(f"assets: {results.count('webp')} webp, {results.count('png')} kept png, "
          f"{results.count('skip')} unchanged -> {dst}")
    return dst


if __name__ == "__main__":
    build(*sys.argv[1:])
