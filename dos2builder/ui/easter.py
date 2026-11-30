"""Easter egg: the Squirrel Knight crosses a painted map of Rivellon, Fort Joy to Arx, to a little lute tune.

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

from ..paths import documents
from . import icons, mapart, ornate, theme
from .squirrel import KEY as KNIGHT_KEY

# Windows virtual-key codes: the physical keys, so B and A work with a Russian layout too
VK_UP, VK_DOWN, VK_LEFT, VK_RIGHT, VK_B, VK_A = 0x26, 0x28, 0x25, 0x27, 0x42, 0x41
KONAMI = [VK_UP, VK_UP, VK_DOWN, VK_DOWN, VK_LEFT, VK_RIGHT, VK_LEFT, VK_RIGHT, VK_B, VK_A]
VOLUME = 0.22             # background music: about a quarter of full scale : background, not a fanfare
CYCLE_MS = 16000          # one crossing of the map; longer tracks walk it again
RUN_MS = CYCLE_MS
_tune_path: str | None = None
EASTER_DIR = os.path.join(documents(), "DOS2 Builder", "easter")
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
    # v2: quieter than v1 (normalized to 85%), a new name so the old loud file is not reused
    path = os.path.join(tempfile.gettempdir(), "dos2builder_journey_v2.wav")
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
    rise = int(rate * 0.6)   # eases in, so it never starts with a bang
    for i, v in enumerate(out):
        g = min(1.0, i / fade, (total - i) / fade) * min(1.0, 0.25 + 0.75 * i / rise)
        frames += struct.pack("<h", int(v / peak * VOLUME * g * 32000))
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
        _mci(f"setaudio dos2journey volume to {int(VOLUME * 1000)}")   # 0..1000; a track is mastered loud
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
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


# timeline of one crossing, as fractions of CYCLE_MS
T_ZOOM_IN = (0.06, 0.15)     # overview, then the camera leans in on the traveller
T_WALK = (0.15, 0.86)        # the walk, Fort Joy to Arx
T_ZOOM_OUT = (0.88, 0.97)    # back out to see the whole road
ZOOM = 1.9
ROUTE_INK = QColor(36, 24, 15)
CROSS_RED = QColor(146, 26, 20)


class Journey(QWidget):
    """Full-window scene: the painted map on a dark table, the road inked in as the traveller walks it,
    like the travel screens of Witcher 2."""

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
        self.map = QPixmap.fromImage(mapart.map_image())
        self.secs = 0.0
        self._route, self._stops = self._build_route()
        rnd = random.Random(4)
        self._dash_jitter = [(rnd.uniform(0.75, 1.25), rnd.uniform(-1.2, 1.2)) for _ in range(400)]
        self._cross_jitter = [[rnd.uniform(-1, 1) for _ in range(8)] for _ in self._stops]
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

    # ---------- road ----------
    def _build_route(self):
        towns = [mapart.town(fx, fy) for _n, fx, fy, _rx, _ry, _k in mapart.PLACES]
        bends = [(0.05, -0.16), (0.02, 0.2), (-0.05, -0.2)]
        pts, stops = [towns[0]], [0]
        for i in range(len(towns) - 1):
            a, b = towns[i], towns[i + 1]
            bx, by = bends[i]
            ctrl = QPointF((a.x() + b.x()) / 2 + bx * mapart.MW, (a.y() + b.y()) / 2 + by * mapart.MH)
            for k in range(1, 121):
                t = k / 120
                pts.append(QPointF((1 - t) ** 2 * a.x() + 2 * (1 - t) * t * ctrl.x() + t * t * b.x(),
                                   (1 - t) ** 2 * a.y() + 2 * (1 - t) * t * ctrl.y() + t * t * b.y()))
            stops.append(len(pts) - 1)
        return pts, stops

    def _walk(self, cyc: float) -> float:
        """Position along the road (index into the samples): each leg eases out of a town and into the next."""
        x = (cyc - T_WALK[0]) / (T_WALK[1] - T_WALK[0])
        legs = len(self._stops) - 1
        x = max(0.0, min(1.0, x)) * legs
        leg = min(legs - 1, int(x))
        local = _ease(min(1.0, (x - leg) / 0.82))   # the rest of each leg is a pause in town
        a, b = self._stops[leg], self._stops[leg + 1]
        return a + (b - a) * local

    def _at(self, walk: float) -> QPointF:
        i = min(int(walk), len(self._route) - 1)
        j = min(i + 1, len(self._route) - 1)
        t = walk - i
        a, b = self._route[i], self._route[j]
        return QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t)

    # ---------- camera ----------
    def _camera(self, cyc: float, focus: QPointF):
        """Scale and map point at the centre of the screen."""
        w, h = self.width(), self.height()
        fit = min(w / mapart.MW, h / mapart.MH) * 0.92
        k = 0.0   # the whole map stays in view; only the road and the traveller move
        scale = fit * (1 + (ZOOM - 1) * k)
        mid = QPointF(mapart.MW / 2, mapart.MH / 2)
        c = QPointF(mid.x() + (focus.x() - mid.x()) * k, mid.y() + (focus.y() - mid.y()) * k)
        # keep the view on the map
        hw, hh = w / scale / 2, h / scale / 2
        if hw < mapart.MW / 2:
            c.setX(max(hw, min(mapart.MW - hw, c.x())))
        if hh < mapart.MH / 2:
            c.setY(max(hh, min(mapart.MH - hh, c.y())))
        return scale, c

    # ---------- frame ----------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        total = max(1.0, self.anim.duration() / 1000)
        secs = self.secs
        p.setOpacity(max(0.0, min(1.0, secs * 1.6, (total - secs) * 1.6)))
        p.fillRect(self.rect(), QColor(12, 9, 7))
        p.fillRect(self.rect(), QBrush(ornate.grain()))
        cycle = CYCLE_MS / 1000
        cyc = (secs % cycle) / cycle
        walk = self._walk(cyc)
        head = self._at(walk)
        scale, c = self._camera(cyc, head)
        p.save()
        p.translate(w / 2, h / 2)
        p.scale(scale, scale)
        p.translate(-c.x(), -c.y())
        p.drawPixmap(QPointF(0, 0), self.map)
        ink = 1.0 if cyc < T_ZOOM_OUT[1] else max(0.0, 1 - (cyc - T_ZOOM_OUT[1]) / (1 - T_ZOOM_OUT[1]))
        self._road(p, walk, ink)
        for k, stop in enumerate(self._stops[1:], 1):
            if walk >= stop - 0.01:
                arrive = self._arrival(k)
                self._cross(p, self._route[stop], min(1.0, (cyc - arrive) * 9), ink, k)
        self._ship(p, secs)
        p.restore()
        # candle light from the upper left, flickering a little; the corners of the table stay dark
        flick = 0.9 + 0.06 * math.sin(secs * 7.3) + 0.04 * math.sin(secs * 13.1 + 1)
        light = QRadialGradient(QPointF(w * 0.32, h * 0.25), max(w, h) * 0.95)
        light.setColorAt(0, QColor(255, 190, 110, int(26 * flick)))
        light.setColorAt(0.55, QColor(0, 0, 0, int(30 / flick)))
        light.setColorAt(1, QColor(0, 0, 0, 190))
        p.fillRect(self.rect(), light)
        pos = QPointF(w / 2 + (head.x() - c.x()) * scale, h / 2 + (head.y() - c.y()) * scale)
        moving = walk not in self._stops and abs(walk - round(walk)) > 0.01
        bob = abs(math.sin(secs * 9)) * h * 0.007 if moving else 0.0
        frame = self.movie.currentPixmap() if self.movie else self.custom
        if not frame.isNull():
            self._custom_runner(p, frame, pos, bob, h)
        else:
            self._knight(p, pos, bob, h, secs)
        f = QFont(theme.FONT_FAMILY)
        f.setPointSizeF(10)
        p.setFont(f)
        p.setPen(QColor(221, 209, 183, 120))
        p.drawText(QRectF(0, h - 28, w, 22), Qt.AlignHCenter, "Esc или клик, чтобы вернуться к билдам")
        p.end()

    def _arrival(self, k: int) -> float:
        """Cycle fraction at which the traveller reaches town k (end of the eased part of leg k-1)."""
        legs = len(self._stops) - 1
        return T_WALK[0] + (T_WALK[1] - T_WALK[0]) * ((k - 1) + 0.82) / legs

    def _road(self, p: QPainter, walk: float, alpha: float):
        """Long dark ink dashes laid by hand: each a touch different in length and weight."""
        if alpha <= 0:
            return
        dash, gap = 26.0, 16.0
        travelled, idx = 0.0, 0
        pts = self._route[:int(walk) + 1] + [self._at(walk)]
        cur = QPainterPath(pts[0])
        on, left = True, dash * self._dash_jitter[0][0]
        for a, b in zip(pts, pts[1:]):
            seg = math.hypot(b.x() - a.x(), b.y() - a.y())
            pos = 0.0
            while seg - pos > left:
                pos += left
                t = pos / seg
                q = QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t)
                if on:
                    cur.lineTo(q)
                    self._stroke(p, cur, idx, alpha)
                    idx += 1
                else:
                    cur = QPainterPath(q)
                on = not on
                jit = self._dash_jitter[idx % len(self._dash_jitter)][0]
                left = dash * jit if on else gap
            if on:
                cur.lineTo(b)
            left -= seg - pos
            travelled += seg
        if on:
            self._stroke(p, cur, idx, alpha)

    def _stroke(self, p: QPainter, path: QPainterPath, idx: int, alpha: float):
        k = self._dash_jitter[idx % len(self._dash_jitter)]
        col = QColor(ROUTE_INK)
        col.setAlpha(int(225 * alpha))
        p.setPen(QPen(col, 8.5 * k[0], Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        col.setAlpha(int(70 * alpha))   # a second, offset pass: the nib dragged a little
        p.setPen(QPen(col, 4, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(path.translated(k[1], -k[1] * 0.6))

    def _cross(self, p: QPainter, c: QPointF, t: float, alpha: float, k: int):
        """An uneven red X, brushed in two strokes as the traveller arrives."""
        if t <= 0 or alpha <= 0:
            return
        j = self._cross_jitter[k]
        s = 30
        c = QPointF(c.x() + 34, c.y() - 30)
        strokes = [(QPointF(c.x() - s + j[0] * 4, c.y() - s + j[1] * 5), QPointF(c.x() + s + j[2] * 5, c.y() + s * 0.9)),
                   (QPointF(c.x() + s * 0.95 + j[3] * 4, c.y() - s + j[4] * 4), QPointF(c.x() - s + j[5] * 5, c.y() + s))]
        for n, (a, b) in enumerate(strokes):
            part = max(0.0, min(1.0, t * 2 - n))   # the second stroke follows the first
            if part <= 0:
                continue
            end = QPointF(a.x() + (b.x() - a.x()) * part, a.y() + (b.y() - a.y()) * part)
            bend = QPointF((a.x() + end.x()) / 2 + j[6 + n] * 7, (a.y() + end.y()) / 2 - j[7 - n] * 7)
            path = QPainterPath(a)
            path.quadTo(bend, end)
            col = QColor(CROSS_RED)
            for width, al, off in ((11, 120, 0.0), (7, 230, 1.2), (3, 140, -2.0)):   # wet edge, body, dry streak
                col.setAlpha(int(al * alpha))
                p.setPen(QPen(col, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path.translated(off, off * 0.5))

    def _ship(self, p: QPainter, secs: float):
        x = ((secs * 0.03 + 0.15) % 1.0) * mapart.MW
        y = mapart.MH * 0.9 + math.sin(secs * 2.1) * 4
        s = 34
        p.save()
        p.translate(x, y)
        p.rotate(math.sin(secs * 2.1) * 4)
        ink = QColor(*mapart.INK)
        p.setPen(QPen(ink, 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        hull = QPainterPath()
        hull.moveTo(-s, -2)
        hull.quadTo(0, s * 0.55, s * 1.1, -4)
        hull.lineTo(-s, -2)
        p.setBrush(QColor(110, 76, 44, 220))
        p.drawPath(hull)
        p.drawLine(QPointF(0, 0), QPointF(0, -s * 1.5))
        sail = QPainterPath()
        sail.moveTo(-s * 0.1, -s * 1.4)
        sail.quadTo(s * 0.8, -s * 0.9, -s * 0.1, -s * 0.25)
        sail.closeSubpath()
        p.setBrush(QColor(226, 206, 166, 230))
        p.drawPath(sail)
        p.setPen(QPen(QColor(*mapart.INK, 90), 2))
        for k in range(3):   # wake
            p.drawLine(QPointF(-s * (1.3 + k * 0.5), 6 + k * 3), QPointF(-s * (1.0 + k * 0.5), 6 + k * 3))
        p.restore()

    # ---------- traveller ----------
    def _knight(self, p: QPainter, c: QPointF, bob: float, h: float, secs: float):
        r = h * 0.045
        pos = QPointF(c.x(), c.y() - r * 1.5 - bob)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(30, 18, 8, 90))
        p.drawEllipse(QPointF(c.x(), c.y() + 2), r * 0.7, r * 0.2)
        p.setPen(QPen(QColor(*mapart.INK), 2))   # the pin from the token down to the map
        p.drawLine(c, QPointF(pos.x(), pos.y() + r))
        clip = QPainterPath()
        clip.addEllipse(pos, r, r)
        p.save()
        p.setClipPath(clip)
        p.fillPath(clip, QColor(40, 28, 18))
        if not self.knight.isNull():
            src = QRectF(self.knight.rect())
            scale = 2 * r / src.width() * 1.3   # larger than the window, so no edge shows when it tilts
            p.translate(pos)
            p.rotate(math.sin(secs * 9) * 4 if bob else 0)
            p.drawPixmap(QRectF(-src.width() * scale / 2, -r * 1.2, src.width() * scale, src.height() * scale),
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
        """Your own picture. A transparent one stands on the road; an opaque one (a video clip) travels as a
        small framed portrait on a pin."""
        if self._opaque is None:
            img = frame.toImage()
            corners = [img.pixelColor(x, y).alpha() for x in (0, img.width() - 1) for y in (0, img.height() - 1)]
            self._opaque = min(corners) > 200
        th = h * 0.2
        fw = frame.width() * th / max(1, frame.height())
        if self._opaque:
            rect = QRectF(c.x() - fw / 2, c.y() - th - h * 0.04 - bob, fw, th)
            p.setPen(QPen(QColor(*mapart.INK), 2))
            p.drawLine(c, QPointF(c.x(), rect.bottom()))
            ornate.frame(p, rect.adjusted(-7, -7, 7, 7), radius=3)
            p.drawPixmap(rect, frame, QRectF(frame.rect()))
            return
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(30, 18, 8, 90))
        p.drawEllipse(QPointF(c.x(), c.y() + 2), fw * 0.3, fw * 0.07)
        lift = 0 if self.movie else bob   # a still picture bobs; an animation already moves
        p.drawPixmap(QRectF(c.x() - fw / 2, c.y() - th + 4 - lift, fw, th), frame, QRectF(frame.rect()))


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
