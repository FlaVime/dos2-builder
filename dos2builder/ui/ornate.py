"""Painted ornaments in the manner of the Divinity: Original Sin 2 interface.

One visual language everywhere: a thin bronze rim with a bevel (lit on top, dark below), clipped corners
with small bronze caps, a grainy dark body like the game's panels, and a pointed title plate on top.
"""
from __future__ import annotations

import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import QFrame, QGroupBox, QWidget

GOLD = QColor(214, 178, 106)
GOLD_DIM = QColor(112, 86, 50)
BRONZE_LIT = QColor(201, 164, 101)
BRONZE_DARK = QColor(74, 55, 30)
SOURCE = QColor(92, 207, 230)

_grain: QPixmap | None = None


def grain() -> QPixmap:
    """A tile of soft noise: the stone-and-leather grit of the game's panels."""
    global _grain
    if _grain is None:
        size = 160
        img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        rnd = random.Random(11)
        for _ in range(size * size // 3):
            x, y = rnd.randrange(size), rnd.randrange(size)
            if rnd.random() < 0.5:
                img.setPixelColor(x, y, QColor(255, 236, 200, rnd.randrange(4, 13)))
            else:
                img.setPixelColor(x, y, QColor(0, 0, 0, rnd.randrange(12, 34)))
        _grain = QPixmap.fromImage(img)
    return _grain


def _chamfered(r: QRectF, c: float) -> QPainterPath:
    path = QPainterPath()
    path.moveTo(r.left() + c, r.top())
    path.lineTo(r.right() - c, r.top())
    path.lineTo(r.right(), r.top() + c)
    path.lineTo(r.right(), r.bottom() - c)
    path.lineTo(r.right() - c, r.bottom())
    path.lineTo(r.left() + c, r.bottom())
    path.lineTo(r.left(), r.bottom() - c)
    path.lineTo(r.left(), r.top() + c)
    path.closeSubpath()
    return path


def _diamond(c: QPointF, d: float) -> QPainterPath:
    path = QPainterPath()
    path.moveTo(c.x(), c.y() - d)
    path.lineTo(c.x() + d, c.y())
    path.lineTo(c.x(), c.y() + d)
    path.lineTo(c.x() - d, c.y())
    path.closeSubpath()
    return path


def corner(p: QPainter, x: float, y: float, sx: int, sy: int, size: float = 14):
    """Bronze corner cap: an L bracket with a stud, mirrored by (sx, sy) for each corner."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(x, y)
    p.scale(sx, sy)
    bracket = QPainterPath()
    bracket.moveTo(0, size)
    bracket.lineTo(0, 3)
    bracket.lineTo(3, 0)
    bracket.lineTo(size, 0)
    p.setPen(QPen(QColor(0, 0, 0, 160), 3.2))
    p.drawPath(bracket)
    p.setPen(QPen(BRONZE_LIT, 1.4))
    p.drawPath(bracket)
    p.setPen(QPen(QColor(30, 20, 10), 0.8))
    p.setBrush(GOLD)
    p.drawPath(_diamond(QPointF(size * 0.32, size * 0.32), size * 0.16))
    p.restore()


def frame(p: QPainter, r: QRectF, radius: float = 4, glow: float = 0.0, corners: bool = True):
    """Dark grainy body inside a bevelled bronze rim. glow 0..1 lights the rim (hover, selection)."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    c = max(3.0, min(7.0, radius + 2))
    outer = _chamfered(r.adjusted(0.5, 0.5, -0.5, -0.5), c)
    body = QLinearGradient(r.topLeft(), r.bottomLeft())
    body.setColorAt(0, QColor(33, 26, 20, 240))
    body.setColorAt(1, QColor(17, 13, 10, 244))
    p.fillPath(outer, body)
    p.fillPath(outer, QBrush(grain()))
    # rim: lit from above like brushed bronze
    rim = QLinearGradient(r.topLeft(), r.bottomLeft())
    lit = QColor(BRONZE_LIT)
    if glow:
        lit = QColor(int(201 + 40 * glow), int(164 + 46 * glow), int(101 + 50 * glow))
    rim.setColorAt(0, lit)
    rim.setColorAt(0.5, QColor(int(lit.red() * 0.62), int(lit.green() * 0.6), int(lit.blue() * 0.55)))
    rim.setColorAt(1, BRONZE_DARK)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(0, 0, 0, 200), 3))
    p.drawPath(outer)
    p.setPen(QPen(QBrush(rim), 1.3))
    p.drawPath(outer)
    p.setPen(QPen(QColor(214, 178, 106, 34 + int(50 * glow)), 1))
    p.drawPath(_chamfered(r.adjusted(4, 4, -4, -4), max(1.0, c - 2)))
    if glow:
        halo = QColor(232, 200, 130, int(70 * glow))
        p.setPen(QPen(halo, 3))
        p.drawPath(_chamfered(r.adjusted(-1, -1, 1, 1), c + 0.5))
    if corners:
        s = 12
        corner(p, r.left() + 1.5, r.top() + 1.5, 1, 1, s)
        corner(p, r.right() - 1.5, r.top() + 1.5, -1, 1, s)
        corner(p, r.left() + 1.5, r.bottom() - 1.5, 1, -1, s)
        corner(p, r.right() - 1.5, r.bottom() - 1.5, -1, -1, s)
    p.restore()


