"""Short dissolve used when the open page changes: a snapshot of the old page fades out over the live new one."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPointF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QWidget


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


class Crossfade(_Overlay):
    """Fade through the dark: the old page sinks into the background, then the new one rises out of it.
    The two pages are never seen at once (a dissolve showed both texts on top of each other)."""

    BG = QColor(15, 12, 9)

    def __init__(self, parent: QWidget, old: QPixmap, ms: int = 260):
        super().__init__(parent)
        self.old = old
        self.run(ms, QEasingCurve.Linear)

    def paintEvent(self, e):
        p = QPainter(self)
        if self.t < 0.5:   # the old page darkens
            p.drawPixmap(QPointF(0, 0), self.old)
            k = self.t * 2
        else:              # the new page (live, under this overlay) brightens
            k = (1 - self.t) * 2
        c = QColor(self.BG)
        c.setAlphaF(max(0.0, min(1.0, k * k * (3 - 2 * k))))   # smoothstep: soft at both ends
        p.fillRect(self.rect(), c)
        p.end()
