"""Painted pieces of the character tab: the damage card, the damage chain and point budget bars.

Everything animates from the previous state to the new one, so a spent point visibly moves the numbers.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import ornate, theme

DAMAGE_COLORS = {"Physical": "#e2cfa8", "Piercing": "#e0605a", "Fire": "#f08a4b", "Water": "#5aaaf0",
                 "Air": "#b49cf2", "Earth": "#c9a05a", "Poison": "#8fcf5a", "Chaos": "#d070d0"}


def _font(pt: float, bold: bool = False) -> QFont:
    f = QFont(theme.FONT_FAMILY)
    f.setPointSizeF(pt)
    f.setBold(bold)
    return f


class _Tween:
    """Animates a dict of numbers from old to new values; calls back on every frame."""

    def __init__(self, owner: QWidget, ms: int = 520):
        self.cur: dict[str, float] = {}
        self.start: dict[str, float] = {}
        self.end: dict[str, float] = {}
        self.anim = QVariantAnimation(owner)
        self.anim.setDuration(ms)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.valueChanged.connect(self._step)
        self.owner = owner

    def go(self, values: dict[str, float], animate: bool):
        self.anim.stop()
        self.start = {k: self.cur.get(k, 0.0 if animate else v) for k, v in values.items()}
        self.end = dict(values)
        if animate:
            self.anim.start()
        else:
            self.cur = dict(values)
            self.owner.update()

    def _step(self, t):
        t = float(t)
        self.cur = {k: self.start.get(k, 0.0) + (v - self.start.get(k, 0.0)) * t for k, v in self.end.items()}
        self.owner.update()


class DamageCard(QWidget):
    """Average damage as the headline, normal and crit hits under it, crit chance as a ring."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(150)   # its text sits at fixed offsets: a squeezed card overlapped what follows
        self.setMinimumWidth(340)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.tw = _Tween(self, 650)
        self.label = ""
        self.dtype = "Physical"
        self.lo = self.hi = 0
        self.can_crit = True
        self.glow = 0.0
        self.pulse = QVariantAnimation(self)
        self.pulse.setDuration(900)
        self.pulse.setStartValue(1.0)
        self.pulse.setEndValue(0.0)
        self.pulse.setEasingCurve(QEasingCurve.OutQuad)
        self.pulse.valueChanged.connect(lambda v: (setattr(self, "glow", float(v)), self.update()))

    def set_damage(self, d, animate: bool):
        grew = animate and d.expected > self.tw.end.get("avg", 0) + 0.5
        self.label, self.dtype = d.label, d.damage_type
        self.lo, self.hi = d.lo, d.hi
        self.can_crit = d.crit_multiplier > 0
        self.tw.go({"avg": d.expected, "hit": d.hit, "crit": d.crit_hit, "chance": d.crit_chance}, animate)
        if grew:
            self.pulse.start()

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(380, 150)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        ornate.frame(p, r, radius=8, glow=0.35 + 0.65 * self.glow)
        accent = QColor(DAMAGE_COLORS.get(self.dtype, theme.GOLD_HI))
        # soft light of the damage color behind the number
        g = QRadialGradient(QPointF(r.left() + 120, r.center().y()), 150)
        c = QColor(accent)
        c.setAlpha(int(40 + 60 * self.glow))
        g.setColorAt(0, c)
        c2 = QColor(accent)
        c2.setAlpha(0)
        g.setColorAt(1, c2)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r.adjusted(4, 4, -4, -4), 8, 8)

        v = self.tw.cur
        x = r.left() + 22
        p.setPen(QColor(theme.MUTED))
        p.setFont(_font(10))
        p.drawText(QPointF(x, r.top() + 28), self.label.upper())
        p.setPen(accent)
        p.setFont(_font(34, True))
        p.drawText(QPointF(x - 2, r.top() + 80), f"{v.get('avg', 0):.0f}")
        p.setFont(_font(10))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QPointF(x, r.top() + 100), "в среднем за удар, с учётом критов")
        p.setFont(_font(11.5))
        p.setPen(QColor(theme.TEXT))
        line = f"обычный {self.lo:.0f}–{self.hi:.0f}"
        if self.can_crit:
            line += f"   ·   крит {v.get('crit', 0):.0f}"
        p.drawText(QPointF(x, r.bottom() - 20), line)

        # crit chance ring
        if self.can_crit:
            rad = 38
            cc = QPointF(r.right() - rad - 26, r.center().y() - 4)
            box = QRectF(cc.x() - rad, cc.y() - rad, rad * 2, rad * 2)
            p.setPen(QPen(QColor(60, 48, 34), 7, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(box, 0, 360 * 16)
            chance = max(0.0, min(100.0, v.get("chance", 0)))
            grad = QPen(QColor(theme.GOLD_HI), 7, Qt.SolidLine, Qt.RoundCap)
            p.setPen(grad)
            p.drawArc(box, 90 * 16, -int(chance / 100 * 360 * 16))
            p.setPen(QColor(theme.GOLD_HI))
            p.setFont(_font(15, True))
            p.drawText(box, Qt.AlignCenter, f"{chance:.0f}%")
            p.setPen(QColor(theme.MUTED))
            p.setFont(_font(9.5))
            p.drawText(QRectF(box.left() - 20, box.bottom() + 4, box.width() + 40, 16), Qt.AlignCenter, "шанс крита")
        p.end()


class DamageChain(QWidget):
    """How the base damage turns into the final number, one step per row: the bar grows by each step.

    steps: [(title, detail, value after the step, color)]; the first step is the base.
    """

    ROW = 34

    def __init__(self, parent=None):
        super().__init__(parent)
        self.steps: list[tuple[str, str, float, str]] = []
        self.tw = _Tween(self, 600)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_steps(self, steps, animate: bool):
        self.steps = steps
        self.setFixedHeight(self.ROW * len(steps) + 6)
        self.tw.go({str(i): s[2] for i, s in enumerate(steps)}, animate)

    def paintEvent(self, e):
        if not self.steps:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        label_w = 150
        val_w = 64
        bar_x, bar_w = label_w + 8, max(40, w - label_w - val_w - 16)
        vals = [self.tw.cur.get(str(i), s[2]) for i, s in enumerate(self.steps)]
        top = max(max(vals), 1.0)
        prev = 0.0
        for i, ((title, detail, _v, color), v) in enumerate(zip(self.steps, vals)):
            y = 3 + i * self.ROW
            p.setFont(_font(11, i == len(self.steps) - 1))
            p.setPen(QColor(theme.TEXT if i else theme.MUTED))
            p.drawText(QRectF(0, y, label_w, 18), Qt.AlignLeft | Qt.AlignVCenter, title)
            p.setFont(_font(9.5))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(0, y + 15, label_w + bar_w, 16), Qt.AlignLeft | Qt.AlignVCenter, detail)
            # track
            track = QRectF(bar_x, y + 5, bar_w, 9)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(30, 24, 18))
            p.drawRoundedRect(track, 4.5, 4.5)
            # carried part (what the previous steps built) and this step's gain in its own color
            carried = min(prev, v) / top * bar_w
            full = v / top * bar_w
            if carried > 0:
                p.setBrush(QColor(110, 87, 52))
                p.drawRoundedRect(QRectF(bar_x, y + 5, carried, 9), 4.5, 4.5)
            if full > carried:
                g = QLinearGradient(QPointF(bar_x + carried, 0), QPointF(bar_x + full, 0))
                c = QColor(color)
                c0 = QColor(c)
                c0.setAlpha(150)
                g.setColorAt(0, c0)
                g.setColorAt(1, c)
                p.setBrush(g)
                path = QPainterPath()
                path.addRoundedRect(QRectF(bar_x + max(0, carried - 4.5), y + 5, full - carried + 4.5, 9), 4.5, 4.5)
                p.drawPath(path)
            p.setFont(_font(11, True))
            p.setPen(QColor(color if i else theme.TEXT))
            p.drawText(QRectF(w - val_w, y, val_w, 18), Qt.AlignRight | Qt.AlignVCenter, f"{v:.0f}")
            prev = v
        p.end()


