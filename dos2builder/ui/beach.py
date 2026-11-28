"""Easter egg: the Squirrel Knight runs along a sunset beach to a little chiptune.

Opens with the Konami code (↑ ↑ ↓ ↓ ← → ← → B A) or five clicks on the hero's portrait in the header.
The tune is original and synthesized here (square-wave arpeggios over I-V-vi-IV), nothing is bundled.
Your own runner and music can replace them: put runner.webp / runner.gif / runner.png and music.mp3 / music.wav into
Documents/DOS2 Builder/easter, or into data/easter before build_full.bat to build them into the exe. Esc, a click or the end of the run closes it.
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
from PySide6.QtGui import QColor, QFont, QLinearGradient, QMovie, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget

from . import icons, theme
from .squirrel import KEY as KNIGHT_KEY

# Windows virtual-key codes: the physical keys, so B and A work with a Russian layout too
VK_UP, VK_DOWN, VK_LEFT, VK_RIGHT, VK_B, VK_A = 0x26, 0x28, 0x25, 0x27, 0x42, 0x41
KONAMI = [VK_UP, VK_UP, VK_DOWN, VK_DOWN, VK_LEFT, VK_RIGHT, VK_LEFT, VK_RIGHT, VK_B, VK_A]
RUN_MS = 14000
LINES = ["Белка‑рыцарь ушла в отпуск.", "Билды подождут. Закат нет.", "Орехи. Песок. Свобода.",
         "Мастерство охоты 10: охота на крабов.", "Это не бегство, это Тактический отход."]

_tune_path: str | None = None
EASTER_DIR = os.path.join(os.path.expanduser("~"), "Documents", "DOS2 Builder", "easter")
README = """Пасхалка DOS2 Builder: свои бегун и музыка.

Положите сюда:
  runner.webp или runner.gif (анимация, лучше с прозрачным фоном) или runner.png / runner.jpg - кто бежит;
  music.mp3 или music.wav - что играет.

