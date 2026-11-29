"""Short dissolve used when the open page changes: a snapshot of the old page fades out over the live new one."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPointF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QPainter, QPixmap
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
    def __init__(self, parent: QWidget, old: QPixmap, ms: int = 260):
        super().__init__(parent)
        self.old = old
        self.run(ms, QEasingCurve.OutCubic)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setOpacity(1 - self.t)
        p.drawPixmap(QPointF(0, 0), self.old)
        p.end()