def banner(p: QPainter, cx: float, cy: float, text: str, font_family: str, max_w: float = 10_000) -> QRectF:
    """Pointed title plate centered at (cx, cy), the way the game titles its panels."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    f = QFont(font_family)
    f.setPointSizeF(10.5)
    f.setBold(True)
    f.setLetterSpacing(QFont.AbsoluteSpacing, 1.6)
    f.setCapitalization(QFont.AllUppercase)
    fm = QFontMetricsF(f)
    tw = min(fm.horizontalAdvance(text), max_w - 70)
    h = 23.0
    w = tw + 52
    r = QRectF(cx - w / 2, cy - h / 2, w, h)
    tip = 11
    plate = QPainterPath()
    plate.moveTo(r.left(), cy)
    plate.lineTo(r.left() + tip, r.top())
    plate.lineTo(r.right() - tip, r.top())
    plate.lineTo(r.right(), cy)
    plate.lineTo(r.right() - tip, r.bottom())
    plate.lineTo(r.left() + tip, r.bottom())
    plate.closeSubpath()
    fill = QLinearGradient(r.topLeft(), r.bottomLeft())
    fill.setColorAt(0, QColor(52, 40, 27))
    fill.setColorAt(1, QColor(22, 16, 11))
    p.fillPath(plate, fill)
    rim = QLinearGradient(r.topLeft(), r.bottomLeft())
    rim.setColorAt(0, BRONZE_LIT)
    rim.setColorAt(1, BRONZE_DARK)
    p.setPen(QPen(QColor(0, 0, 0, 190), 3))
    p.drawPath(plate)
    p.setPen(QPen(QBrush(rim), 1.2))
    p.drawPath(plate)
    p.setPen(Qt.NoPen)
    p.setBrush(GOLD)
    p.drawPath(_diamond(QPointF(r.left() + 6, cy), 2.6))
    p.drawPath(_diamond(QPointF(r.right() - 6, cy), 2.6))
    p.setFont(f)
    p.setPen(QColor(0, 0, 0, 200))
    tr = QRectF(r.left() + 24, r.top(), w - 48, h)
    elided = fm.elidedText(text, Qt.ElideRight, tw + 2)
    p.drawText(tr.translated(0, 1.2), Qt.AlignCenter, elided)
    p.setPen(QColor(236, 210, 150))
    p.drawText(tr, Qt.AlignCenter, elided)
    p.restore()
    return r


def divider(p: QPainter, x1: float, x2: float, y: float):
    """Fading bronze rule with a stud in the middle, used under section titles."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    mid = (x1 + x2) / 2
    g = QLinearGradient(QPointF(x1, y), QPointF(x2, y))
    g.setColorAt(0, QColor(201, 164, 101, 0))
    g.setColorAt(0.5, QColor(201, 164, 101, 200))
    g.setColorAt(1, QColor(201, 164, 101, 0))
    p.setPen(QPen(g, 1))
    p.drawLine(QPointF(x1, y), QPointF(x2, y))
    p.setPen(Qt.NoPen)
    p.setBrush(GOLD)
    p.drawPath(_diamond(QPointF(mid, y), 3.5))
    p.restore()


class OrnateFrame(QFrame):
    """QFrame with the painted panel as background."""

    def __init__(self, parent=None, corners: bool = True):
        super().__init__(parent)
        self._corners = corners
        self.setAttribute(Qt.WA_StyledBackground, False)

    def paintEvent(self, e):
        p = QPainter(self)
        frame(p, QRectF(self.rect()), corners=self._corners)
        p.end()


class Panel(QGroupBox):
    """A titled panel: bronze frame with the title on a pointed plate across its top edge."""

    TOP = 12

    def paintEvent(self, e):
        from . import theme
        p = QPainter(self)
        frame(p, QRectF(self.rect()).adjusted(0, self.TOP, 0, 0))
        if self.title():
            banner(p, self.width() / 2, self.TOP + 0.5, self.title(), theme.FONT_FAMILY, self.width())
        p.end()


