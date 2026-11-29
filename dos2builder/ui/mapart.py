"""A painted map of Rivellon for the easter egg, rendered once as a raster image.

Watercolour on parchment rather than vector shapes: the paper is mottled noise, land and sea are soft washes
whose pigment pools at the coast, the coastline is a bled ink line with tide rings offshore, and forests and
hills are dabbed on and softened. Names and the compass are lettered on top in the game's font.
"""
from __future__ import annotations

import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen

MW, MH = 2200, 1420
# name, centre x, centre y (fractions of the map), radius x, radius y, kind of land
PLACES = [("Форт Радость", 0.18, 0.66, 0.12, 0.12, "hills"), ("Берег Жнеца", 0.43, 0.40, 0.17, 0.17, "forest"),
          ("Безымянный остров", 0.66, 0.73, 0.10, 0.09, "forest"), ("Аркс", 0.84, 0.31, 0.10, 0.11, "hills")]
INK = (46, 31, 19)

_cache: QImage | None = None
_raster = None
_thread = None


def prewarm():
    """Paint the watercolour layers in the background, so the easter egg opens without a pause."""
    global _thread
    import threading

    def work():
        global _raster
        _raster = _render()
    if _thread is None:
        _thread = threading.Thread(target=work, daemon=True)
        _thread.start()


def _noise(size, cells, sigma=64, blur=0) -> Image.Image:
    n = Image.effect_noise(cells, sigma).resize(size, Image.BICUBIC)
    return n.filter(ImageFilter.GaussianBlur(blur)) if blur else n


def _scale(img: Image.Image, k: float) -> Image.Image:
    return img.point(lambda v: max(0, min(255, int(v * k))))


def _wash(base: Image.Image, color, mask: Image.Image) -> Image.Image:
    return Image.composite(Image.new("RGB", base.size, color), base, mask)


def _coast(c, rx, ry, rnd: random.Random, n=360):
    """Closed coastline: an ellipse roughened by many harmonics, plus a few bays and capes."""
    ph = [rnd.uniform(0, 6.28) for _ in range(8)]
    amp = [0.14, 0.09, 0.06, 0.04, 0.03, 0.02, 0.015, 0.01]
    freq = [2, 3, 5, 7, 11, 17, 23, 37]
    pts = []
    for i in range(n):
        a = i / n * 2 * math.pi
        k = 1 + sum(amp[j] * math.sin(freq[j] * a + ph[j]) for j in range(8)) + rnd.uniform(-0.006, 0.006)
        pts.append((c[0] + math.cos(a) * rx * k, c[1] + math.sin(a) * ry * k))
    return pts


