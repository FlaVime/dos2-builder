"""Tab bar in the manner of the game's character sheet.

Each tab is a bronze plate with an icon. A Source-blue lamp slides under the open tab, unspent points sit on
the tab as a small badge, and switching tabs turns the page like a leaf of an old book.
"""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QScrollArea, QStackedWidget, QToolTip, QVBoxLayout, QWidget

from . import ornate, theme
from .pageturn import Crossfade, PageTurn

ICON = 22
PAD = 22
GAP = 4
HEIGHT = 44


class TabBar(QWidget):
    clicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFixedHeight(HEIGHT + 6)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.tabs: list[dict] = []
        self.current = 0
        self.hover = -1
        self.lamp = QRectF()
        self.lamp_anim = QVariantAnimation(self)
        self.lamp_anim.setDuration(260)
        self.lamp_anim.setEasingCurve(QEasingCurve.OutCubic)
        self.lamp_anim.valueChanged.connect(self._lamp_step)

    def _font(self) -> QFont:
        f = QFont(theme.FONT_FAMILY)
        f.setPointSizeF(12)
        return f

    def add(self, text: str, pm: QPixmap):
        self.tabs.append({"text": text, "pm": pm, "badge": 0, "bad": False, "tip": ""})
        self.update()

    def rects(self) -> list[QRectF]:
        fm = QFontMetricsF(self._font())
        out, x = [], 0.0
        for t in self.tabs:
            w = PAD * 2 + ICON + 9 + fm.horizontalAdvance(t["text"])
            out.append(QRectF(x, 2, w, HEIGHT))
            x += w + GAP
        return out

    def sizeHint(self) -> QSize:
        r = self.rects()
        return QSize(int(r[-1].right()) + 2 if r else 0, HEIGHT + 6)

    def set_current(self, i: int, animate: bool = True):
        self.current = i
        target = self._lamp_for(i)
        self.lamp_anim.stop()
        if animate and not self.lamp.isNull():
            self.lamp_anim.setStartValue(self.lamp)
            self.lamp_anim.setEndValue(target)
            self.lamp_anim.start()
        else:
            self.lamp = target
        self.update()

    def _lamp_for(self, i: int) -> QRectF:
        rs = self.rects()
        if not rs:
            return QRectF()
        r = rs[i]
        return QRectF(r.left() + 14, r.bottom() - 2.5, r.width() - 28, 3)

    def _lamp_step(self, v):
        self.lamp = v
        self.update()

    def resizeEvent(self, e):
        if self.lamp_anim.state() != QVariantAnimation.Running:
            self.lamp = self._lamp_for(self.current)
        super().resizeEvent(e)

    def set_badge(self, i: int, n: int, bad: bool = False, tip: str = ""):
        t = self.tabs[i]
        if (t["badge"], t["bad"], t["tip"]) != (n, bad, tip):
            t.update(badge=n, bad=bad, tip=tip)
            self.update()

    def _at(self, pos) -> int:
        for i, r in enumerate(self.rects()):
            if r.contains(QPointF(pos)):
                return i
        return -1

    def mouseMoveEvent(self, e):
        i = self._at(e.position())
        if i != self.hover:
            self.hover = i
            self.update()
            tip = self.tabs[i]["tip"] if i >= 0 else ""
            if tip:
                QToolTip.showText(e.globalPosition().toPoint(), tip, self)
            else:
                QToolTip.hideText()

    def leaveEvent(self, e):
        self.hover = -1
        self.update()

    def mousePressEvent(self, e):
        i = self._at(e.position())
        if i >= 0 and e.button() == Qt.LeftButton:
            self.clicked.emit(i)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Left, Qt.Key_Right):
            d = -1 if e.key() == Qt.Key_Left else 1
            self.clicked.emit((self.current + d) % len(self.tabs))
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        f = self._font()
        p.setFont(f)
        for i, (t, r) in enumerate(zip(self.tabs, self.rects())):
            on = i == self.current
            glow = 0.55 if on else (0.25 if i == self.hover else 0.0)
            ornate.frame(p, r, radius=3, glow=glow, corners=False)
            if on:   # the open tab is lit from below, the way the game marks the open page
                g = QLinearGradient(r.topLeft(), r.bottomLeft())
                g.setColorAt(0, QColor(92, 207, 230, 0))
                g.setColorAt(1, QColor(92, 207, 230, 38))
                p.fillRect(r.adjusted(3, 3, -3, -3), g)
            icon_r = QRectF(r.left() + PAD, r.center().y() - ICON / 2, ICON, ICON)
            if not on:
                p.setOpacity(0.6 if i != self.hover else 0.85)
            p.drawPixmap(icon_r, t["pm"], QRectF(t["pm"].rect()))
            p.setOpacity(1)
            text_r = QRectF(icon_r.right() + 9, r.top(), r.right() - icon_r.right() - 9 - PAD + 4, r.height())
            p.setPen(QColor(0, 0, 0, 200))
            p.drawText(text_r.translated(0, 1), Qt.AlignVCenter | Qt.AlignLeft, t["text"])
            p.setPen(QColor(theme.GOLD_HI if on else (theme.TEXT if i == self.hover else theme.MUTED)))
            p.drawText(text_r, Qt.AlignVCenter | Qt.AlignLeft, t["text"])
            if t["badge"]:
                self._badge(p, QPointF(r.right() - 7, r.top() + 7), t["badge"], t["bad"])
        if not self.lamp.isNull():
            lamp = QColor(theme.SOURCE)
            p.setPen(Qt.NoPen)
            for k, a in ((5, 40), (3, 90)):
                lamp.setAlpha(a)
                p.setBrush(lamp)
                p.drawRoundedRect(self.lamp.adjusted(-k, -k / 2, k, k / 2), 3, 3)
            p.setBrush(QColor("#c8f3fb"))
            p.drawRoundedRect(self.lamp, 1.5, 1.5)
        if self.hasFocus():
            rs = self.rects()
            if rs:
                p.setPen(QPen(QColor(theme.SOURCE), 1, Qt.DotLine))
                p.setBrush(Qt.NoBrush)
                p.drawRect(rs[self.current].adjusted(5, 5, -5, -5))
        p.end()

    def _badge(self, p: QPainter, c: QPointF, n: int, bad: bool):
        text = str(n)
        f = QFont(theme.FONT_FAMILY)
        f.setPointSizeF(8.5)
        f.setBold(True)
        fm = QFontMetricsF(f)
        w = max(17.0, fm.horizontalAdvance(text) + 9)
        r = QRectF(c.x() - w / 2, c.y() - 8.5, w, 17)
        col = QColor(theme.BAD) if bad else QColor(theme.SOURCE)
        halo = QColor(col)
        halo.setAlpha(70)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawRoundedRect(r.adjusted(-2.5, -2.5, 2.5, 2.5), 10, 10)
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, col.lighter(135))
        g.setColorAt(1, col.darker(160))
        p.setBrush(g)
        p.setPen(QPen(QColor(10, 8, 6), 1))
        p.drawRoundedRect(r, 8.5, 8.5)
        p.setFont(f)
        p.setPen(QColor(10, 14, 16) if not bad else QColor("#fff3e8"))
        p.drawText(r, Qt.AlignCenter, text)


