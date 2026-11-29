"""Easter egg: the Squirrel Knight crosses a parchment map of Rivellon, Fort Joy to Arx, to a little lute tune.

Opens with the Konami code (up up down down left right left right B A) or five clicks on the hero's portrait.
The map, the route and the tune are drawn and synthesized here (a plucked-string model of a lute), nothing
is taken from the game except the knight's portrait. Your own runner and music can replace them: put
runner.webp / runner.gif / runner.png and music.mp3 / music.wav into Documents/DOS2 Builder/easter, or into
data/easter before build_full.bat to build them into the exe. Esc, a click or the end of the track closes it.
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
from PySide6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QMovie, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import QWidget

from . import icons, ornate, theme
from .squirrel import KEY as KNIGHT_KEY

# Windows virtual-key codes: the physical keys, so B and A work with a Russian layout too
VK_UP, VK_DOWN, VK_LEFT, VK_RIGHT, VK_B, VK_A = 0x26, 0x28, 0x25, 0x27, 0x42, 0x41
KONAMI = [VK_UP, VK_UP, VK_DOWN, VK_DOWN, VK_LEFT, VK_RIGHT, VK_LEFT, VK_RIGHT, VK_B, VK_A]
CYCLE_MS = 16000          # one crossing of the map; longer tracks walk it again
RUN_MS = CYCLE_MS
LINES = ["Белка‑рыцарь ушла в поход. Билды подождут.", "До Аркса далеко, но орехи взяты с собой.",
         "Исток зовёт. Белка делает вид, что не слышит.", "Мастерство охоты 10: охота на жёлуди.",
         "Это не бегство. Это тактический отход в Аркс."]

# places on the map, as fractions of the map; the route visits them in this order
PLACES = [("Форт Радость", 0.17, 0.66, 0.13, 0.11), ("Берег Жнеца", 0.42, 0.40, 0.17, 0.15),
          ("Безымянный остров", 0.66, 0.72, 0.11, 0.09), ("Аркс", 0.84, 0.30, 0.10, 0.10)]
INK = QColor(58, 38, 22)
PARCHMENT = QColor(214, 190, 146)
WAX = QColor(150, 32, 28)

_tune_path: str | None = None
EASTER_DIR = os.path.join(os.path.expanduser("~"), "Documents", "DOS2 Builder", "easter")
README = """Пасхалка DOS2 Builder: свои бегун и музыка.

Положите сюда:
  runner.webp или runner.gif (анимация, лучше с прозрачным фоном) или runner.png / runner.jpg - кто идёт по карте;
  music.mp3 или music.wav - что играет.

Файлы берутся только с этого компьютера и в программу не встраиваются.
Открыть карту: в окне программы набрать стрелки вверх, вверх, вниз, вниз, влево, вправо, влево, вправо, B, A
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


# ---------------------------------------------------------------------------------------------
# music: a plucked lute (Karplus-Strong) in D dorian, 6/8, over a soft drone
def _freq(n: int) -> float:
    return 440.0 * 2 ** ((n - 69) / 12)


def _pluck(out: list[float], start: int, midi: int, length: int, vel: float, rate: int, rnd: random.Random):
    period = max(2, int(rate / _freq(midi)))
    buf = [rnd.uniform(-1, 1) for _ in range(period)]
    buf = [(buf[i] + buf[i - 1]) * 0.5 for i in range(period)]   # a softer, gut-string attack
    decay = 0.4985
    end = min(len(out), start + length)
    i, k = start, 0
    while i < end:
        j = k % period
        v = buf[j]
        buf[j] = (v + buf[(j + 1) % period]) * decay
        out[i] += v * vel
        i += 1
        k += 1