def _render() -> Image.Image:
    rnd = random.Random(1709)
    size = (MW, MH)
    # paper: warm vellum, mottled at three scales, darker and burnt towards the edges
    mott = Image.blend(_noise(size, (22, 14), 80, 6), _noise(size, (90, 58), 60), 0.35)
    mott = Image.blend(mott, Image.effect_noise(size, 40), 0.18)
    paper = Image.composite(Image.new("RGB", size, (222, 199, 152)), Image.new("RGB", size, (178, 147, 100)), mott)
    edge = Image.new("L", size, 0)
    ImageDraw.Draw(edge).rounded_rectangle((90, 90, MW - 90, MH - 90), 160, fill=255)
    edge = edge.filter(ImageFilter.GaussianBlur(120))
    paper = Image.composite(paper, Image.new("RGB", size, (92, 60, 32)), edge)
    # land mask with a slightly soft edge
    land = Image.new("L", size, 0)
    d = ImageDraw.Draw(land)
    coasts = []
    for name, fx, fy, rx, ry, kind in PLACES:
        pts = _coast((fx * MW, fy * MH), rx * MW, ry * MH, rnd)
        coasts.append(pts)
        d.polygon(pts, fill=255)
        for _ in range(rnd.randint(1, 3)):   # islets off the coast
            a = rnd.uniform(0, 6.28)
            cx, cy = fx * MW + math.cos(a) * rx * MW * 1.25, fy * MH + math.sin(a) * ry * MH * 1.25
            d.polygon(_coast((cx, cy), rx * MW * 0.12, ry * MH * 0.1, rnd, 120), fill=255)
    land = land.filter(ImageFilter.GaussianBlur(1.6))
    sea = ImageChops.invert(land)
    # sea: a cool grey-green wash, uneven like a brush pass, deeper away from shore
    deep = ImageChops.invert(land.filter(ImageFilter.GaussianBlur(70)))
    sea_mask = ImageChops.multiply(sea, _scale(_noise(size, (30, 20), 70, 4), 1.0))
    paper = _wash(paper, (128, 140, 122), _scale(sea_mask, 0.42))
    paper = _wash(paper, (92, 108, 100), _scale(ImageChops.multiply(deep, sea), 0.22))
    # tide rings offshore
    for r, lo, hi, a in ((18, 28, 38, 0.26), (42, 22, 27, 0.13)):
        b = land.filter(ImageFilter.GaussianBlur(r))
        ring = b.point(lambda v, lo=lo, hi=hi: 255 if lo < v < hi else 0).filter(ImageFilter.GaussianBlur(2.2))
        ring = ImageChops.multiply(ring, _scale(_noise(size, (60, 40), 80), 1.3))   # the brush ran dry in places
        paper = _wash(paper, INK, _scale(ring, a))
    # land: ochre wash, pigment pooling at the coast
    land_tint = ImageChops.multiply(land, _scale(_noise(size, (40, 26), 70, 3), 1.15))
    paper = _wash(paper, (196, 168, 110), _scale(land_tint, 0.6))
    pool = ImageChops.subtract(land, land.filter(ImageFilter.GaussianBlur(14)))
    paper = _wash(paper, (120, 86, 48), _scale(pool, 1.4).filter(ImageFilter.GaussianBlur(2)))
    # forests and hills, dabbed on and softened
    dab = Image.new("RGBA", size, (0, 0, 0, 0))
    dd = ImageDraw.Draw(dab)
    for (name, fx, fy, rx, ry, kind), pts in zip(PLACES, coasts):
        cx, cy = fx * MW, fy * MH
        for _ in range(140 if kind == "forest" else 50):
            x = cx + rnd.gauss(0, rx * MW * 0.38)
            y = cy + rnd.gauss(0, ry * MH * 0.36)
            if land.getpixel((int(max(0, min(MW - 1, x))), int(max(0, min(MH - 1, y))))) < 240:
                continue
            r = rnd.uniform(5, 10)
            dd.ellipse((x - r, y - r * 0.8, x + r, y + r * 0.8), fill=(74, 88, 46, rnd.randint(90, 150)))
            dd.ellipse((x - r * 0.5, y - r * 0.9, x + r * 0.3, y - r * 0.1), fill=(120, 130, 70, 70))
        for _ in range(12 if kind == "hills" else 5):
            x = cx + rnd.uniform(-0.55, 0.55) * rx * MW
            y = cy + rnd.uniform(-0.5, 0.35) * ry * MH
            if land.getpixel((int(max(0, min(MW - 1, x))), int(max(0, min(MH - 1, y))))) < 240:
                continue
            s = rnd.uniform(22, 38)
            peak = (x + rnd.uniform(-0.25, 0.1) * s, y - s * rnd.uniform(0.7, 1.0))
            ridge = [(x - s, y), (x - s * 0.55, y - s * rnd.uniform(0.3, 0.45)), peak,
                     (x + s * 0.5, y - s * rnd.uniform(0.35, 0.5)), (x + s, y)]
            dd.polygon(ridge, fill=(150, 118, 74, 90))
            dd.polygon([peak, (x + s * 0.5, ridge[3][1]), (x + s, y), (x + s * 0.15, y)], fill=(92, 66, 38, 80))
            dd.line(ridge, fill=INK + (150,), width=2, joint="curve")
            for k in range(3):   # hatching on the shadow side
                hx = peak[0] + s * (0.2 + k * 0.22)
                dd.line([(hx, peak[1] + s * (0.25 + k * 0.2)), (hx + s * 0.08, y - 3)], fill=INK + (70,), width=2)
    dab = dab.filter(ImageFilter.GaussianBlur(1.6))
    out = paper.convert("RGBA")
    out.alpha_composite(dab)
    # coastline: ink that bled a little into the paper
    line = ImageChops.subtract(land.filter(ImageFilter.MaxFilter(5)), land.filter(ImageFilter.MinFilter(3)))
    line = line.filter(ImageFilter.GaussianBlur(0.9))
    ink = Image.new("RGBA", size, INK + (0,))
    ink.putalpha(_scale(line, 0.95))
    out.alpha_composite(ink)
    # a couple of old stains, then fine paper tooth over everything
    stain = Image.new("L", size, 0)
    sd = ImageDraw.Draw(stain)
    for _ in range(4):
        x, y, r = rnd.uniform(0, MW), rnd.uniform(0, MH), rnd.uniform(80, 200)
        sd.ellipse((x - r, y - r, x + r, y + r), outline=60, width=int(r * 0.08))
    stain = stain.filter(ImageFilter.GaussianBlur(10))
    rgb = _wash(out.convert("RGB"), (120, 80, 40), _scale(stain, 0.5))
    tooth = Image.effect_noise(size, 22).filter(ImageFilter.GaussianBlur(0.6))
    rgb = Image.composite(rgb, Image.blend(rgb, Image.new("RGB", size, (60, 40, 20)), 0.18), tooth)
    # torn, uneven edges
    torn = Image.new("L", size, 0)
    ImageDraw.Draw(torn).rectangle((34, 34, MW - 34, MH - 34), fill=255)
    torn = torn.filter(ImageFilter.GaussianBlur(16))
    torn = ImageChops.add(torn, _scale(_noise(size, (160, 104), 90), 0.5), 1.0, -64)
    torn = torn.point(lambda v: 255 if v > 150 else 0).filter(ImageFilter.GaussianBlur(1.0))
    out = rgb.convert("RGBA")
    out.putalpha(torn)
    return out


