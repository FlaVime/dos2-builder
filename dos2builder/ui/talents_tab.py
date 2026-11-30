from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QToolButton, QVBoxLayout, QWidget

from ..calc import Rules
from ..model import Build
from .. import wiki
from . import icons, ornate, theme


class TalentCard(QFrame):
    clicked = Signal(str)

    def __init__(self, talent: dict, req_text: str, parent=None):
        super().__init__(parent)
        self.tid = talent["id"]
        self.active = False
        self.locked = False
        self.hover = False
        self.setCursor(Qt.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 11, 12, 11)
        self.icon = QLabel()
        self.icon.setFixedSize(54, 54)
        self.pm = icons.talent(self.tid)
        lay.addWidget(self.icon, 0, Qt.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.name = QLabel(talent["ru"])
        self.name.setStyleSheet(f"color: {theme.GOLD_HI}; font-weight: 700; font-size: 12pt;")
        self.desc = QLabel(talent["desc_ru"])
        self.desc.setWordWrap(True)
        self.status = QLabel(req_text)
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        top = QHBoxLayout()
        top.addWidget(self.name, 1)
        self.wiki = QToolButton()
        self.wiki.setText("вики")
        self.wiki.setToolTip("Открыть страницу таланта в вики")
        self.wiki.setCursor(Qt.PointingHandCursor)
        self.wiki.setStyleSheet(f"QToolButton {{ border: none; background: transparent; color: {theme.MUTED};"
                                f" font-size: 10pt; text-decoration: underline; }}"
                                f" QToolButton:hover {{ color: {theme.GOLD_HI}; }}")
        self.wiki.clicked.connect(lambda: wiki.open_page(talent["en"]))
        top.addWidget(self.wiki, 0, Qt.AlignTop)
        text.addLayout(top)
        text.addWidget(self.desc)
        text.addWidget(self.status)
        text.addStretch()   # a taller neighbour in the row must not push this card's title down
        lay.addLayout(text, 1)

    def paintEvent(self, e):
        p = QPainter(self)
        glow = 0.6 if self.active else (0.25 if self.hover else 0.0)
        if self.locked and not self.active:
            p.setOpacity(0.7)
        ornate.frame(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), radius=3, glow=glow, corners=self.active)
        if self.active:   # a chosen talent glows faintly with Source light, like an active slot in game
            p.setOpacity(1)
            c = QColor(theme.SOURCE)
            c.setAlpha(12)
            p.fillRect(QRectF(self.rect()).adjusted(5, 5, -5, -5), c)
        p.end()

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def set_state(self, active: bool, locked: bool, status: str):
        self.active, self.locked = active, locked
        self.update()
        self.icon.setPixmap(icons.framed(self.pm, 54, dim=locked and not active))
        self.name.setText(("✓ " if active else "") + self.name.text().lstrip("✓ "))
        self.desc.setStyleSheet(f"color: {theme.MUTED};" if locked and not active else "")
        self.status.setText(status)
        self.status.setStyleSheet(f"color: {theme.BAD};" if locked and not active and status
                                  and not status.startswith("Требует") else "")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self.tid)


class TalentsTab(QWidget):
    changed = Signal()
    message = Signal(str)

    def __init__(self, rules: Rules, get_build, parent=None):
        super().__init__(parent)
        self.rules, self.gd, self._get = rules, rules.gd, get_build
        root = QVBoxLayout(self)
        self.header = QLabel(objectName="title")
        self.sub = QLabel(objectName="muted")
        self.sub.setWordWrap(True)
        root.addWidget(self.header)
        root.addWidget(self.sub)
        grid_w = QWidget()
        grid = QGridLayout(grid_w)
        grid.setSpacing(8)
        self.cards: dict[str, TalentCard] = {}
        self.grid = grid
        self._order: list[str] = []
        for i, t in enumerate(self.gd.talents):
            req = ", ".join(f"{self.gd.name(a)} {n}" for a, n in t["requires"].items())
            card = TalentCard(t, f"Требует: {req}" if req else "")
            card.clicked.connect(self._toggle)
            grid.addWidget(card, i // 3, i % 3)
            self.cards[t["id"]] = card
        for c in range(3):
            grid.setColumnStretch(c, 1)
        sc = QScrollArea()
        sc.setWidget(grid_w)
        sc.setWidgetResizable(True)
        sc.setObjectName("plain")
        grid_w.setStyleSheet("background: transparent;")
        root.addWidget(sc, 1)

    def _toggle(self, tid: str):
        b = self._get()
        name = self.gd.talent_by_id[tid]["ru"]
        if tid in b.talents:
            b.talents.remove(tid)
            self.message.emit(f"Талант «{name}» убран")
        else:
            ok, why = self.rules.talent_status(b, tid)
            if not ok:
                self.message.emit(f"«{name}» взять нельзя: {why}")
                return
            if len(b.talents) >= self.rules.talent_points(b.level):
                self.message.emit("Свободных очков талантов нет. Уберите другой талант или поднимите уровень.")
                return
            b.talents.append(tid)
            self.message.emit(f"Талант «{name}» взят")
        self.changed.emit()

    def refresh(self):
        b: Build = self._get()
        r = self.rules
        total, used = r.talent_points(b.level), len(b.talents)
        self.header.setText(f"Таланты: выбрано {used} из {total}")
        nxt = [lv for lv in r.talent_levels() if lv > b.level]
        lv = r.talent_levels()[:5]
        self.sub.setText("Нажмите на карточку, чтобы взять талант или убрать его. Очки талантов дают на "
                         + ", ".join(map(str, lv[:-1])) + f" и {lv[-1]} уровнях."
                         + (f" Следующее будет на {nxt[0]}." if nxt else ""))
        full = used >= total
        if full:
            self.sub.setText(self.sub.text() + " Все очки потрачены: чтобы взять другой талант, уберите один из выбранных.")
        order = [t["id"] for t in self.gd.talents if t["id"] in b.talents] + \
                [t["id"] for t in self.gd.talents if t["id"] not in b.talents]
        if order != self._order:
            self._order = order
            for i, tid in enumerate(order):
                self.grid.addWidget(self.cards[tid], i // 3, i % 3)
        for tid, card in self.cards.items():
            active = tid in b.talents
            ok, why = r.talent_status(b, tid)
            t = self.gd.talent_by_id[tid]
            req = ", ".join(f"{self.gd.name(a)} {n}" for a, n in t["requires"].items())
            if active:
                status = f"Требует: {req}" if req else ""
            elif not ok:
                status = why.capitalize()
            elif full:
                status = ""
            else:
                status = f"Требует: {req}" if req else ""
            card.set_state(active, not ok or full, status)