_leather: QPixmap | None = None


def leather() -> QPixmap:
    """Dark tanned leather, made once: mottled at two scales, with fine pores and a few worn, lighter patches."""
    global _leather
    if _leather is None:
        from PIL import Image, ImageChops, ImageFilter
        size = (1920, 1200)

        def noise(cells, sigma, blur=0):
            n = Image.effect_noise(cells, sigma).resize(size, Image.BICUBIC)
            return n.filter(ImageFilter.GaussianBlur(blur)) if blur else n

        mott = Image.blend(noise((16, 10), 70, 8), noise((70, 44), 60, 2), 0.4)
        base = Image.composite(Image.new("RGB", size, (46, 33, 23)), Image.new("RGB", size, (19, 13, 9)), mott)
        worn = noise((9, 6), 90, 30).point(lambda v: max(0, v - 150) * 3)
        base = Image.composite(Image.new("RGB", size, (66, 48, 32)), base, worn.point(lambda v: v // 3))
        pores = Image.effect_noise(size, 50).filter(ImageFilter.GaussianBlur(0.7))
        pores = pores.point(lambda v: 255 if v < 92 else 0).filter(ImageFilter.GaussianBlur(0.6))
        base = Image.composite(Image.new("RGB", size, (10, 7, 5)), base, pores.point(lambda v: v // 3))
        crease = ImageChops.difference(noise((40, 25), 80, 3), noise((40, 25), 80, 3))
        crease = crease.point(lambda v: 255 if v < 6 else 0).filter(ImageFilter.GaussianBlur(1.2))
        base = Image.composite(Image.new("RGB", size, (8, 5, 4)), base, crease.point(lambda v: v // 7))
        img = QImage(base.convert("RGBA").tobytes("raw", "RGBA"), size[0], size[1], QImage.Format_RGBA8888).copy()
        _leather = QPixmap.fromImage(img)
    return _leather


def tooled_border(p: QPainter, r: QRectF):
    """Blind tooling pressed into the leather along the window edge: a pressed groove with a lit lip."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(Qt.NoBrush)
    for inset in (10, 17):
        rr = r.adjusted(inset, inset, -inset, -inset)
        p.setPen(QPen(QColor(0, 0, 0, 150), 1.6))
        p.drawRect(rr)
        p.setPen(QPen(QColor(150, 112, 70, 38), 1))
        p.drawRect(rr.translated(0.8, 1))
    s = 34
    for sx, sy, x, y in ((1, 1, r.left() + 17, r.top() + 17), (-1, 1, r.right() - 17, r.top() + 17),
                         (1, -1, r.left() + 17, r.bottom() - 17), (-1, -1, r.right() - 17, r.bottom() - 17)):
        p.save()
        p.translate(x, y)
        p.scale(sx, sy)
        curl = QPainterPath()
        curl.moveTo(0, s)
        curl.cubicTo(0, s * 0.35, s * 0.35, 0, s, 0)
        curl.moveTo(s * 0.18, s * 0.62)
        curl.cubicTo(s * 0.18, s * 0.3, s * 0.3, s * 0.18, s * 0.62, s * 0.18)
        p.setPen(QPen(QColor(0, 0, 0, 140), 1.6))
        p.drawPath(curl)
        p.setPen(QPen(QColor(150, 112, 70, 40), 1))
        p.drawPath(curl.translated(0.8, 1))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(201, 164, 101, 70))
        p.drawPath(_diamond(QPointF(s * 0.32, s * 0.32), 3.2))
        p.restore()
    p.restore()


class Vignette(QWidget):
    """Window background: dark leather with a tooled border, lit warmly from above, near black at the edges."""

    _cache: QPixmap | None = None

    def resizeEvent(self, e):
        self._cache = None
        super().resizeEvent(e)

    def paintEvent(self, e):
        if self._cache is None or self._cache.size() != self.size():
            pm = QPixmap(self.size())
            q = QPainter(pm)
            q.setRenderHint(QPainter.SmoothPixmapTransform)
            r = QRectF(pm.rect())
            q.drawPixmap(r, leather(), QRectF(leather().rect()))
            g = QRadialGradient(QPointF(r.width() * 0.55, r.height() * 0.22), max(r.width(), r.height()) * 0.85)
            g.setColorAt(0, QColor(255, 196, 130, 22))
            g.setColorAt(0.5, QColor(0, 0, 0, 40))
            g.setColorAt(1, QColor(0, 0, 0, 175))
            q.fillRect(r, g)
            tooled_border(q, r)
            q.end()
            self._cache = pm
        p = QPainter(self)
        p.drawPixmap(0, 0, self._cache)
        p.end()