def _letter(p: QPainter, text: str, center: QPointF, px: float, bold=True, spacing=2.0, alpha=235):
    f = QFont(_family())
    f.setPixelSize(int(px))
    f.setBold(bold)
    f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    path = QPainterPath()
    path.addText(0, 0, f, text)
    br = path.boundingRect()
    path.translate(center.x() - br.center().x(), center.y() - br.center().y())
    p.setPen(QPen(QColor(232, 212, 168, 150), px * 0.22, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)   # the paper shows through around the letters, like a cleared label
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(*INK, alpha))
    p.drawPath(path)


def _family() -> str:
    from . import theme
    return theme.FONT_FAMILY


def _compass(p: QPainter, c: QPointF, r: float):
    ink = QColor(*INK)
    p.setPen(QPen(QColor(*INK, 160), 2))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(c, r * 0.62, r * 0.62)
    p.drawEllipse(c, r * 0.56, r * 0.56)
    for k in range(16):   # tick marks
        a = k * math.pi / 8
        p.drawLine(QPointF(c.x() + math.cos(a) * r * 0.56, c.y() + math.sin(a) * r * 0.56),
                   QPointF(c.x() + math.cos(a) * r * 0.5, c.y() + math.sin(a) * r * 0.5))
    for k in range(8):
        a = k * math.pi / 4 - math.pi / 2
        ln = r if k % 2 == 0 else r * 0.52
        w = 0.2 if k % 2 == 0 else 0.3
        tip = QPointF(c.x() + math.cos(a) * ln, c.y() + math.sin(a) * ln)
        s1 = QPointF(c.x() + math.cos(a + w * 2) * r * 0.14, c.y() + math.sin(a + w * 2) * r * 0.14)
        s2 = QPointF(c.x() + math.cos(a - w * 2) * r * 0.14, c.y() + math.sin(a - w * 2) * r * 0.14)
        for side, fill in ((s1, ink), (s2, QColor(214, 190, 140))):   # each point half dark, half light
            tri = QPainterPath()
            tri.moveTo(c)
            tri.lineTo(side)
            tri.lineTo(tip)
            tri.closeSubpath()
            p.setPen(QPen(ink, 1.6))
            p.setBrush(fill)
            p.drawPath(tri)
    for text, a in (("N", -90), ("E", 0), ("S", 90), ("W", 180)):
        rad = math.radians(a)
        _letter(p, text, QPointF(c.x() + math.cos(rad) * r * 1.24, c.y() + math.sin(rad) * r * 1.24), r * 0.34,
                spacing=0)


def map_image() -> QImage:
    """The finished map, lettered; rendered on first use (about a second) and kept."""
    global _cache
    if _cache is not None:
        return _cache
    if _thread is not None:
        _thread.join()
    rgb = _raster if _raster is not None else _render()
    data = rgb.tobytes("raw", "RGBA")
    img = QImage(data, MW, MH, QImage.Format_RGBA8888).copy()
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    for name, fx, fy, _rx, ry, _k in PLACES:
        c = town(fx, fy)
        _tower(p, c)
        _letter(p, name, QPointF(c.x(), c.y() + ry * MH * 0.42), 40)
    _letter(p, "Ривеллон", QPointF(MW * 0.2, MH * 0.13), 96, spacing=8)
    sw = QPainterPath()   # a pen flourish under the title
    sw.moveTo(MW * 0.09, MH * 0.18)
    sw.cubicTo(MW * 0.16, MH * 0.16, MW * 0.24, MH * 0.205, MW * 0.31, MH * 0.18)
    p.setPen(QPen(QColor(*INK, 200), 4, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawPath(sw)
    _compass(p, QPointF(MW * 0.9, MH * 0.8), MH * 0.085)
    p.end()
    _cache = img
    return img


def town(fx: float, fy: float) -> QPointF:
    return QPointF(fx * MW, fy * MH)


def _tower(p: QPainter, c: QPointF):
    """A little keep drawn in ink, the way old maps mark a town."""
    s = 16
    body = QPainterPath()
    body.addRect(QRectF(c.x() - s * 0.7, c.y() - s * 1.2, s * 1.4, s * 1.2))
    p.setPen(QPen(QColor(*INK), 2.4))
    p.setBrush(QColor(168, 136, 92))
    p.drawPath(body)
    for k in range(3):   # battlements
        x = c.x() - s * 0.7 + k * s * 0.55
        p.drawRect(QRectF(x, c.y() - s * 1.5, s * 0.3, s * 0.3))
    p.drawLine(QPointF(c.x(), c.y() - s * 0.6), QPointF(c.x(), c.y()))
