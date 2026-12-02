"""Small hand-painted pieces shared by the sidebar and «Настройки»: the beta wax seal, status rows,
a bronze switch and the sidebar action tiles."""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QBoxLayout, QHBoxLayout, QLabel, QWidget

from . import theme


# ---------- beta: a red wax seal --------------------------------------------------------------
class WaxSeal(QWidget):
    """A blob of red wax pressed with a letter. Marks the app as a beta: «ещё проверяем»."""

    def __init__(self, size: int = 46, letter: str = "β", parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.letter = letter
        self.setToolTip("Бета: программу ещё проверяют в игре, возможны ошибки")
        rnd = random.Random(7)   # the same blob every time
        self.edge = [1 + rnd.uniform(-0.07, 0.05) for _ in range(22)]

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.width()
        c = QPointF(s / 2, s / 2)
        r = s * 0.46
        blob = QPainterPath()
        n = len(self.edge)
        for i in range(n + 1):
            a = i / n * 2 * math.pi
            k = self.edge[i % n]
            pt = QPointF(c.x() + math.cos(a) * r * k, c.y() + math.sin(a) * r * k)
            blob.moveTo(pt) if i == 0 else blob.lineTo(pt)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 90))   # drop shadow
        p.drawPath(blob.translated(1.2, 1.8))
        wax = QRadialGradient(QPointF(c.x() - r * 0.35, c.y() - r * 0.4), r * 1.5)
        wax.setColorAt(0, QColor(214, 74, 58))
        wax.setColorAt(0.5, QColor(160, 34, 26))
        wax.setColorAt(1, QColor(92, 14, 10))
        p.setBrush(wax)
        p.drawPath(blob)
        # the pressed ring
        p.setPen(QPen(QColor(70, 8, 6, 200), 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, r * 0.68, r * 0.68)
        p.setPen(QPen(QColor(236, 130, 110, 90), 1))
        p.drawEllipse(c + QPointF(0.6, 0.8), r * 0.68, r * 0.68)
        # embossed letter: dark cut plus a light rim
        f = QFont(theme.FONT_FAMILY)
        f.setPixelSize(int(s * 0.44))
        f.setBold(True)
        p.setFont(f)
        box = QRectF(0, -s * 0.02, s, s)
        p.setPen(QColor(246, 160, 140, 150))
        p.drawText(box.translated(0.8, 1), Qt.AlignCenter, self.letter)
        p.setPen(QColor(78, 8, 6))
        p.drawText(box, Qt.AlignCenter, self.letter)
        p.end()


# ---------- a status line: dot in its own column, wrapped text stays aligned -------------------
class StatusRow(QWidget):
    def __init__(self, good: bool | None, text: str, note: str = "", parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 1, 0, 1)
        row.setSpacing(8)
        color = theme.MUTED if good is None else (theme.OK if good else theme.BAD)
        dot = QLabel("●")
        dot.setFixedWidth(14)
        dot.setStyleSheet(f"color: {color}; font-size: 13pt;")
        dot.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        label = QLabel(f"{text}" + (f" <span style='color:{theme.MUTED}'>{note}</span>" if note else ""))
        label.setTextFormat(Qt.RichText)
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        row.addWidget(dot, 0, Qt.AlignTop)
        row.addWidget(label, 1)


# ---------- a bronze switch -------------------------------------------------------------------
class Switch(QAbstractButton):
    """On: the knob slides right and the groove fills with Source light."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(40, 22)
        self._x = 0.0
        self.anim = QVariantAnimation(self, duration=160)
        self.anim.valueChanged.connect(self._move)
        self.toggled.connect(self._slide)

    def _move(self, v):
        self._x = float(v)
        self.update()

    def _slide(self, on: bool):
        self.anim.stop()
        self.anim.setStartValue(self._x)
        self.anim.setEndValue(1.0 if on else 0.0)
        self.anim.start()

    def setChecked(self, on: bool):   # no animation for the initial state
        super().setChecked(on)
        self.anim.stop()
        self._move(1.0 if on else 0.0)

    def sizeHint(self):
        return QSize(40, 22)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        groove = QRectF(1, 4, self.width() - 2, self.height() - 8)
        off, on = QColor(12, 9, 7), QColor(theme.SOURCE)
        on.setAlpha(int(150 * self._x))
        p.setPen(QPen(QColor(theme.BORDER), 1))
        p.setBrush(off)
        p.drawRoundedRect(groove, groove.height() / 2, groove.height() / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(on)
        p.drawRoundedRect(groove.adjusted(2, 2, -2, -2), groove.height() / 2 - 2, groove.height() / 2 - 2)
        d = self.height() - 2
        x = 1 + self._x * (self.width() - d - 2)
        knob = QRadialGradient(QPointF(x + d * 0.35, d * 0.35), d)
        knob.setColorAt(0, QColor(theme.GOLD_HI))
        knob.setColorAt(1, QColor(122, 92, 48))
        p.setPen(QPen(QColor(40, 28, 14), 1))
        p.setBrush(knob)
        p.drawEllipse(QRectF(x, 1, d, d))
        p.end()


# ---------- sidebar action tiles --------------------------------------------------------------
def _icon(p: QPainter, kind: str, c: QPointF, u: float):
    """Gold line art, u = half size."""
    pen = QPen(QColor(theme.GOLD_HI), max(1.4, u * 0.13), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    x, y = c.x(), c.y()
    if kind == "new":   # a quill over a plus
        path = QPainterPath(QPointF(x - u * 0.7, y + u * 0.8))
        path.cubicTo(QPointF(x - u * 0.1, y + u * 0.1), QPointF(x + u * 0.3, y - u * 0.5), QPointF(x + u * 0.8, y - u * 0.9))
        path.cubicTo(QPointF(x + u * 0.7, y - u * 0.2), QPointF(x + u * 0.2, y + u * 0.2), QPointF(x - u * 0.3, y + u * 0.35))
        p.drawPath(path)
        p.drawLine(QPointF(x - u * 0.95, y - u * 0.55), QPointF(x - u * 0.35, y - u * 0.55))
        p.drawLine(QPointF(x - u * 0.65, y - u * 0.85), QPointF(x - u * 0.65, y - u * 0.25))
    elif kind == "save":   # a rolled scroll
        p.drawRoundedRect(QRectF(x - u * 0.6, y - u * 0.75, u * 1.2, u * 1.5), u * 0.1, u * 0.1)
        p.drawEllipse(QRectF(x - u * 0.85, y - u * 0.95, u * 0.5, u * 0.4))
        p.drawEllipse(QRectF(x + u * 0.35, y + u * 0.55, u * 0.5, u * 0.4))
        for k in range(3):
            yy = y - u * 0.3 + k * u * 0.3
            p.drawLine(QPointF(x - u * 0.35, yy), QPointF(x + u * 0.35, yy))
    elif kind == "code":   # a key: the friend's hero code
        p.drawEllipse(QPointF(x - u * 0.45, y), u * 0.35, u * 0.35)
        p.drawLine(QPointF(x - u * 0.1, y), QPointF(x + u * 0.85, y))
        p.drawLine(QPointF(x + u * 0.55, y), QPointF(x + u * 0.55, y + u * 0.35))
        p.drawLine(QPointF(x + u * 0.8, y), QPointF(x + u * 0.8, y + u * 0.28))


class ActionTile(QAbstractButton):
    """A bronze tile with a gold icon and a caption below it; just the icon in the compact sidebar."""

    def __init__(self, kind: str, caption: str, tip: str, parent=None):
        super().__init__(parent)
        self.kind, self.caption = kind, caption
        self.compact = False
        self.setToolTip(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(64)

    def set_compact(self, on: bool):
        self.compact = on
        self.setMinimumHeight(46 if on else 64)
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        return QSize(60, 46 if self.compact else 64)

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        hover = self.underMouse()
        down = self.isDown()
        top = QColor("#54412b" if hover else "#3a2d1e")
        bot = QColor("#1c150e")
        g = QLinearGradient(0, 0, 0, r.height())
        g.setColorAt(0, bot if down else top)
        g.setColorAt(1, top if down else bot)
        p.setPen(QPen(QColor(theme.GOLD if hover else theme.BORDER), 1))
        p.setBrush(g)
        p.drawRoundedRect(r, 3, 3)
        p.setPen(QPen(QColor(140, 109, 64, 120), 1))
        p.drawLine(QPointF(r.left() + 3, r.top() + 1.5), QPointF(r.right() - 3, r.top() + 1.5))
        if self.compact:
            _icon(p, self.kind, r.center(), 11)
        else:
            _icon(p, self.kind, QPointF(r.center().x(), r.top() + 22), 11)
            f = self.font()
            f.setPointSizeF(9.5)
            p.setFont(f)
            p.setPen(QColor(theme.GOLD_HI if hover else theme.TEXT))
            p.drawText(QRectF(r.left() + 2, r.top() + 38, r.width() - 4, 22), Qt.AlignHCenter | Qt.AlignTop,
                       self.caption)
        p.end()


class Tiles(QWidget):
    """The three sidebar actions: in a row, or stacked in the compact sidebar."""
    triggered = Signal(str)

    def __init__(self, items: list[tuple[str, str, str]], parent=None):
        super().__init__(parent)
        self.box = QBoxLayout(QBoxLayout.LeftToRight, self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(6)
        self.tiles = []
        for kind, caption, tip in items:
            t = ActionTile(kind, caption, tip)
            t.clicked.connect(lambda _=False, k=kind: self.triggered.emit(k))
            self.box.addWidget(t, 1)
            self.tiles.append(t)

    def set_compact(self, on: bool):
        self.box.setDirection(QBoxLayout.TopToBottom if on else QBoxLayout.LeftToRight)
        for t in self.tiles:
            t.set_compact(on)


# ---------- answer votes: bronze medallions with a check or a cross ------------------------------
class VoteMedal(QAbstractButton):
    """👍 / 👎 in the app's style: a round bronze medallion with gold line art, a check («полезно») or a cross
    («неверно»). The chosen one fills with green or red; once voted, the other one dims."""

    def __init__(self, good: bool, size: int = 34, parent=None):
        super().__init__(parent)
        self.good = good
        self.chosen = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Полезный ответ" if good else "Неверный или бесполезный ответ")

    def set_chosen(self, on: bool):
        self.chosen = on
        self.update()

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.width()
        c = QPointF(s / 2, s / 2)
        r = s / 2 - 1.5
        hover = self.underMouse() and self.isEnabled()
        dim = not self.isEnabled() and not self.chosen
        if dim:
            p.setOpacity(0.35)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 90))   # drop shadow
        p.drawEllipse(c + QPointF(0.8, 1.3), r, r)
        g = QRadialGradient(QPointF(c.x() - r * 0.35, c.y() - r * 0.45), r * 1.6)
        if self.chosen:
            hi, lo = (QColor(theme.OK), QColor(34, 64, 24)) if self.good else (QColor(theme.BAD), QColor(92, 20, 14))
            g.setColorAt(0, hi.lighter(115))
            g.setColorAt(0.55, hi.darker(160))
            g.setColorAt(1, lo)
        else:
            g.setColorAt(0, QColor("#6a5234" if hover else "#4e3c27"))
            g.setColorAt(1, QColor("#1c150e"))
        p.setBrush(g)
        p.setPen(QPen(QColor(theme.GOLD_HI if (hover or self.chosen) else theme.BORDER), 1.2))
        p.drawEllipse(c, r, r)
        p.setPen(QPen(QColor(140, 109, 64, 110), 1))   # inner rim
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, r - 3, r - 3)
        u = r * 0.42
        ink = QColor("#fff4d6") if self.chosen else QColor(theme.GOLD_HI if hover else theme.GOLD)
        p.setPen(QPen(ink, max(1.6, s * 0.075), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y = c.x(), c.y()
        if self.good:
            path = QPainterPath(QPointF(x - u, y + u * 0.05))
            path.lineTo(QPointF(x - u * 0.25, y + u * 0.8))
            path.lineTo(QPointF(x + u * 1.0, y - u * 0.75))
            p.drawPath(path)
        else:
            p.drawLine(QPointF(x - u * 0.75, y - u * 0.75), QPointF(x + u * 0.75, y + u * 0.75))
            p.drawLine(QPointF(x + u * 0.75, y - u * 0.75), QPointF(x - u * 0.75, y + u * 0.75))
        p.end()
