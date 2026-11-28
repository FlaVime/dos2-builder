"""Draw the app icon (build/app.ico + build/app.png): the Squirrel Knight in a gold medallion.

Falls back to a plain gold "D2" shield when the game assets have not been extracted.
"""
import json
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.join(os.path.dirname(__file__), "..")
OUT = os.path.join(ROOT, "build")
GOLD, GOLD_HI, DARK = (209, 170, 94, 255), (236, 201, 127, 255), (24, 18, 13, 255)


def squirrel() -> Image.Image | None:
    idx_path = os.path.join(ROOT, "data", "assets", "portraits", "index.json")
    if not os.path.exists(idx_path):
        return None
    with open(idx_path, encoding="utf-8") as f:
        idx = json.load(f)
    name = idx.get("Portrait_Animals_SquirrelKnight")
    path = os.path.join(ROOT, "data", "assets", "portraits", name) if name else ""
    return Image.open(path).convert("RGBA") if name and os.path.exists(path) else None


def medallion(pic: Image.Image, s: int = 1024) -> Image.Image:
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # soft gold glow
    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((s * 0.04, s * 0.04, s * 0.96, s * 0.96), fill=(209, 170, 94, 110))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(s * 0.03)))
    # outer ring and dark body
    d.ellipse((s * 0.06, s * 0.06, s * 0.94, s * 0.94), fill=GOLD)
    d.ellipse((s * 0.095, s * 0.095, s * 0.905, s * 0.905), fill=DARK)
    # portrait inside a circle (focus on the face: upper part of the portrait)
    inner = int(s * 0.74)
    w = inner
    h = int(pic.height * w / pic.width)
    face = pic.resize((w, h), Image.LANCZOS).crop((0, int(h * 0.04), w, int(h * 0.04) + inner))
    mask = Image.new("L", (inner, inner), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, inner - 1, inner - 1), fill=255)
    off = (s - inner) // 2
    img.paste(face, (off, off), mask)
    d.ellipse((off, off, off + inner, off + inner), outline=GOLD_HI, width=max(2, s // 90))
    # four diamonds on the ring
    r, c, k = s * 0.44, s / 2, s * 0.045
    for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
        x, y = c + dx * r, c + dy * r
        d.polygon([(x, y - k), (x + k, y), (x, y + k), (x - k, y)], fill=GOLD_HI, outline=DARK)
    return img


def shield(s: int = 256) -> Image.Image:
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = s * 0.06
    d.polygon([(pad, pad), (s - pad, pad), (s - pad, s * 0.55), (s / 2, s - pad), (pad, s * 0.55)],
              fill=DARK, outline=GOLD, width=max(1, int(s * 0.05)))
    try:
        font = ImageFont.truetype("georgiab.ttf", int(s * 0.42))
    except OSError:
        font = ImageFont.load_default()
    d.text((s / 2, s * 0.43), "D2", font=font, fill=GOLD_HI, anchor="mm")
    return img


def main():
    os.makedirs(OUT, exist_ok=True)
    pic = squirrel()
    big = medallion(pic) if pic else shield(1024)
    big.resize((256, 256), Image.LANCZOS).save(os.path.join(OUT, "app.png"))
    big.save(os.path.join(OUT, "app.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128),
                                                  (256, 256)])
    print("->", os.path.normpath(os.path.join(OUT, "app.ico")), "(squirrel)" if pic else "(shield)")


if __name__ == "__main__":
    main()
