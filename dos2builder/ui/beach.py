"""Easter egg: the Squirrel Knight runs along a sunset beach to a little chiptune.

Opens with the Konami code (↑ ↑ ↓ ↓ ← → ← → B A) or five clicks on the hero's portrait in the header.
The tune is original and synthesized here (square-wave arpeggios over I-V-vi-IV), nothing is bundled.
Esc, a click or the end of the run closes it.
"""
from __future__ import annotations

import math
import os
import random
import struct
import sys
import tempfile
import wave

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from . import icons, theme
from .squirrel import KEY as KNIGHT_KEY

KONAMI = [Qt.Key_Up, Qt.Key_Up, Qt.Key_Down, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right, Qt.Key_Left, Qt.Key_Right,
          Qt.Key_B, Qt.Key_A]
RUN_MS = 14000
LINES = ["Белка‑рыцарь ушла в отпуск.", "Билды подождут. Закат нет.", "Орехи. Песок. Свобода.",
         "Мастерство охоты 10: охота на крабов.", "Это не бегство, это Тактический отход."]

_tune_path: str | None = None


def _note(n: int) -> float:
    return 440.0 * 2 ** ((n - 69) / 12)


def tune_file() -> str:
    """Render the tune once into a temp .wav: 4 bars x 4 chords, arpeggio + bass + a soft lead."""
    global _tune_path
    if _tune_path and os.path.exists(_tune_path):
        return _tune_path
    rate, bpm = 22050, 132
    step = 60 / bpm / 4                       # sixteenth notes
    chords = [(60, 64, 67), (55, 59, 62), (57, 60, 64), (53, 57, 60)]   # C G Am F
    lead = [76, 74, 72, 74, 79, 77, 76, 72, 72, 74, 76, 79, 77, 76, 74, 72]
    frames = bytearray()
    t_total = 0
    for rep in range(2):
        for ci, chord in enumerate(chords):
            for k in range(16):
                arp = chord[(k + (k // 4)) % 3] + 12
                bass = chord[0] - 24 if k % 4 != 2 else chord[2] - 24
                mel = lead[(ci * 4 + k // 4) % len(lead)] if k % 4 == 0 or rep else None
                n = int(rate * step)
                for i in range(n):
                    t = (t_total + i) / rate
                    env = max(0.0, 1 - i / n * 1.6)
                    v = 0.16 * env * (1 if math.sin(2 * math.pi * _note(arp) * t) > 0 else -1)
                    v += 0.14 * (1 if (t * _note(bass)) % 1 < 0.5 else -1) * (0.6 + 0.4 * env)
                    if mel:
                        v += 0.10 * math.sin(2 * math.pi * _note(mel) * t) * (1 - i / n * 0.5)
                    if k % 4 == 0 and i < n // 3:   # a tiny kick on the beat
                        v += 0.25 * math.sin(2 * math.pi * (90 - i / n * 180) * t) * (1 - i / (n / 3))
                    frames += struct.pack("<h", int(max(-1.0, min(1.0, v)) * 26000))
                t_total += n
    path = os.path.join(tempfile.gettempdir(), "dos2builder_beach.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    _tune_path = path
    return path


def _play(on: bool):
    if sys.platform != "win32":
        return
    import winsound
    if on:
        winsound.PlaySound(tune_file(), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
    else:
        winsound.PlaySound(None, 0)


class BeachRun(QWidget):
    """Full-window scene over the main window."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.knight = icons.portrait(KNIGHT_KEY)
        self.t = 0.0
        self.line = random.choice(LINES)
        rnd = random.Random(7)
        self.stars = [(rnd.random(), rnd.random() * 0.35, rnd.random()) for _ in range(40)]
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(RUN_MS)
        self.anim.setEasingCurve(QEasingCurve.Linear)
        self.anim.valueChanged.connect(self._tick)
        self.anim.finished.connect(self.close)

    def start(self):
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.setFocus()
        _play(True)
        self.anim.start()

    def _tick(self, v):
        self.t = float(v)
        self.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()

    def mousePressEvent(self, e):
        self.close()

    def closeEvent(self, e):
        _play(False)
        self.anim.stop()
        super().closeEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        t = self.t
        fade = min(1.0, t * 12, (1 - t) * 12)
        p.setOpacity(fade)
        horizon = h * 0.55
        # sky: sunset
        sky = QLinearGradient(0, 0, 0, horizon)
        sky.setColorAt(0, QColor("#1d1638"))
        sky.setColorAt(0.45, QColor("#7a3b6e"))
        sky.setColorAt(0.8, QColor("#f08a4b"))
        sky.setColorAt(1, QColor("#ffcf7a"))
        p.fillRect(QRectF(0, 0, w, horizon), sky)
        for sx, sy, ph in self.stars:
            a = 0.3 + 0.7 * abs(math.sin(t * 20 + ph * 6))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 240, 220, int(150 * a)))
            p.drawEllipse(QPointF(sx * w, sy * h), 1.3, 1.3)
        # sun, slowly setting
        sun = QPointF(w * 0.68, horizon - h * 0.08 + t * h * 0.06)
        glow = QRadialGradient(sun, h * 0.35)
        glow.setColorAt(0, QColor(255, 214, 130, 200))
        glow.setColorAt(1, QColor(255, 150, 80, 0))
        p.setBrush(glow)
        p.drawEllipse(sun, h * 0.35, h * 0.35)
        p.setBrush(QColor("#ffe2a0"))
        p.drawEllipse(sun, h * 0.075, h * 0.075)
        # sea with moving waves and the sun's reflection
        sea = QLinearGradient(0, horizon, 0, h * 0.78)
        sea.setColorAt(0, QColor("#e07a4f"))
        sea.setColorAt(0.25, QColor("#5a3a6a"))
        sea.setColorAt(1, QColor("#1f2a4a"))
        p.fillRect(QRectF(0, horizon, w, h * 0.23 + 1), sea)
        for k in range(14):
            y = horizon + 6 + k * k * 1.3
            off = (t * 900 * (1 + k * 0.15)) % 80
            p.setPen(QPen(QColor(255, 220, 170, max(20, 140 - k * 9)), 1.2))
            for x0 in range(-80, w + 80, 80):
                x = x0 + off
                if abs(x - sun.x()) < 60 + k * 12:
                    p.drawLine(QPointF(x, y), QPointF(x + 18 + k * 2, y))
        # sand and the foam line
        sand_top = h * 0.78
        foam = QPainterPath()
        foam.moveTo(0, sand_top)
        for x in range(0, w + 20, 20):
            foam.lineTo(x, sand_top + math.sin(x / 60 + t * 40) * 5)
        foam.lineTo(w, h)
        foam.lineTo(0, h)
        foam.closeSubpath()
        sand = QLinearGradient(0, sand_top, 0, h)
        sand.setColorAt(0, QColor("#e6b880"))
        sand.setColorAt(1, QColor("#a8784a"))
        p.setPen(QPen(QColor(255, 250, 235, 200), 3))
        p.setBrush(sand)
        p.drawPath(foam)
        # palms, drifting slowly the other way for depth
        for i, px in enumerate((0.08, 0.9, 1.45, 1.9)):
            x = (px - t * 0.6) % 1.4 * w - w * 0.1
            self._palm(p, QPointF(x, sand_top + 10), h * (0.34 + 0.05 * (i % 2)), t)
        # the runner: footprints behind, then the knight bouncing
        run_x = -h * 0.12 + t * (w + h * 0.24)
        ground = h * 0.88
        p.setPen(Qt.NoPen)
        for k in range(1, 14):
            fx = run_x - k * 34
            if fx < 0:
                break
            p.setBrush(QColor(120, 80, 45, max(0, 140 - k * 10)))
            p.drawEllipse(QPointF(fx, ground + 10 + (6 if k % 2 else -2)), 6, 3)
        bounce = abs(math.sin(t * 2 * math.pi * 22)) * h * 0.035
        r = h * 0.08
        c = QPointF(run_x, ground - r - bounce)
        p.setBrush(QColor(0, 0, 0, 70))
        p.drawEllipse(QPointF(run_x, ground + 4), r * (0.9 - bounce / h * 3), r * 0.22)
        # little legs
        ph = t * 2 * math.pi * 22
        p.setPen(QPen(QColor("#5a3a22"), 5, Qt.SolidLine, Qt.RoundCap))
        for side in (-1, 1):
            lx = c.x() + side * r * 0.35
            p.drawLine(QPointF(lx, c.y() + r * 0.8), QPointF(lx + math.sin(ph + side) * r * 0.45, c.y() + r * 1.25))
        # bushy tail waving
        tail = QPainterPath()
        tx, ty = c.x() - r * 0.9, c.y() + r * 0.2
        tail.moveTo(tx + r * 0.3, ty)
        tail.cubicTo(tx - r * 0.9, ty - r * 0.2, tx - r * 0.7, ty - r * (1.4 + 0.2 * math.sin(ph)),
                     tx + r * 0.1, ty - r * 1.1)
        p.setPen(QPen(QColor("#c27a3a"), r * 0.38, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawPath(tail)
        clip = QPainterPath()
        clip.addEllipse(c, r, r)
        p.save()
        p.setClipPath(clip)
        p.fillPath(clip, QColor(40, 28, 18))
        if not self.knight.isNull():
            src = QRectF(self.knight.rect())
            scale = 2 * r / src.width() * 1.05
            p.translate(c)
            p.rotate(math.sin(ph) * 6)
            p.drawPixmap(QRectF(-src.width() * scale / 2, -r * 0.95, src.width() * scale, src.height() * scale),
                         self.knight, src)
        p.restore()
        p.setPen(QPen(QColor(theme.GOLD_HI), 2.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, r, r)
        # caption
        f = QFont(theme.FONT_FAMILY)
        f.setPointSizeF(20)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(255, 244, 220, int(230 * min(1, t * 4))))
        p.drawText(QRectF(0, h * 0.12, w, 40), Qt.AlignHCenter, self.line)
        f.setPointSizeF(10)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor(255, 244, 220, 150))
        p.drawText(QRectF(0, h - 34, w, 24), Qt.AlignHCenter, "Esc или клик, чтобы вернуться к билдам")
        p.end()

    def _palm(self, p: QPainter, base: QPointF, height: float, t: float):
        sway = math.sin(t * 2 * math.pi * 3 + base.x() / 200) * 6
        top = QPointF(base.x() + height * 0.18 + sway, base.y() - height)
        trunk = QPainterPath()
        trunk.moveTo(base)
        trunk.quadTo(QPointF(base.x() - height * 0.05, base.y() - height * 0.6), top)
        p.setPen(QPen(QColor(40, 22, 30), height * 0.05, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawPath(trunk)
        p.setPen(QPen(QColor(32, 18, 26), height * 0.035, Qt.SolidLine, Qt.RoundCap))
        for k in range(7):
            ang = math.radians(-160 + k * 50 + sway)
            end = QPointF(top.x() + math.cos(ang) * height * 0.38, top.y() + math.sin(ang) * height * 0.22 + height * 0.1)
            leaf = QPainterPath()
            leaf.moveTo(top)
            leaf.quadTo(QPointF((top.x() + end.x()) / 2, top.y() - height * 0.08), end)
            p.drawPath(leaf)


class KonamiWatcher:
    """Feeds key presses; returns True when the last keys spell the code."""

    def __init__(self):
        self.recent: list[int] = []

    def feed(self, key: int) -> bool:
        self.recent = (self.recent + [key])[-len(KONAMI):]
        if self.recent == KONAMI:
            self.recent = []
            return True
        return False
