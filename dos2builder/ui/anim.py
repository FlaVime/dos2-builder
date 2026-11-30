"""Motion helpers. Every animation answers a user action and stays short and soft."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QWidget

from . import theme


def _mix(a: QColor, b: QColor, t: float) -> str:
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t)).name()


def glow(label: QLabel, rest: str = theme.TEXT, accent: str = theme.GOLD_HI, ms: int = 700) -> None:
    """Text color eases from the accent back to its resting color: a quiet 'this changed'."""
    prev = getattr(label, "_glow", None)
    if prev is not None:
        prev.stop()
    base = getattr(label, "_glow_base", None)
    if base is None:
        base = label.styleSheet()
        label._glow_base = base
    a, b = QColor(accent), QColor(rest)
    anim = QVariantAnimation(label)
    anim.setDuration(ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.InOutSine)
    anim.valueChanged.connect(lambda t: label.setStyleSheet(f"{base}; color: {_mix(a, b, float(t))};"))
    anim.finished.connect(lambda: label.setStyleSheet(base))
    label._glow = anim
    anim.start()


class Counter:
    """Shows a number in a label, easing from the old value to the new one."""

    def __init__(self, label: QLabel, fmt):
        self.label, self.fmt = label, fmt
        self.value: float | None = None
        self.anim = QVariantAnimation(label)
        self.anim.setDuration(450)
        self.anim.setEasingCurve(QEasingCurve.OutQuart)
        self.anim.valueChanged.connect(lambda v: self.label.setText(self.fmt(float(v))))

    def set(self, value: float, animate: bool = True) -> None:
        self.anim.stop()
        if not animate or self.value is None or abs(value - self.value) < 1e-9:
            self.label.setText(self.fmt(value))
        else:
            self.anim.setStartValue(float(self.value))
            self.anim.setEndValue(float(value))
            self.anim.start()
        self.value = value


class Toast(QWidget):
    """Message near the bottom of the window, optionally with an action such as undo."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet(f"Toast {{ background: #2a2119; border: 1px solid {theme.GOLD}; border-radius: 5px; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 9, 10, 9)
        self.text = QLabel()
        self.text.setStyleSheet("background: transparent;")
        self.action = QPushButton()
        self.action.setCursor(Qt.PointingHandCursor)
        self.action.setStyleSheet(f"QPushButton {{ border: none; background: transparent; color: {theme.GOLD_HI};"
                                  "text-decoration: underline; padding: 2px 8px; }}")
        lay.addWidget(self.text)
        lay.addWidget(self.action)
        self.eff = QGraphicsOpacityEffect(self)
        self.eff.setOpacity(0.0)
        self.setGraphicsEffect(self.eff)
        self.fade = QPropertyAnimation(self.eff, b"opacity", self)
        self.fade.setDuration(220)
        self.fade.setEasingCurve(QEasingCurve.OutCubic)
        self.fade.finished.connect(self._after_fade)
        self.slide = QPropertyAnimation(self, b"pos", self)
        self.slide.setDuration(260)
        self.slide.setEasingCurve(QEasingCurve.OutCubic)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self._hide)
        self._cb = None
        self.action.clicked.connect(self._run)
        self.hide()

    def _target(self) -> QPoint:
        par = self.parentWidget()
        return QPoint((par.width() - self.width()) // 2, par.height() - self.height() - 40)

    def reposition(self):
        if self.isVisible():
            self.slide.stop()
            self.move(self._target())

    def show_message(self, text: str, action: str = "", callback=None, ms: int = 2400):
        self.text.setText(text)
        self.action.setVisible(bool(action))
        self.action.setText(action)
        self._cb = callback
        self.adjustSize()
        end = self._target()
        was_visible = self.isVisible() and self.eff.opacity() > 0.5
        self.raise_()
        self.show()
        if not was_visible:
            self.slide.stop()
            self.slide.setStartValue(end + QPoint(0, 14))
            self.slide.setEndValue(end)
            self.slide.start()
        else:
            self.move(end)
        self.fade.stop()
        self.fade.setStartValue(self.eff.opacity())
        self.fade.setEndValue(1.0)
        self.fade.start()
        self.timer.start(ms)

    def _run(self):
        cb, self._cb = self._cb, None
        self._hide()
        if cb:
            cb()

    def _hide(self):
        self.fade.stop()
        self.fade.setStartValue(self.eff.opacity())
        self.fade.setEndValue(0.0)
        self.fade.start()

    def _after_fade(self):
        if self.eff.opacity() < 0.05:
            self.hide()


def fade_in_dialog(dlg: QDialog) -> None:
    """Dialogs open the way game panels do: a quick fade instead of popping in."""
    if getattr(dlg, "_faded", False):
        return
    dlg._faded = True
    dlg.setWindowOpacity(0.0)
    a = QPropertyAnimation(dlg, b"windowOpacity", dlg)
    a.setDuration(170)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setEasingCurve(QEasingCurve.OutCubic)
    a.start(QPropertyAnimation.DeleteWhenStopped)


def fit_window(widget) -> None:
    """Text appeared or grew inside a dialog: let its window take the size it now needs (wrapped lines
    included) instead of squeezing the new text over its neighbours. Never shrinks a window the player sized."""
    from PySide6.QtCore import QTimer

    def fit():
        from shiboken6 import isValid
        if not isValid(widget):
            return
        win = widget.window()
        lay = win.layout()
        if lay is None:
            return
        lay.activate()
        w = max(win.width(), lay.totalMinimumSize().width(), win.sizeHint().width())
        h = lay.totalHeightForWidth(w) if lay.hasHeightForWidth() else lay.totalSizeHint().height()
        h = max(h, lay.totalMinimumSize().height())
        if w > win.width() or h > win.height():
            win.resize(max(w, win.width()), max(h, win.height()))
    QTimer.singleShot(0, fit)
