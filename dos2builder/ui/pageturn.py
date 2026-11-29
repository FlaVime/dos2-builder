"""Book motions: a leaf turning over between tabs, and a leather cover that opens when the app starts.

The turn is drawn from two snapshots. The fold is a slanted line sweeping across; the part of the old page past
the fold is mirrored over it as the leaf's back, shaded towards the crease, and casts a soft shadow on the
new page underneath.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QPolygonF, QRadialGradient, QTransform)
from PySide6.QtWidgets import QWidget

from . import ornate, theme

BACK = QColor(44, 34, 24)   # the reverse of a leaf: plain dark vellum


def _mirrored(pm: QPixmap) -> QPixmap:
    img = pm.toImage().mirrored(True, False)
    out = QPixmap.fromImage(img)
    out.setDevicePixelRatio(pm.devicePixelRatio())
    return out


class _Overlay(QWidget):
    done = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setGeometry(parent.rect())
        self.t = 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(self.finish)

    def _step(self, v):
        self.t = float(v)
        self.update()

    def run(self, ms: int, curve=QEasingCurve.InOutCubic):
        self.anim.setDuration(ms)
        self.anim.setEasingCurve(curve)
        self.show()
        self.raise_()
        self.anim.start()

    def finish(self):
        if self.isVisible():
            self.anim.stop()
            self.hide()
            self.done.emit()
            self.close()

    def mousePressEvent(self, e):
        self.finish()   # a click never waits for an animation


class PageTurn(_Overlay):
    """Only the old leaf is painted; the live new page shows through underneath, already filled in."""

    def __init__(self, parent: QWidget, old: QPixmap, forward: bool = True, ms: int = 620):
        super().__init__(parent)
        self.forward = forward
        self.old = old if forward else _mirrored(old)
        self.run(ms)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        w, h = float(self.width()), float(self.height())
        if not self.forward:   # turning back: the same motion, mirrored
            p.translate(w, 0)
            p.scale(-1, 1)
        turn_page(p, w, h, self.old, None, self.t)
        p.end()


def turn_page(p: QPainter, w: float, h: float, old: QPixmap, new: QPixmap | None, t: float):
    """Draw the leaf `old` turned over by t (0..1) on top of `new`, lifted from the lower right corner."""
    base = w * (1.04 - 1.42 * t)
    xb = base                                   # fold at the bottom edge
    xt = base + w * 0.2 * (1 - 0.55 * t)        # fold at the top: the corner leads, so the crease slants
    big = w * 3
    left = QPolygonF([QPointF(-big, 0), QPointF(xt, 0), QPointF(xb, h), QPointF(-big, h)])
    right = QPolygonF([QPointF(xt, 0), QPointF(big, 0), QPointF(big, h), QPointF(xb, h)])
    page = QRectF(0, 0, w, h)
    lpath, rpath, ppath = QPainterPath(), QPainterPath(), QPainterPath()
    lpath.addPolygon(left)
    rpath.addPolygon(right)
    ppath.addRect(page)
    if new is not None:
        p.drawPixmap(QPointF(0, 0), new)
    # old page stays left of the crease
    p.save()
    p.setClipPath(lpath.intersected(ppath))
    p.drawPixmap(QPointF(0, 0), old)
    p.restore()
    dx, dy = xt - xb, -h
    ln = math.hypot(dx, dy)
    ux, uy = dx / ln, dy / ln
    nx, ny = -uy, ux                            # normal pointing into the turned-away side
    mid = QPointF((xt + xb) / 2, h / 2)
    # shadow the lifted leaf casts on the new page
    sh = QLinearGradient(mid, QPointF(mid.x() + nx * 46, mid.y() + ny * 46))
    sh.setColorAt(0, QColor(0, 0, 0, 150))
    sh.setColorAt(1, QColor(0, 0, 0, 0))
    p.fillPath(rpath.intersected(ppath), sh)
    # the leaf's back: the part past the crease, mirrored over it
    refl = QTransform(2 * ux * ux - 1, 2 * ux * uy, 2 * ux * uy, 2 * uy * uy - 1, 0, 0)
    tr = QTransform.fromTranslate(-xb, -h) * refl * QTransform.fromTranslate(xb, h)
    p.save()
    p.setTransform(tr, True)
    clip = rpath.intersected(ppath)
    p.setClipPath(clip)
    p.drawPixmap(QPointF(0, 0), old)
    p.fillPath(clip, QColor(BACK.red(), BACK.green(), BACK.blue(), 228))
    p.fillPath(clip, QBrush(ornate.grain()))
    shade = QLinearGradient(mid, QPointF(mid.x() + nx * w * 0.5, mid.y() + ny * w * 0.5))
    shade.setColorAt(0, QColor(255, 236, 200, 40))       # light catches the crease
    shade.setColorAt(0.12, QColor(255, 236, 200, 0))
    shade.setColorAt(1, QColor(0, 0, 0, 120))
    p.fillPath(clip, shade)
    p.setPen(QPen(QColor(201, 164, 101, 110), 1.2))       # the gilt page edge
    p.setBrush(Qt.NoBrush)
    p.drawPath(clip)
    p.restore()
    # where the leaf rests on the old page, a thin contact shadow along its outer edge
    if xt < w:
        p.save()
        p.setClipPath(lpath.intersected(ppath))
        p.setPen(QPen(QColor(0, 0, 0, 70), 6))
        p.drawLine(tr.map(QPointF(w, 0)), tr.map(QPointF(w, h)))
        p.restore()


class Crossfade(_Overlay):
    def __init__(self, parent: QWidget, old: QPixmap, ms: int = 260):
        super().__init__(parent)
        self.old = old
        self.run(ms, QEasingCurve.OutCubic)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setOpacity(1 - self.t)
        p.drawPixmap(QPointF(0, 0), self.old)
        p.end()


def paint_cover(p: QPainter, w: float, h: float):
    """Leather cover of the hero book: tooled bronze frame, a Source gem, the title stamped in gold."""
    p.setRenderHint(QPainter.Antialiasing)
    g = QRadialGradient(QPointF(w * 0.5, h * 0.42), max(w, h) * 0.75)
    g.setColorAt(0, QColor(74, 44, 30))
    g.setColorAt(0.6, QColor(44, 25, 17))
    g.setColorAt(1, QColor(18, 10, 7))
    p.fillRect(QRectF(0, 0, w, h), g)
    for _ in range(2):
        p.fillRect(QRectF(0, 0, w, h), QBrush(ornate.grain()))
    m = min(w, h) * 0.05
    outer = QRectF(m, m, w - 2 * m, h - 2 * m)
    for k, a in ((0, 220), (10, 120)):
        r = outer.adjusted(k, k, -k, -k)
        p.setPen(QPen(QColor(0, 0, 0, 160), 4))
        p.setBrush(Qt.NoBrush)
        p.drawRect(r)
        p.setPen(QPen(QColor(201, 164, 101, a), 1.6))
        p.drawRect(r)
    for sx, sy, x, y in ((1, 1, outer.left(), outer.top()), (-1, 1, outer.right(), outer.top()),
                         (1, -1, outer.left(), outer.bottom()), (-1, -1, outer.right(), outer.bottom())):
        ornate.corner(p, x + sx * 4, y + sy * 4, sx, sy, min(w, h) * 0.07)
    c = QPointF(w / 2, h * 0.4)
    r = min(w, h) * 0.07
    gem = QRadialGradient(QPointF(c.x() - r * 0.3, c.y() - r * 0.3), r * 1.4)
    gem.setColorAt(0, QColor("#d8fbff"))
    gem.setColorAt(0.35, QColor(theme.SOURCE))
    gem.setColorAt(1, QColor("#0d3b48"))
    halo = QRadialGradient(c, r * 3)
    halo.setColorAt(0, QColor(92, 207, 230, 70))
    halo.setColorAt(1, QColor(92, 207, 230, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(halo)
    p.drawEllipse(c, r * 3, r * 3)
    diamond = QPainterPath()
    diamond.moveTo(c.x(), c.y() - r * 1.3)
    diamond.lineTo(c.x() + r, c.y())
    diamond.lineTo(c.x(), c.y() + r * 1.3)
    diamond.lineTo(c.x() - r, c.y())
    diamond.closeSubpath()
    p.setBrush(gem)
    p.setPen(QPen(QColor(201, 164, 101), 3))
    p.drawPath(diamond)
    ornate.divider(p, w * 0.3, w * 0.7, h * 0.56)
    f = QFont(theme.FONT_FAMILY)
    f.setPointSizeF(max(26.0, h / 16))
    f.setBold(True)
    f.setLetterSpacing(QFont.AbsoluteSpacing, 3)
    p.setFont(f)
    tr = QRectF(0, h * 0.58, w, h * 0.12)
    p.setPen(QColor(0, 0, 0, 200))
    p.drawText(tr.translated(0, 2.5), Qt.AlignCenter, "Книга героев")
    p.setPen(QColor(236, 210, 150))
    p.drawText(tr, Qt.AlignCenter, "Книга героев")
    f.setPointSizeF(max(12.0, h / 50))
    f.setBold(False)
    f.setItalic(True)
    f.setLetterSpacing(QFont.AbsoluteSpacing, 1)
    p.setFont(f)
    p.setPen(QColor(201, 164, 101, 200))
    p.drawText(QRectF(0, h * 0.7, w, h * 0.06), Qt.AlignCenter, "Планировщик билдов Divinity: Original Sin 2")


class BookCover(_Overlay):
    """Shown over the window at start: the cover rests a moment, then turns over like the first leaf."""

    def __init__(self, parent: QWidget, rest_ms: int = 650, turn_ms: int = 900):
        super().__init__(parent)
        dpr = parent.devicePixelRatioF()
        self.cover = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        self.cover.setDevicePixelRatio(dpr)
        self.cover.fill(Qt.black)
        q = QPainter(self.cover)
        paint_cover(q, self.width(), self.height())
        q.end()
        self.show()
        self.raise_()
        self._turn_ms = turn_ms
        QTimer.singleShot(rest_ms, self._go)

    def _go(self):
        if self.isVisible():
            self.run(self._turn_ms, QEasingCurve.InOutQuad)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        turn_page(p, float(self.width()), float(self.height()), self.cover, None, self.t)
        p.end()