def tune_file() -> str:
    """Render the tune once into a temp .wav (about 16 s, loops cleanly)."""
    global _tune_path
    if _tune_path and os.path.exists(_tune_path):
        return _tune_path
    path = os.path.join(tempfile.gettempdir(), "dos2builder_journey_v1.wav")
    if os.path.exists(path):
        _tune_path = path
        return path
    rate = 22050
    eighth = CYCLE_MS / 1000 / (8 * 6)            # 8 bars of 6/8 fill one crossing
    n = int(rate * eighth)
    total = n * 48
    out = [0.0] * total
    rnd = random.Random(3)
    # Dm  C  Bb  C | Dm  F  C  Dm(A)
    chords = [(50, 57, 62, 65), (48, 55, 60, 64), (46, 53, 58, 62), (48, 55, 60, 64),
              (50, 57, 62, 65), (53, 60, 65, 69), (48, 55, 60, 64), (45, 57, 62, 65)]
    melody = [74, 76, 77, 76, 74, 72, 70, 72, 74, 77, 79, 77, 76, 72, 74, 74]
    for bar, (root, fifth, octave, third) in enumerate(chords):
        base = bar * 6 * n
        for k, note in enumerate((root, fifth, octave, third, octave, fifth)):
            _pluck(out, base + k * n, note, n * 3, 0.32 if k else 0.42, rate, rnd)
        for half in (0, 1):
            m = melody[bar * 2 + half]
            _pluck(out, base + half * 3 * n, m, n * 4, 0.30, rate, rnd)
        if bar % 2 == 1:   # a grace note before the next bar, like a player's flourish
            _pluck(out, base + 5 * n, melody[(bar * 2 + 2) % len(melody)] + 2, n, 0.14, rate, rnd)
    drone = _freq(38)
    for i in range(total):
        t = i / rate
        out[i] += 0.05 * math.sin(2 * math.pi * drone * t) + 0.03 * math.sin(2 * math.pi * drone * 1.5 * t)
    peak = max(1e-6, max(abs(v) for v in out))
    frames = bytearray()
    fade = int(rate * 0.02)
    for i, v in enumerate(out):
        g = min(1.0, i / fade, (total - i) / fade)
        frames += struct.pack("<h", int(v / peak * 0.85 * g * 32000))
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
    Returns how long the scene should last, ms: the length of your track (10 s .. 3 min), else RUN_MS."""
    if sys.platform != "win32":
        return RUN_MS
    import ctypes
    import winsound
    if not on:
        winsound.PlaySound(None, 0)
        _mci("stop dos2journey")
        _mci("close dos2journey")
        return 0
    own = easter_file("music.mp3", "music.wav")
    if own:
        _mci(f'open "{own}" type mpegvideo alias dos2journey')
        _mci("set dos2journey time format milliseconds")
        buf = ctypes.create_unicode_buffer(32)
        ctypes.windll.winmm.mciSendStringW("status dos2journey length", buf, 32, None)
        _mci("play dos2journey")
        try:
            return max(10_000, min(180_000, int(buf.value)))
        except ValueError:
            return RUN_MS * 2
    winsound.PlaySound(tune_file(), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
    return RUN_MS * 2


# ---------------------------------------------------------------------------------------------
def _ease(x: float) -> float:
    return x * x * (3 - 2 * x)


class Journey(QWidget):
    """Full-window scene over the main window: a map on a dark table, lit by a candle."""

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
        own_runner = self.movie is not None or not self.custom.isNull()
        self.line = random.choice([x for x in LINES if not (own_runner and "Белка" in x)] or LINES)
        self.secs = 0.0
        self._map: QPixmap | None = None
        self._route: list[QPointF] = []
        self._stops: list[int] = []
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
        self.anim.setDuration(_play(True))   # the scene lasts as long as the track
        self.anim.start()

    def _tick(self, v):
        self.secs = float(v) * self.anim.duration() / 1000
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

    def resizeEvent(self, e):
        self._map = None
        super().resizeEvent(e)

    # ---------- the static map, drawn once per size ----------
    def _map_rect(self) -> QRectF:
        w, h = self.width(), self.height()
        mw = min(w * 0.88, h * 0.86 * 1.55)
        mh = mw / 1.55
        return QRectF((w - mw) / 2, (h - mh) / 2 + h * 0.02, mw, mh)

    def _build_map(self):
        m = self._map_rect()
        pm = QPixmap(self.size())
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        rnd = random.Random(5)
        # parchment with burnt, uneven edges
        edge = QPainterPath()
        pts = 90
        for i in range(pts + 1):
            a = i / pts
            if a < 0.25:
                x, y = m.left() + m.width() * a * 4, m.top()
            elif a < 0.5:
                x, y = m.right(), m.top() + m.height() * (a - 0.25) * 4
            elif a < 0.75:
                x, y = m.right() - m.width() * (a - 0.5) * 4, m.bottom()
            else:
                x, y = m.left(), m.bottom() - m.height() * (a - 0.75) * 4
            jx, jy = rnd.uniform(-5, 5), rnd.uniform(-5, 5)
            if i == 0:
                edge.moveTo(x + jx, y + jy)
            else:
                edge.lineTo(x + jx, y + jy)
        edge.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 120))
        p.drawPath(edge.translated(10, 14))
        body = QRadialGradient(m.center(), m.width() * 0.62)
        body.setColorAt(0, PARCHMENT.lighter(108))
        body.setColorAt(0.7, PARCHMENT)
        body.setColorAt(1, QColor(122, 84, 46))
        p.setBrush(body)
        p.drawPath(edge)
        p.save()
        p.setClipPath(edge)
        p.fillRect(m.adjusted(-10, -10, 10, 10), QBrush(ornate.grain()))
        for _ in range(3):   # faded stains
            c = QPointF(rnd.uniform(m.left(), m.right()), rnd.uniform(m.top(), m.bottom()))
            g = QRadialGradient(c, m.width() * rnd.uniform(0.05, 0.1))
            g.setColorAt(0, QColor(120, 80, 40, 0))
            g.setColorAt(0.8, QColor(120, 80, 40, 26))
            g.setColorAt(1, QColor(120, 80, 40, 0))
            p.setBrush(g)
            p.drawEllipse(c, m.width() * 0.1, m.width() * 0.1)
        p.fillRect(m.adjusted(-10, -10, 10, 10), QColor(70, 96, 100, 34))   # the sea, a shade cooler than land
        # sea: rows of small ink waves
        p.setPen(QPen(QColor(58, 38, 22, 55), 1))
        p.setBrush(Qt.NoBrush)
        for row in range(14):
            y = m.top() + m.height() * (0.08 + row * 0.065)
            for col in range(18):
                x = m.left() + m.width() * (0.03 + col * 0.055 + (0.027 if row % 2 else 0))
                wave_ = QPainterPath()
                wave_.moveTo(x, y)
                wave_.quadTo(x + 5, y - 4, x + 10, y)
                wave_.quadTo(x + 15, y - 4, x + 20, y)
                p.drawPath(wave_)
        # islands: ink coastline, ripples offshore, hatching inland
        land = PARCHMENT.lighter(112)
        for name, fx, fy, rx, ry in PLACES:
            c = QPointF(m.left() + m.width() * fx, m.top() + m.height() * fy)
            phases = [rnd.uniform(0, 6.28) for _ in range(4)]

            def shape(scale: float) -> QPainterPath:
                path = QPainterPath()
                for i in range(49):
                    a = i / 48 * 2 * math.pi
                    k = 1 + 0.13 * math.sin(3 * a + phases[0]) + 0.08 * math.sin(5 * a + phases[1]) \
                        + 0.05 * math.sin(9 * a + phases[2])
                    pt = QPointF(c.x() + math.cos(a) * m.width() * rx * k * scale,
                                 c.y() + math.sin(a) * m.height() * ry * k * scale)
                    path.moveTo(pt) if i == 0 else path.lineTo(pt)
                path.closeSubpath()
                return path

            for s, a in ((1.22, 35), (1.11, 60)):
                p.setPen(QPen(QColor(58, 38, 22, a), 1))
                p.setBrush(Qt.NoBrush)
                p.drawPath(shape(s))
            coast = shape(1.0)
            p.setPen(QPen(INK, 1.6))
            p.setBrush(land)
            p.drawPath(coast)
            p.save()
            p.setClipPath(coast)
            p.setPen(QPen(QColor(58, 38, 22, 40), 1))
            for k in range(-20, 21):   # light hatching for relief
                x = c.x() + k * 7
                p.drawLine(QPointF(x, c.y() - 200), QPointF(x + 60, c.y() + 200))
            p.restore()
            for _ in range(4):   # a few hills
                hx = c.x() + rnd.uniform(-0.5, 0.5) * m.width() * rx
                hy = c.y() + rnd.uniform(-0.4, 0.3) * m.height() * ry
                hill = QPainterPath()
                hill.moveTo(hx - 9, hy)
                hill.quadTo(hx, hy - 11, hx + 9, hy)
                p.setPen(QPen(INK, 1.2))
                p.drawPath(hill)
        # town marks and names
        f = QFont(theme.FONT_FAMILY)
        f.setPointSizeF(max(10.0, m.height() / 46))
        f.setItalic(True)
        p.setFont(f)
        for name, fx, fy, _rx, ry in PLACES:
            c = self._place(fx, fy)
            tower = QPainterPath()
            tower.addRect(QRectF(c.x() - 4, c.y() - 8, 8, 9))
            tower.moveTo(c.x() - 6, c.y() - 8)
            tower.lineTo(c.x(), c.y() - 15)
            tower.lineTo(c.x() + 6, c.y() - 8)
            p.setPen(QPen(INK, 1.3))
            p.setBrush(QColor(170, 140, 96))
            p.drawPath(tower)
            p.setPen(INK)
            p.drawText(QRectF(c.x() - 150, c.y() + m.height() * ry * 0.35, 300, 30), Qt.AlignHCenter, name)
        # compass rose
        cr = QPointF(m.right() - m.width() * 0.07, m.bottom() - m.height() * 0.13)
        r = m.height() * 0.07
        p.setPen(QPen(INK, 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(cr, r * 0.75, r * 0.75)
        for k in range(8):
            a = k * math.pi / 4 - math.pi / 2
            ln = r if k % 2 == 0 else r * 0.55
            tip = QPointF(cr.x() + math.cos(a) * ln, cr.y() + math.sin(a) * ln)
            side = QPointF(cr.x() + math.cos(a + 0.5) * r * 0.16, cr.y() + math.sin(a + 0.5) * r * 0.16)
            side2 = QPointF(cr.x() + math.cos(a - 0.5) * r * 0.16, cr.y() + math.sin(a - 0.5) * r * 0.16)
            star = QPainterPath()
            star.moveTo(cr)
            star.lineTo(side)
            star.lineTo(tip)
            star.lineTo(side2)
            star.closeSubpath()
            p.setBrush(INK if k % 2 == 0 else QColor(170, 140, 96))
            p.drawPath(star)
        f.setItalic(False)
        f.setBold(True)
        f.setPointSizeF(max(9.0, m.height() / 60))
        p.setFont(f)
        p.drawText(QRectF(cr.x() - 20, cr.y() - r - 22, 40, 20), Qt.AlignCenter, "С")
        p.restore()
        # map title on a bronze plate across the top edge
        ornate.banner(p, m.center().x(), m.top() + 2, "Ривеллон", theme.FONT_FAMILY)
        p.end()
        self._map = pm
        self._build_route()

    def _place(self, fx: float, fy: float) -> QPointF:
        m = self._map_rect()
        return QPointF(m.left() + m.width() * fx, m.top() + m.height() * fy)

    def _build_route(self):
        """Sample the route between towns as points, so it can be inked in bit by bit."""
        towns = [self._place(fx, fy) for _n, fx, fy, _rx, _ry in PLACES]
        bends = [(0.10, -0.22), (0.05, 0.25), (-0.06, -0.28)]
        pts, stops = [towns[0]], [0]
        for i in range(len(towns) - 1):
            a, b = towns[i], towns[i + 1]
            bx, by = bends[i]
            ctrl = QPointF((a.x() + b.x()) / 2 + bx * self.height(), (a.y() + b.y()) / 2 + by * self.height() * 0.6)
            for k in range(1, 61):
                t = k / 60
                pts.append(QPointF((1 - t) ** 2 * a.x() + 2 * (1 - t) * t * ctrl.x() + t * t * b.x(),
                                   (1 - t) ** 2 * a.y() + 2 * (1 - t) * t * ctrl.y() + t * t * b.y()))
            stops.append(len(pts) - 1)
        self._route, self._stops = pts, stops

    # ---------- every frame ----------
    def _progress(self, cyc: float) -> float:
        """Route position 0..len-1: each leg eases out of one town and into the next, with a short rest."""
        legs = len(self._stops) - 1
        x = min(1.0, cyc / 0.88) * legs   # the last 12% of the cycle: resting in Arx
        leg = min(legs - 1, int(x))
        local = x - leg
        local = _ease(min(1.0, local / 0.85))
        a, b = self._stops[leg], self._stops[leg + 1]
        return a + (b - a) * local

    def paintEvent(self, e):
        if self._map is None:
            self._build_map()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        total = max(1.0, self.anim.duration() / 1000)
        secs = self.secs
        fade = min(1.0, secs * 1.6, (total - secs) * 1.6)
        p.setOpacity(max(0.0, fade))
        # dark table, candle light from the upper left that flickers a little
        p.fillRect(self.rect(), QColor(12, 9, 7))
        p.fillRect(self.rect(), QBrush(ornate.grain()))
        p.drawPixmap(0, 0, self._map)
        flick = 0.9 + 0.06 * math.sin(secs * 7.3) + 0.04 * math.sin(secs * 13.1 + 1)
        light = QRadialGradient(QPointF(w * 0.3, h * 0.2), max(w, h) * 0.95)
        light.setColorAt(0, QColor(255, 190, 110, int(28 * flick)))
        light.setColorAt(0.5, QColor(0, 0, 0, int(40 / flick)))
        light.setColorAt(1, QColor(0, 0, 0, 200))
        p.fillRect(self.rect(), light)
        m = self._map_rect()
        cycle = CYCLE_MS / 1000
        cyc = (secs % cycle) / cycle
        walk = self._progress(cyc)
        idx = int(walk)
        # the route, inked as the traveller goes; a new crossing fades the old ink out
        ink_alpha = 1.0 if cyc < 0.94 else max(0.0, 1 - (cyc - 0.94) / 0.06)
        pen = QPen(QColor(128, 30, 24, int(210 * ink_alpha)), 2.4, Qt.CustomDashLine, Qt.RoundCap)
        pen.setDashPattern([3, 2.4])
        p.setPen(pen)
        path = QPainterPath(self._route[0])
        for pt in self._route[1:idx + 1]:
            path.lineTo(pt)
        head = self._lerp(walk)
        path.lineTo(head)
        p.drawPath(path)
        # wax seals pop on every town already reached
        for k, stop in enumerate(self._stops):
            if walk >= stop - 0.01:
                since = (walk - stop) / 20 if k else cyc * 8
                self._seal(p, self._route[stop], min(1.0, since), ink_alpha, m.height())
        # a little ship sailing the southern sea
        sx = m.left() + ((secs * 0.035 + 0.2) % 1.0) * m.width()
        self._ship(p, QPointF(sx, m.bottom() - m.height() * 0.1 + math.sin(secs * 2.2) * 2), m.height() * 0.05, secs)
        # the traveller
        frame = self.movie.currentPixmap() if self.movie else self.custom
        moving = abs(walk - round(walk)) > 0.01 and walk not in self._stops
        bob = abs(math.sin(secs * 9)) * h * 0.008 if moving else 0.0
        if not frame.isNull():
            self._custom_runner(p, frame, head, bob, h)
        else:
            self._knight(p, head, bob, h, secs)
        self._caption(p, w, h, m, secs)
        p.end()

    def _lerp(self, walk: float) -> QPointF:
        i = min(int(walk), len(self._route) - 1)
        j = min(i + 1, len(self._route) - 1)
        t = walk - i
        a, b = self._route[i], self._route[j]
        return QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t)

    def _seal(self, p: QPainter, c: QPointF, t: float, alpha: float, mh: float):
        s = (1.35 - 0.35 * _ease(t)) if t < 1 else 1.0   # pressed in: a bit large, then settles
        r = mh * 0.022 * s
        p.save()
        p.setOpacity(p.opacity() * alpha * min(1.0, t * 3 + 0.2))
        c = QPointF(c.x() + mh * 0.035, c.y() - mh * 0.03)
        blob = QPainterPath()
        for i in range(25):
            a = i / 24 * 2 * math.pi
            k = 1 + 0.12 * math.sin(a * 7)
            pt = QPointF(c.x() + math.cos(a) * r * k, c.y() + math.sin(a) * r * k)
            blob.moveTo(pt) if i == 0 else blob.lineTo(pt)
        blob.closeSubpath()
        g = QRadialGradient(QPointF(c.x() - r * 0.3, c.y() - r * 0.3), r * 1.3)
        g.setColorAt(0, WAX.lighter(150))
        g.setColorAt(1, WAX.darker(140))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 60))
        p.drawPath(blob.translated(1.5, 2))
        p.setBrush(g)
        p.drawPath(blob)
        p.setPen(QPen(QColor(90, 16, 14), 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, r * 0.6, r * 0.6)
        d = r * 0.3
        mark = QPainterPath()
        mark.moveTo(c.x(), c.y() - d)
        mark.lineTo(c.x() + d, c.y())
        mark.lineTo(c.x(), c.y() + d)
        mark.lineTo(c.x() - d, c.y())
        mark.closeSubpath()
        p.drawPath(mark)
        p.restore()

    def _ship(self, p: QPainter, c: QPointF, s: float, secs: float):
        p.save()
        p.translate(c)
        p.rotate(math.sin(secs * 2.2) * 4)
        hull = QPainterPath()
        hull.moveTo(-s, 0)
        hull.quadTo(0, s * 0.55, s, 0)
        hull.closeSubpath()
        p.setPen(QPen(INK, 1.3))
        p.setBrush(QColor(110, 76, 44))
        p.drawPath(hull)
        p.drawLine(QPointF(0, 0), QPointF(0, -s * 1.3))
        sail = QPainterPath()
        sail.moveTo(0, -s * 1.2)
        sail.quadTo(s * 0.75, -s * 0.75, 0, -s * 0.2)
        sail.closeSubpath()
        p.setBrush(QColor(236, 220, 186))
        p.drawPath(sail)
        p.restore()

    def _knight(self, p: QPainter, c: QPointF, bob: float, h: float, secs: float):
        r = h * 0.05
        pos = QPointF(c.x(), c.y() - r * 1.35 - bob)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(40, 22, 10, 80))
        p.drawEllipse(QPointF(c.x(), c.y() + 2), r * 0.7, r * 0.2)
        p.setPen(QPen(INK, 1.4))   # the pin from the token down to the map
        p.drawLine(QPointF(c.x(), c.y()), QPointF(pos.x(), pos.y() + r))
        clip = QPainterPath()
        clip.addEllipse(pos, r, r)
        p.save()
        p.setClipPath(clip)
        p.fillPath(clip, QColor(40, 28, 18))
        if not self.knight.isNull():
            src = QRectF(self.knight.rect())
            scale = 2 * r / src.width() * 1.05
            p.translate(pos)
            p.rotate(math.sin(secs * 9) * 4 if bob else 0)
            p.drawPixmap(QRectF(-src.width() * scale / 2, -r * 0.95, src.width() * scale, src.height() * scale),
                         self.knight, src)
        p.restore()
        ring = QLinearGradient(QPointF(pos.x(), pos.y() - r), QPointF(pos.x(), pos.y() + r))
        ring.setColorAt(0, ornate.BRONZE_LIT)
        ring.setColorAt(1, ornate.BRONZE_DARK)
        p.setPen(QPen(QColor(0, 0, 0, 180), 5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(pos, r, r)
        p.setPen(QPen(QBrush(ring), 3))
        p.drawEllipse(pos, r, r)

    def _custom_runner(self, p: QPainter, frame: QPixmap, c: QPointF, bob: float, h: float):
        """Your own picture. A transparent one stands on the route; an opaque one (a video clip) travels as a
        small framed portrait on a pin."""
        if self._opaque is None:
            img = frame.toImage()
            corners = [img.pixelColor(x, y).alpha() for x in (0, img.width() - 1) for y in (0, img.height() - 1)]
            self._opaque = min(corners) > 200
        if self._opaque:
            th = h * 0.2
            fw = frame.width() * th / max(1, frame.height())
            rect = QRectF(c.x() - fw / 2, c.y() - th - h * 0.04 - bob, fw, th)
            p.setPen(QPen(INK, 1.4))
            p.drawLine(c, QPointF(c.x(), rect.bottom()))
            ornate.frame(p, rect.adjusted(-7, -7, 7, 7), radius=3)
            p.drawPixmap(rect, frame, QRectF(frame.rect()))
            return
        th = h * 0.2
        fw = frame.width() * th / max(1, frame.height())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(40, 22, 10, 80))
        p.drawEllipse(QPointF(c.x(), c.y() + 2), fw * 0.3, fw * 0.07)
        lift = 0 if self.movie else bob   # a still picture bobs; an animation already moves
        p.drawPixmap(QRectF(c.x() - fw / 2, c.y() - th + 4 - lift, fw, th), frame, QRectF(frame.rect()))

    def _caption(self, p: QPainter, w: float, h: float, m: QRectF, secs: float):
        f = QFont(theme.FONT_FAMILY)
        f.setPointSizeF(17)
        f.setItalic(True)
        p.setFont(f)
        a = min(1.0, max(0.0, secs - 0.4) * 2)
        y = max(8.0, m.top() - 58)
        p.setPen(QColor(0, 0, 0, int(200 * a)))
        p.drawText(QRectF(0, y + 1.5, w, 36), Qt.AlignHCenter | Qt.AlignVCenter, self.line)
        p.setPen(QColor(236, 210, 150, int(240 * a)))
        p.drawText(QRectF(0, y, w, 36), Qt.AlignHCenter | Qt.AlignVCenter, self.line)
        f.setPointSizeF(10)
        f.setItalic(False)
        p.setFont(f)
        p.setPen(QColor(221, 209, 183, 140))
        p.drawText(QRectF(0, h - 30, w, 22), Qt.AlignHCenter, "Esc или клик, чтобы вернуться к билдам")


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