Файлы берутся только с этого компьютера и в программу не встраиваются.
Открыть пляж: в окне программы набрать стрелки вверх, вверх, вниз, вниз, влево, вправо, влево, вправо, B, A
или пять раз быстро кликнуть по портрету героя.
"""


def easter_file(*names: str) -> str | None:
    os.makedirs(EASTER_DIR, exist_ok=True)
    readme = os.path.join(EASTER_DIR, "прочитай меня.txt")
    if not os.path.exists(readme):
        with open(readme, "w", encoding="utf-8") as f:
            f.write(README)
    # your folder first, then files built into the exe (build_full.bat), then the project's data/easter
    bundled = os.path.join(getattr(sys, "_MEIPASS", os.path.join(os.path.dirname(__file__), "..", "..")),
                           "easter" if hasattr(sys, "_MEIPASS") else os.path.join("data", "easter"))
    for folder in (EASTER_DIR, bundled):
        for n in names:
            if os.path.exists(os.path.join(folder, n)):
                return os.path.join(folder, n)
    return None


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


def _mci(cmd: str) -> None:
    import ctypes
    ctypes.windll.winmm.mciSendStringW(cmd, None, 0, None)


def _play(on: bool) -> int:
    """Your music.mp3 / music.wav if present (Windows MCI), else the built-in tune.
    Returns how long the run should last, ms: the length of your track (10 s .. 3 min), else RUN_MS."""
    if sys.platform != "win32":
        return RUN_MS
    import ctypes
    import winsound
    if not on:
        winsound.PlaySound(None, 0)
        _mci("stop dos2beach")
        _mci("close dos2beach")
        return 0
    own = easter_file("music.mp3", "music.wav")
    if own:
        _mci(f'open "{own}" type mpegvideo alias dos2beach')
        _mci("set dos2beach time format milliseconds")
        buf = ctypes.create_unicode_buffer(32)
        ctypes.windll.winmm.mciSendStringW("status dos2beach length", buf, 32, None)
        _mci("play dos2beach")
        try:
            return max(10_000, min(180_000, int(buf.value)))
        except ValueError:
            return RUN_MS * 2
    winsound.PlaySound(tune_file(), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
    return RUN_MS


class BeachRun(QWidget):
    """Full-window scene over the main window."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.knight = icons.portrait(KNIGHT_KEY)
        self.movie = None
        self._opaque = None
        self.custom = QPixmap()
        own = easter_file("runner.webp", "runner.gif", "runner.png", "runner.jpg")
        if own and own.endswith((".gif", ".webp")):   # animated: GIF or WebP (WebP keeps soft edges)
            self.movie = QMovie(own, parent=self)
            self.movie.start()
        elif own:
            self.custom = QPixmap(own)
        self.t = 0.0
        own_runner = self.movie is not None or not self.custom.isNull()
        self.line = random.choice([x for x in LINES if not (own_runner and "Белка" in x)] or LINES)
        rnd = random.Random(7)
        self.stars = [(rnd.random(), rnd.random() * 0.35, rnd.random()) for _ in range(40)]
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.Linear)
        self.anim.valueChanged.connect(self._tick)
        self.anim.finished.connect(self.close)

    def start(self):
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.anim.setDuration(_play(True))   # the run lasts as long as the track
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
        if self.movie:
            self.movie.stop()
        super().closeEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        total = max(1.0, self.anim.duration() / 1000)
        secs = self.t * total
        # motion runs on a 14-second cycle whatever the track length: one crossing of the screen per cycle
        t = secs / (RUN_MS / 1000)
        fade = min(1.0, secs * 0.86, (total - secs) * 0.86)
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
        sun = QPointF(w * 0.68, horizon - h * 0.08 + self.t * h * 0.06)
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
        run_x = -h * 0.12 + (t % 1) * (w + h * 0.24)
        ground = h * 0.88
        p.setPen(Qt.NoPen)
        for k in range(1, 14):
            fx = run_x - k * 34
            if fx < 0:
                break
            p.setBrush(QColor(120, 80, 45, max(0, 140 - k * 10)))
            p.drawEllipse(QPointF(fx, ground + 10 + (6 if k % 2 else -2)), 6, 3)
        bounce = abs(math.sin(t * 2 * math.pi * 22)) * h * 0.035
        frame = self.movie.currentPixmap() if self.movie else self.custom
        if not frame.isNull():
            self._custom_runner(p, frame, run_x, ground, bounce, h)
            self._caption(p, w, h, t)
            p.end()
            return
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
        self._caption(p, w, h, t)
        p.end()

    def _custom_runner(self, p: QPainter, frame: QPixmap, run_x: float, ground: float, bounce: float, h: float):
        """Your own picture. With a transparent background it stands on the sand; an opaque one (a video
        clip) is shown as a framed postcard bobbing along the beach."""
        if self._opaque is None:
            img = frame.toImage()
            corners = [img.pixelColor(x, y).alpha() for x in (0, img.width() - 1) for y in (0, img.height() - 1)]
            self._opaque = min(corners) > 200
        if self._opaque:
            target_h = h * 0.34
            fw = frame.width() * target_h / max(1, frame.height())
            c = QPointF(run_x, h * 0.72 - bounce * 0.5)
            p.save()
            p.translate(c)
            p.rotate(math.sin(self.t * 40) * 3)
            rect = QRectF(-fw / 2, -target_h / 2, fw, target_h)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 90))
            p.drawRoundedRect(rect.translated(8, 10), 12, 12)
            clip = QPainterPath()
            clip.addRoundedRect(rect, 12, 12)
            p.setClipPath(clip)
            p.drawPixmap(rect, frame, QRectF(frame.rect()))
            p.setClipping(False)
            p.setPen(QPen(QColor(theme.GOLD_HI), 4))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect, 12, 12)
            p.restore()
            return
        target_h = h * 0.32
        scale = target_h / max(1, frame.height())
        fw = frame.width() * scale
        if not self.movie:   # a still picture bounces; a GIF already moves
            ground -= bounce
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 70))
        p.drawEllipse(QPointF(run_x, h * 0.88 + 6), fw * 0.35, fw * 0.08)
        p.drawPixmap(QRectF(run_x - fw / 2, ground - target_h + 8, fw, target_h), frame, QRectF(frame.rect()))

    def _caption(self, p: QPainter, w: float, h: float, t: float):
        f = QFont(theme.FONT_FAMILY)
        f.setPointSizeF(20)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(255, 244, 220, int(230 * min(1, t * 4, 1))))
        p.drawText(QRectF(0, h * 0.12, w, 40), Qt.AlignHCenter, self.line)
        f.setPointSizeF(10)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor(255, 244, 220, 150))
        p.drawText(QRectF(0, h - 34, w, 24), Qt.AlignHCenter, "Esc или клик, чтобы вернуться к билдам")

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
    """Feeds key presses (virtual-key codes); returns True when the last keys spell the code.

    One press reaches an application event filter several times (focus widget, then its parents):
    a press is counted once, by its timestamp.
    """

    def __init__(self):
        self.recent: list[int] = []
        self._last = None

    def feed(self, key: int, stamp=None) -> bool:
        if stamp is not None:
            if (stamp, key) == self._last:
                return False
            self._last = (stamp, key)
        self.recent = (self.recent + [key])[-len(KONAMI):]
        if self.recent == KONAMI:
            self.recent = []
            return True
        return False
