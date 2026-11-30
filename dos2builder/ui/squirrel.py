"""The Squirrel Knight (a Definitive Edition bonus portrait), drawn and animated by hand.

Used as the loading indicator while a save is read, as a small greeter on the empty screen, and as the
herald of app updates.
"""
from __future__ import annotations

import math
import random

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, QSequentialAnimationGroup,
                            Qt, QTimer, QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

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
    """The knight in a round window. Every part is drawn once into a picture (glow, rings, portrait); a frame
    only moves and turns those pictures, so 60 frames a second cost little."""
    clicked = Signal()

    def __init__(self, size: int = 150, period_ms: int = 2600, parent=None, herald: bool = False):
        super().__init__(parent)
        self.herald = herald   # the herald sits in a still gilded badge and hops now and then
        self.setFixedSize(size, size)
        self.t = 0.0
        self._layers = None
        self._still = False
        self.anim = QVariantAnimation(self)   # Qt's animation clock: about 60 Hz, in step with the screen
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(period_ms)
        self.anim.setLoopCount(-1)
        self.anim.valueChanged.connect(self._tick)
        self.setCursor(Qt.PointingHandCursor)

    def _tick(self, v):
        self.t = float(v)
        if self.herald and self.t >= 0.2:   # between hops nothing moves: draw the still frame once
            if self._still:
                return
            self._still = True
        else:
            self._still = False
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

    # ---------- pictures drawn once ---------------------------------------------------------------
    def _canvas(self, dpr: float) -> QPixmap:
        pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        return pm

    def _build(self, dpr: float) -> dict:
        s = self.width()
        c = QPointF(s / 2, s / 2)
        ring = s * 0.43
        r = ring - 13
        layers = {"dpr": dpr, "r": r}

        base = self._canvas(dpr)
        p = QPainter(base)
        p.setRenderHint(QPainter.Antialiasing)
        glow = QRadialGradient(c, s / 2)
        glow.setColorAt(0.55, QColor(209, 170, 94, 60))
        glow.setColorAt(1, QColor(209, 170, 94, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, s / 2, s / 2)
        if self.herald:
            self._herald_ring(p, c, ring)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(24, 18, 13))
        p.drawEllipse(c, r, r)
        p.end()
        layers["base"] = base

        if not self.herald:
            outer = self._canvas(dpr)   # rune ring: dashes plus four diamonds
            p = QPainter(outer)
            p.setRenderHint(QPainter.Antialiasing)
            pen = QPen(QColor(theme.GOLD), 1.6)
            pen.setDashPattern([2, 5])
            p.setPen(pen)
            p.drawEllipse(c, ring, ring)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.GOLD_HI))
            for k in range(4):
                p.save()
                p.translate(c)
                p.rotate(k * 90)
                d = QPainterPath()
                d.moveTo(0, -ring - 5)
                d.lineTo(4, -ring)
                d.lineTo(0, -ring + 5)
                d.lineTo(-4, -ring)
                d.closeSubpath()
                p.drawPath(d)
                p.restore()
            p.end()
            inner = self._canvas(dpr)   # thin counter-rotating ring
            p = QPainter(inner)
            p.setRenderHint(QPainter.Antialiasing)
            pen = QPen(QColor(209, 170, 94, 110), 1)
            pen.setDashPattern([10, 6])
            p.setPen(pen)
            p.drawEllipse(c, ring - 9, ring - 9)
            p.end()
            layers["outer"], layers["inner"] = outer, inner

        # the portrait, scaled once; wider than the window so tilt and bob never show an edge
        src = icons.portrait(KEY)
        if not src.isNull():
            w = 2 * r * 1.3
            h = src.height() * w / src.width()
            pm = src.scaled(int(w * dpr), int(h * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pm.setDevicePixelRatio(dpr)
            layers["portrait"] = pm
            layers["pw"], layers["ph"] = w, h
        clip = QPainterPath()
        clip.addEllipse(c, r, r)
        layers["clip"] = clip
        return layers

    # ---------- a frame -----------------------------------------------------------------------
    def paintEvent(self, e):
        dpr = self.devicePixelRatioF()
        if self._layers is None or self._layers["dpr"] != dpr:
            self._layers = self._build(dpr)
        L = self._layers
        s = self.width()
        c = QPointF(s / 2, s / 2)
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(0, 0, L["base"])
        if not self.herald:
            for key, turn in (("outer", self.t * 360), ("inner", -self.t * 216)):
                p.save()
                p.translate(c)
                p.rotate(turn)
                p.translate(-c)
                p.drawPixmap(0, 0, L[key])
                p.restore()
        if self.herald:   # a quick hop in the first fifth of the period, then still
            h = self.t / 0.2
            bob = -math.sin(h * math.pi) * s * 0.07 if h < 1 else 0.0
            tilt = math.sin(h * 2 * math.pi) * 5 if h < 1 else 0.0
        else:
            bob = math.sin(self.t * 2 * math.pi * 2) * s * 0.025
            tilt = math.sin(self.t * 2 * math.pi) * 4
        if "portrait" in L:
            p.save()
            p.setRenderHint(QPainter.Antialiasing)
            p.setClipPath(L["clip"])
            p.translate(c.x(), c.y() + bob)
            p.rotate(tilt)
            p.drawPixmap(QRectF(-L["pw"] / 2, -L["r"] * 1.2, L["pw"], L["ph"]), L["portrait"],
                         QRectF(L["portrait"].rect()))
            p.restore()
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(theme.GOLD), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, L["r"], L["r"])
        p.end()

    def _herald_ring(self, p: QPainter, c: QPointF, ring: float):
        """A still gilded ring with eight studs: a herald's badge, not the spinning loader."""
        p.setPen(QPen(QColor(theme.GOLD), 2.2))
        p.setBrush(QColor(20, 15, 10))
        p.drawEllipse(c, ring, ring)
        p.setPen(QPen(QColor(112, 86, 50), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, ring - 5, ring - 5)
        p.setPen(Qt.NoPen)
        for k in range(8):
            a = k * math.pi / 4
            big = k % 2 == 0
            p.setBrush(QColor(theme.GOLD_HI if big else theme.GOLD))
            d = 2.4 if big else 1.6
            p.drawEllipse(QPointF(c.x() + math.cos(a) * (ring - 2.5), c.y() + math.sin(a) * (ring - 2.5)), d, d)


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


class _Scroll(QWidget):
    """A parchment scroll unrolled to the left: a wooden rod at its left edge, the text uncovered behind it."""

    ROD = 14

    def paintEvent(self, e):
        w, h = self.width(), self.height()
        if w < 4:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        paper = QRectF(self.ROD / 2, 6, w - self.ROD / 2, h - 12)
        g = QLinearGradient(0, paper.top(), 0, paper.bottom())
        g.setColorAt(0, QColor(232, 214, 168))
        g.setColorAt(0.5, QColor(222, 200, 150))
        g.setColorAt(1, QColor(196, 168, 110))
        p.setPen(QPen(QColor(120, 88, 48), 1))
        p.setBrush(g)
        p.drawRect(paper)
        # the paper darkens where it curls onto the rod
        curl = QLinearGradient(paper.left(), 0, paper.left() + 26, 0)
        curl.setColorAt(0, QColor(90, 60, 25, 120))
        curl.setColorAt(1, QColor(90, 60, 25, 0))
        p.fillRect(QRectF(paper.left(), paper.top(), 26, paper.height()), curl)
        # wooden rod with gold caps
        wood = QLinearGradient(0, 0, self.ROD, 0)
        wood.setColorAt(0, QColor(70, 42, 20))
        wood.setColorAt(0.45, QColor(140, 92, 48))
        wood.setColorAt(1, QColor(58, 34, 16))
        p.setPen(Qt.NoPen)
        p.setBrush(wood)
        p.drawRoundedRect(QRectF(1, 4, self.ROD - 2, h - 8), 4, 4)
        p.setBrush(QColor(theme.GOLD))
        for y in (0, h - 7):
            p.drawRoundedRect(QRectF(0, y, self.ROD, 7), 3, 3)
        p.end()


class SquirrelHerald(QWidget):
    """News about updates: the knight pops up from the bottom edge of the window and unrolls a scroll."""

    W, H = 470, 128
    KNIGHT = 112
    INK = "#3b2712"

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setFixedSize(self.W, self.H)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.full = self.W - self.KNIGHT // 2 - 8     # the scroll's right end hides behind the knight
        self.scroll = _Scroll(self)
        self.content = QWidget(self.scroll)
        self.content.setFixedSize(self.full, self.H - 24)
        col = QVBoxLayout(self.content)
        col.setContentsMargins(_Scroll.ROD + 14, 6, self.KNIGHT // 2 + 14, 6)
        col.setSpacing(6)
        col.addStretch()
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setStyleSheet(f"color: {self.INK}; font-size: 12pt; background: transparent;")
        col.addWidget(self.label)
        buttons = QHBoxLayout()
        ink = ("QPushButton {{ background: transparent; border: 1px solid rgba(59,39,18,0.45); border-radius: 2px;"
               " padding: 3px 14px; color: {c}; font-weight: {w}; }}"
               " QPushButton:hover {{ background: rgba(120,40,20,0.12); border-color: {c}; }}")
        self.action = QPushButton()
        self.action.setStyleSheet(ink.format(c="#7a2116", w=700))
        self.action.setCursor(Qt.PointingHandCursor)
        self.action.clicked.connect(self._run)
        self.later = QPushButton("Позже")
        self.later.setStyleSheet(ink.format(c="#6b5434", w=400))
        self.later.setCursor(Qt.PointingHandCursor)
        self.later.clicked.connect(self.hide_away)
        buttons.addWidget(self.action)
        buttons.addWidget(self.later)
        buttons.addStretch()
        col.addLayout(buttons)
        col.addStretch()

        self.knight = SquirrelKnight(self.KNIGHT, 3400, self, herald=True)
        self.knight.setToolTip("Белка‑рыцарь. Нажмите, чтобы отпустить")
        self.knight.clicked.connect(self.hide_away)

        # coming: pop up, then unroll. Leaving: roll up, then duck down.
        self.come = QSequentialAnimationGroup(self)
        self.come_peek = QPropertyAnimation(self.knight, b"pos", self.come)
        self.come_peek.setDuration(520)
        self.come_peek.setEasingCurve(QEasingCurve.OutBack)
        self.come_open = QVariantAnimation(self.come)
        self.come_open.setDuration(560)
        self.come_open.setEasingCurve(QEasingCurve.OutCubic)
        self.come_open.setStartValue(0.0)
        self.come_open.setEndValue(1.0)
        self.come_open.valueChanged.connect(self._set_open)
        self.come.addAnimation(self.come_peek)
        self.come.addAnimation(self.come_open)

        self.go = QSequentialAnimationGroup(self)
        self.go_close = QVariantAnimation(self.go)
        self.go_close.setDuration(260)
        self.go_close.setEasingCurve(QEasingCurve.InCubic)
        self.go_close.setEndValue(0.0)
        self.go_close.valueChanged.connect(self._set_open)
        self.go_duck = QPropertyAnimation(self.knight, b"pos", self.go)
        self.go_duck.setDuration(300)
        self.go_duck.setEasingCurve(QEasingCurve.InBack)
        self.go.addAnimation(self.go_close)
        self.go.addAnimation(self.go_duck)
        self.go.finished.connect(self.hide)

        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.hide_away)
        self._cb = None
        self._set_open(0.0)
        self.hide()

    def _set_open(self, v):
        w = max(0, int(self.full * float(v)))
        self.scroll.setGeometry(self.full - w, 12, w, self.H - 24)
        self.content.move(w - self.full, 0)   # anchored right: the text is uncovered, not squeezed

    def _down(self) -> QPoint:
        return QPoint(self.W - self.KNIGHT, self.H + 4)

    def _up(self) -> QPoint:
        return QPoint(self.W - self.KNIGHT, (self.H - self.KNIGHT) // 2)

    def _spot(self) -> QPoint:
        par = self.parentWidget().rect()
        return QPoint(par.width() - self.W - 14, par.height() - self.H)

    def say(self, text: str, action: str = "", callback=None, ms: int = 0):
        """Come with the news (or just rewrite the scroll if already here). ms > 0: leave by itself."""
        self.label.setText(text)
        self.action.setVisible(bool(action))
        self.later.setVisible(bool(action))
        self.action.setText(action)
        self._cb = callback
        self.timer.stop()
        if ms:
            self.timer.start(ms)
        if self.isVisible() and self.go.state() != QSequentialAnimationGroup.Running:
            return
        self.go.stop()
        self.move(self._spot())
        start = self.knight.pos() if self.isVisible() else self._down()
        if not self.isVisible():
            self._set_open(0.0)
        self.come_peek.setStartValue(start)
        self.come_peek.setEndValue(self._up())
        self.come_open.setStartValue(self.scroll.width() / self.full)
        self.show()
        self.raise_()
        self.come.start()

    def hide_away(self):
        if not self.isVisible() or self.go.state() == QSequentialAnimationGroup.Running:
            return
        self.timer.stop()
        self.come.stop()
        self.go_close.setStartValue(self.scroll.width() / self.full)
        self.go_duck.setStartValue(self.knight.pos())
        self.go_duck.setEndValue(self._down())
        self.go.start()

    def _run(self):
        if self._cb:
            self._cb()

    def reposition(self):
        if self.isVisible():
            self.move(self._spot())