class GameTabs(QWidget):
    """Tab bar + pages. Offers the bits of the QTabWidget API the window uses.

    Each page sits in a scroll area, so a page taller than the screen scrolls instead of pushing the window
    past the taskbar.
    """

    currentChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        self.bar = TabBar()
        self.stack = QStackedWidget()
        v.addWidget(self.bar)
        v.addWidget(self.stack, 1)
        self.bar.clicked.connect(self.setCurrentIndex)
        self.pages: list[QWidget] = []
        self._overlay = None

    def addTab(self, w: QWidget, text: str, pm: QPixmap):
        sc = QScrollArea()
        sc.setWidget(w)
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setObjectName("plain")
        sc.viewport().setAutoFillBackground(False)
        w.setAutoFillBackground(False)
        self.pages.append(w)
        self.stack.addWidget(sc)
        self.bar.add(text, pm)
        if self.stack.count() == 1:
            self.bar.set_current(0, animate=False)

    def count(self) -> int:
        return len(self.pages)

    def currentIndex(self) -> int:
        return self.stack.currentIndex()

    def currentWidget(self) -> QWidget:
        return self.pages[self.stack.currentIndex()]

    def setCurrentWidget(self, w: QWidget):
        self.setCurrentIndex(self.pages.index(w))

    def _clear_overlay(self):
        if self._overlay is not None:
            self._overlay.finish()
            self._overlay = None

    def snapshot(self) -> QPixmap:
        self._clear_overlay()
        return self.stack.grab()

    def setCurrentIndex(self, i: int):
        if i < 0 or i == self.stack.currentIndex():
            return
        forward = i > self.stack.currentIndex()
        old = self.snapshot() if self.isVisible() else None
        self.stack.setCurrentIndex(i)
        self.bar.set_current(i)
        self.currentChanged.emit(i)   # the page refreshes here, so the snapshot below shows it filled in
        if old is not None:
            self._overlay = PageTurn(self.stack, old, forward)
            self._overlay.done.connect(lambda: setattr(self, "_overlay", None))

    def set_badge(self, i: int, n: int, bad: bool = False, tip: str = ""):
        self.bar.set_badge(i, n, bad, tip)

    def fade_from(self, old: QPixmap):
        """Another hero opened: the old page dissolves into the new one."""
        if self.isVisible() and old is not None and not old.isNull():
            self._clear_overlay()
            self._overlay = Crossfade(self.stack, old)
            self._overlay.done.connect(lambda: setattr(self, "_overlay", None))