class BudgetBar(QWidget):
    """Spent / total points: a pip per point (a solid bar when there are many), free pips glow."""

    def __init__(self, color: str = theme.GOLD, parent=None):
        super().__init__(parent)
        self.color = color
        self.used = self.total = 0
        self.setFixedHeight(22)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.tw = _Tween(self, 400)
        self.phase = 0.0
        self.breathe = QVariantAnimation(self)
        self.breathe.setDuration(1600)
        self.breathe.setStartValue(0.0)
        self.breathe.setEndValue(2 * math.pi)
        self.breathe.setLoopCount(-1)
        self.breathe.valueChanged.connect(lambda v: (setattr(self, "phase", float(v)), self.update()))

    def set_points(self, used: int, total: int, animate: bool):
        self.used, self.total = used, total
        self.tw.go({"used": float(used)}, animate)
        self._breathe()

    def _breathe(self):
        """Free pips glow only while there are free points and the bar can be seen (not on a hidden tab)."""
        if self.total > self.used and self.isVisible():
            if self.breathe.state() != QVariantAnimation.Running:
                self.breathe.start()
        else:
            self.breathe.stop()
            self.phase = 0.0

    def showEvent(self, e):
        super().showEvent(e)
        self._breathe()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.breathe.stop()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        total = max(self.total, self.used, 1)
        used = self.tw.cur.get("used", float(self.used))
        free = self.total - self.used
        text = (f"свободно {free}" if free > 0 else (f"лишних {-free}" if free < 0 else "всё вложено"))
        p.setFont(_font(9, free != 0))
        tc = QColor(theme.GOLD_HI if free > 0 else (theme.BAD if free < 0 else theme.MUTED))
        p.setPen(tc)
        tw = 104
        p.drawText(QRectF(self.width() - tw, 0, tw, self.height()), Qt.AlignRight | Qt.AlignVCenter, text)
        w = self.width() - tw - 10
        y, h = 7, 8
        over = QColor(theme.BAD)
        col = QColor(self.color)
        pulse = 0.5 + 0.5 * math.sin(self.phase)
        if total <= 30:
            gap = 3
            pw = (w - gap * (total - 1)) / total
            for i in range(total):
                rect = QRectF(i * (pw + gap), y, pw, h)
                fill = max(0.0, min(1.0, used - i))
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(34, 27, 20))
                p.drawRoundedRect(rect, 2.5, 2.5)
                if fill > 0:
                    p.setBrush(over if i >= self.total else col)
                    p.drawRoundedRect(QRectF(rect.left(), y, rect.width() * fill, h), 2.5, 2.5)
                elif i < self.total:   # a free point: breathing outline
                    c = QColor(theme.GOLD_HI)
                    c.setAlphaF(0.35 + 0.55 * pulse)
                    p.setPen(QPen(c, 1.2))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 2.5, 2.5)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(34, 27, 20))
            p.drawRoundedRect(QRectF(0, y, w, h), 4, 4)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(0, y, w * min(used, total) / total, h), 4, 4)
        p.end()
