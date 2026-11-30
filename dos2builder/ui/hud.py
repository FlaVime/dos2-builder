"""Mini panel over the game: the open hero's free points, the best next point and the main attack's damage.

A small frameless strip that stays on top (the game must run windowed or borderless). Drag it anywhere,
the place is remembered; a double click brings up the main window.
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, QSettings, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import icons, ornate, theme

KIND_RU = {"attribute": "Атрибут", "ability": "Умение"}


class MiniHud(QWidget):
    def __init__(self, window):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.win = window
        self.settings = QSettings("DOS2 Builder", "DOS2 Builder")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)   # never takes the keyboard from the game
        self.setWindowTitle("DOS2 Builder: мини-панель")
        self.setFixedWidth(360)
        self.setCursor(Qt.SizeAllCursor)
        self.setToolTip("Перетащите куда удобно. Двойной клик: открыть программу")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(10)
        self.portrait = QLabel()
        self.portrait.setFixedSize(44, 44)
        row.addWidget(self.portrait, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.name = QLabel()
        self.name.setStyleSheet(f"color: {theme.GOLD_HI}; font-size: 12pt; font-weight: 700;")
        self.points = QLabel()
        self.best = QLabel()
        self.damage = QLabel()
        for lab in (self.points, self.best, self.damage):
            lab.setTextFormat(Qt.RichText)
            lab.setStyleSheet("font-size: 10pt;")
        for w in (self.name, self.points, self.best, self.damage):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)   # dragging works anywhere on the strip
            col.addWidget(w)
        row.addLayout(col, 1)
        self.portrait.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._drag: QPoint | None = None

    # ---------- content -----------------------------------------------------------------------
    def show_hero(self, b):
        if b is None:
            self.name.setText("Героев нет")
            for lab in (self.points, self.best, self.damage):
                lab.setText("")
            self.portrait.clear()
            self.adjustSize()
            return
        r = self.win.rules
        self.portrait.setPixmap(icons.framed(icons.hero(b, 0), 44, active=True))
        self.name.setText(f"{b.name}, {b.level} ур.")
        s = r.summary(b)
        free = [(n, total - used) for n, used, total in (("атрибуты", s.attr_used, s.attr_total),
                                                        ("умения", s.combat_used, s.combat_total),
                                                        ("гражд.", s.civil_used, s.civil_total),
                                                        ("таланты", s.talent_used, s.talent_total))
                if total - used > 0]
        src = theme.SOURCE
        self.points.setText("Свободно: " + ", ".join(f"<b style='color:{src}'>{n}</b> {k}" for k, n in free)
                            if free else f"<span style='color:{theme.MUTED}'>Все очки вложены</span>")
        from ..calc import effect_text
        goal = b.hint_goal or "damage"
        best = {}
        for h in r.next_point_hints(b, goal):
            if h.gain_pct > 0 and h.kind not in best:
                best[h.kind] = h
        parts = []
        for kind in ("attribute", "ability"):
            h = best.get(kind)
            if h:
                effect = effect_text(goal, h.effects[goal]) if goal in h.effects else h.extra.split(",")[0]
                parts.append(f"<span style='color:{theme.MUTED}'>{KIND_RU[kind]}:</span> {r.gd.name(h.key)} "
                             f"<span style='color:{theme.GOLD_HI}'>{effect}</span>")
        self.best.setText("<br>".join(parts))   # one line each: the two pools never compete
        self.best.setVisible(bool(parts))
        d = r.damage(b)
        self.damage.setText(f"{d.label}: <b style='color:{theme.GOLD_HI}'>{d.expected:.0f}</b> в среднем"
                            if d.expected else "")
        self.damage.setVisible(bool(d.expected))
        self.adjustSize()

    # ---------- show / place --------------------------------------------------------------------
    def set_on(self, on: bool):
        self.settings.setValue("hud_on", on)
        if not on:
            self.hide()
            return
        self.show_hero(self.win.build)
        pos = self.settings.value("hud_pos")
        if isinstance(pos, QPoint):
            self.move(pos)
        else:   # first time: the top right corner of the screen
            avail = self.screen().availableGeometry()
            self.move(avail.right() - self.width() - 24, avail.top() + 24)
        self.show()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        ornate.frame(p, r, corners=False)   # the same bronze rim as the panels
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._drag = None
            self.settings.setValue("hud_pos", self.pos())

    def mouseDoubleClickEvent(self, e):
        self.win.bring_up()
