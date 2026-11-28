"""Painted ornaments: a restrained nod to BG3 / Witcher UI on top of the Divinity palette.

One visual language everywhere: thin double gold rule, small diamond-and-curl corners, warm vignette.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame, QWidget

GOLD = QColor(209, 170, 94)
GOLD_DIM = QColor(110, 87, 52)


def corner(p: QPainter, x: float, y: float, sx: int, sy: int, size: float = 14):
    """Diamond with two curls, mirrored by (sx, sy) for each corner."""
    p.save()
    p.translate(x, y)
    p.scale(sx, sy)
    pen = QPen(GOLD, 1.2)
    p.setPen(pen)
    path = QPainterPath()
    path.moveTo(0, size)
    path.cubicTo(0, size * 0.4, size * 0.4, 0, size, 0)
    p.drawPath(path)
    d = size * 0.28
    diamond = QPainterPath()
    diamond.moveTo(d, 0)
    diamond.lineTo(d * 2, d)
    diamond.lineTo(d, d * 2)
    diamond.lineTo(0, d)
    diamond.closeSubpath()
    p.setBrush(GOLD)
    p.translate(size * 0.18, size * 0.18)
    p.drawPath(diamond)
    p.restore()


def frame(p: QPainter, r: QRectF, radius: float = 4, glow: float = 0.0, corners: bool = True):
    """Dark panel fill, double rule, ornate corners. glow 0..1 brightens the outer rule (hover)."""
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0, QColor(36, 28, 21, 235))
    g.setColorAt(1, QColor(20, 15, 11, 235))
    p.setBrush(g)
    outer = QColor(GOLD_DIM)
    if glow:
        outer = QColor(int(110 + (209 - 110) * glow), int(87 + (170 - 87) * glow), int(52 + (94 - 52) * glow))
    p.setPen(QPen(outer, 1.2))
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(209, 170, 94, 60), 1))
    p.drawRoundedRect(r.adjusted(4, 4, -4, -4), max(0, radius - 2), max(0, radius - 2))
    if corners:
        s = 13
        corner(p, r.left() + 2, r.top() + 2, 1, 1, s)
        corner(p, r.right() - 2, r.top() + 2, -1, 1, s)
        corner(p, r.left() + 2, r.bottom() - 2, 1, -1, s)
        corner(p, r.right() - 2, r.bottom() - 2, -1, -1, s)


def divider(p: QPainter, x1: float, x2: float, y: float):
    """—◆— rule used under section titles."""
    p.setRenderHint(QPainter.Antialiasing)
    mid = (x1 + x2) / 2
    g = QLinearGradient(QPointF(x1, y), QPointF(x2, y))
    g.setColorAt(0, QColor(209, 170, 94, 0))
    g.setColorAt(0.5, QColor(209, 170, 94, 200))
    g.setColorAt(1, QColor(209, 170, 94, 0))
    p.setPen(QPen(g, 1))
    p.drawLine(QPointF(x1, y), QPointF(x2, y))
    d = 3.5
    path = QPainterPath()
    path.moveTo(mid, y - d)
    path.lineTo(mid + d, y)
    path.lineTo(mid, y + d)
    path.lineTo(mid - d, y)
    path.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(GOLD)
    p.drawPath(path)


class OrnateFrame(QFrame):
    """QFrame with the painted ornate panel as background."""

    def __init__(self, parent=None, corners: bool = True):
        super().__init__(parent)
        self._corners = corners
        self.setAttribute(Qt.WA_StyledBackground, False)

    def paintEvent(self, e):
        p = QPainter(self)
        frame(p, QRectF(self.rect()), corners=self._corners)
        p.end()


class Vignette(QWidget):
    """Window background: warm light in the middle fading to near black at the edges."""

    def paintEvent(self, e):
        p = QPainter(self)
        r = self.rect()
        g = QRadialGradient(QPointF(r.width() * 0.55, r.height() * 0.35), max(r.width(), r.height()) * 0.75)
        g.setColorAt(0, QColor(34, 26, 20))
        g.setColorAt(0.6, QColor(20, 15, 11))
        g.setColorAt(1, QColor(9, 7, 5))
        p.fillRect(r, g)
        p.end()
