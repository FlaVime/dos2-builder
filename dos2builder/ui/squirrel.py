"""The Squirrel Knight (a Definitive Edition bonus portrait), drawn and animated by hand.

Used as the loading indicator while a save is read, and as a small greeter on the empty screen.
"""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from . import icons, theme

PHRASES = [
    "Белка‑рыцарь одобряет этот билд.",
    "Белка‑рыцарь напоминает: Одинокий волк не любит компанию.",
    "Белка‑рыцарь спрятала орех в ячейку памяти. Одну.",
    "Белка‑рыцарь знает, где Ифан прячет арбалет.",
    "Белка‑рыцарь советует не трогать бочки с маслом рядом с Пирокинетиком.",
    "Белка‑рыцарь проверила: физическая и магическая броня всё ещё разные.",
    "Белка‑рыцарь считает, что Телепортация решает всё.",
]
KEY = "Portrait_Animals_SquirrelKnight"


class SquirrelKnight(QWidget):
    clicked = Signal()

    def __init__(self, size: int = 150, period_ms: int = 2600, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.pm = icons.portrait(KEY)
        self.t = 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(period_ms)
        self.anim.setLoopCount(-1)
        self.anim.setEasingCurve(QEasingCurve.Linear)
        self.anim.valueChanged.connect(self._tick)
        self.setCursor(Qt.PointingHandCursor)

    def _tick(self, v):
        self.t = float(v)
        self.update()

    def start(self):
        self.anim.start()

    def stop(self):
        self.anim.stop()

    def showEvent(self, e):
        self.start()

    def hideEvent(self, e):
        self.stop()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        s = self.width()
        c = QPointF(s / 2, s / 2)
        ang = self.t * 360

        glow = QRadialGradient(c, s / 2)
        glow.setColorAt(0.55, QColor(209, 170, 94, 60))
        glow.setColorAt(1, QColor(209, 170, 94, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, s / 2, s / 2)

        # rotating rune ring: dashes plus four diamonds
        ring = s * 0.43
        p.save()
        p.translate(c)
        p.rotate(ang)
        pen = QPen(QColor(theme.GOLD), 1.6)
        pen.setDashPattern([2, 5])
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(0, 0), ring, ring)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.GOLD_HI))
        for k in range(4):
            p.save()
            p.rotate(k * 90)
            d = QPainterPath()
            d.moveTo(0, -ring - 5)
            d.lineTo(4, -ring)
            d.lineTo(0, -ring + 5)
            d.lineTo(-4, -ring)
            d.closeSubpath()
            p.drawPath(d)
            p.restore()
        p.restore()
        # counter-rotating thin inner ring
        p.save()
        p.translate(c)
        p.rotate(-ang * 0.6)
        pen = QPen(QColor(209, 170, 94, 110), 1)
        pen.setDashPattern([10, 6])
        p.setPen(pen)
        p.drawEllipse(QPointF(0, 0), ring - 9, ring - 9)
        p.restore()

        # the knight: gentle bob and tilt inside a round window
        r = ring - 13
        bob = math.sin(self.t * 2 * math.pi * 2) * s * 0.025
        tilt = math.sin(self.t * 2 * math.pi) * 4
        clip = QPainterPath()
        clip.addEllipse(c, r, r)
        p.save()
        p.setClipPath(clip)
        p.fillPath(clip, QColor(24, 18, 13))
        if not self.pm.isNull():
            p.translate(c.x(), c.y() + bob)
            p.rotate(tilt)
            src = QRectF(self.pm.rect())
            scale = (2 * r) / src.width() * 1.3   # wider than the window: tilt and bob never reveal an edge
            w, h = src.width() * scale, src.height() * scale
            p.drawPixmap(QRectF(-w / 2, -r * 1.2, w, h), self.pm, src)
        p.restore()
        p.setPen(QPen(QColor(theme.GOLD), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, r, r)
        p.end()


class LoadingOverlay(QWidget):
    """Dims its parent and shows the knight with a caption."""

    def __init__(self, parent: QWidget, text: str = "Белка‑рыцарь листает сохранение…"):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet("LoadingOverlay { background: rgba(12, 9, 7, 200); border-radius: 6px; }")
        v = QVBoxLayout(self)
        v.addStretch()
        self.knight = SquirrelKnight(150, 2200)
        v.addWidget(self.knight, 0, Qt.AlignHCenter)
        self.label = QLabel(text, alignment=Qt.AlignCenter)
        self.label.setStyleSheet(f"color: {theme.GOLD_HI}; font-size: 13pt; background: transparent;")
        v.addWidget(self.label)
        v.addStretch()
        self.hide()

    def show_over(self):
        self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()

    def resizeEvent(self, e):
        super().resizeEvent(e)


def random_phrase() -> str:
    return random.choice(PHRASES)
