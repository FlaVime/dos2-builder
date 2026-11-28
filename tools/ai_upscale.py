"""Re-create data/assets with AI-upscaled icons (Real-ESRGAN x4plus), for the bundled build.

Usage:
  python tools/ai_upscale.py "<game folder>" "<path to realesrgan-ncnn-vulkan.exe>" [work folder]

Real-ESRGAN ncnn-vulkan: https://github.com/xinntao/Real-ESRGAN/releases (v0.2.5.0, runs on the GPU).
Steps: extract untouched game crops -> upscale x4 -> shrink icons to 192 px (portraits stay full size)
-> write into data/assets. The packaged exe ships these files; friends need nothing extra.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageFilter

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dos2builder import assets_setup  # noqa: E402
from dos2builder.gamedata import data_dir  # noqa: E402

TARGET = {"skills": 192, "items": 192, "ui": 192, "portraits": 0}
# Portraits are tiny (80x100) and x4plus paints faces like plastic: mix the plain Lanczos
# upscale back in to keep the original brush texture.
BLEND = {"portraits": 0.45}


def main():
    game, esrgan = sys.argv[1], sys.argv[2]
    work = sys.argv[3] if len(sys.argv) > 3 else tempfile.mkdtemp(prefix="dos2_esrgan_")
    raw, up = os.path.join(work, "raw"), os.path.join(work, "up")
    assets_setup.ENHANCE = False
    assets_setup.extract(game, assets_setup.load_skills_json(data_dir()), out=raw)
    dst_root = assets_setup.assets_dir()
    assets_setup.ENHANCE = True
    assets_setup.extract(game, assets_setup.load_skills_json(data_dir()), out=dst_root)  # fonts, index.json
    for sub, size in TARGET.items():
        os.makedirs(os.path.join(up, sub), exist_ok=True)
        subprocess.run([esrgan, "-i", os.path.join(raw, sub), "-o", os.path.join(up, sub), "-n", "realesrgan-x4plus",
                        "-s", "4", "-f", "png"], check=True, cwd=os.path.dirname(esrgan),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for name in os.listdir(os.path.join(up, sub)):
            img = Image.open(os.path.join(up, sub, name)).convert("RGBA")
            if size and max(img.size) > size:
                img.thumbnail((size, size), Image.LANCZOS)
            if sub in BLEND:
                src = Image.open(os.path.join(raw, sub, name)).convert("RGBA").resize(img.size, Image.LANCZOS)
                src = src.filter(ImageFilter.UnsharpMask(1.2 * img.width / 190, 60, 2))
                img = Image.blend(img, src, BLEND[sub])
            img.save(os.path.join(dst_root, sub, name), optimize=True)
        print(sub, "done")


if __name__ == "__main__":
    main()
