"""Item card shown on hover, laid out like the game's tooltip: name in the rarity color, damage or armor,
bonuses, effects, granted skills. A frameless top-level window that fades in next to the slot."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..gamedata import ATTRIBUTES, CIVIL, COMBAT_ABILITIES
from ..model import KIND_NAMES, RARITIES, SPECIAL_STATS, Item, special_label, special_value
from . import icons, ornate, theme

PHYS = "#d6b07a"
MAGIC = "#7fb2e8"
EFFECT = "#e7a35f"
GOOD = "#9fd37a"
DAMAGE_COLORS = {"Physical": "#d9cfbd", "Piercing": "#d65a5a", "Fire": "#f08a4b", "Water": "#5aaaf0",
                 "Air": "#b49cf2", "Earth": "#c29a58", "Poison": "#8fcf5a"}
RARITY_ADJ = {"common": "Обычный", "uncommon": "Необычный", "rare": "Редкий", "epic": "Эпический",
              "legendary": "Легендарный", "divine": "Божественный", "unique": "Уникальный"}


class _Divider(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(12)

    def paintEvent(self, e):
        p = QPainter(self)
        ornate.divider(p, 4, self.width() - 4, self.height() / 2)
        p.end()


class ItemCard(QWidget):
    WIDTH = 330

    def __init__(self, gd, parent=None):
        super().__init__(parent, Qt.ToolTip | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.gd = gd
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFixedWidth(self.WIDTH)
        self.rarity_color = QColor(theme.GOLD)
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(18, 16, 18, 14)
        self.content = None
        self.body = None
        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setDuration(140)
        self.fade.setEasingCurve(QEasingCurve.OutCubic)

    # ---- content -----------------------------------------------------------------------------
    def _clear(self):
        """Fresh content widget for every item: old rows are hidden at once, deleted later."""
        if self.content is not None:
            self.content.hide()
            self.outer.removeWidget(self.content)
            self.content.deleteLater()
        self.content = QWidget()
        self.content.setStyleSheet("background: transparent;")
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(3)
        self.outer.addWidget(self.content)

    def _label(self, text: str, color: str = theme.TEXT, size: float = 10, bold: bool = False) -> QLabel:
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setTextFormat(Qt.RichText)
        lab.setStyleSheet(f"color: {color}; font-size: {size}pt; background: transparent;"
                          + (" font-weight: 700;" if bold else ""))
        return lab

    def _section(self, title: str):
        self.body.addSpacing(4)
        self.body.addWidget(_Divider())
        if title:
            self.body.addWidget(self._label(title.upper(), theme.MUTED, 8))

    def _stat_row(self, key: str | None, text: str, value: str, color: str):
        row = QHBoxLayout()
        row.setSpacing(6)
        ic = QLabel()
        ic.setFixedSize(18, 18)
        ic.setStyleSheet("background: transparent;")
        if key:
            pm = icons.stat(key, 18)
            if not pm.isNull():
                ic.setPixmap(pm)
        row.addWidget(ic)
        row.addWidget(self._label(text, theme.TEXT, 10), 1)
        row.addWidget(self._label(value, color, 10, bold=True))
        self.body.addLayout(row)

    def set_item(self, it: Item, hint: str = ""):
        self._clear()
        color = RARITIES.get(it.rarity, RARITIES["common"])[1]
        self.rarity_color = QColor(color)

        head = QHBoxLayout()
        head.setSpacing(10)
        ic = QLabel()
        ic.setStyleSheet("background: transparent;")
        ic.setPixmap(icons.framed(icons.item(it.kind), 52))
        ic.setFixedSize(52, 52)
        head.addWidget(ic, 0, Qt.AlignTop)
        titles = QVBoxLayout()
        titles.setSpacing(1)
        titles.addWidget(self._label(it.title(), color, 13, bold=True))
        kind = KIND_NAMES.get(it.kind, it.kind).lower()
        titles.addWidget(self._label(f"{RARITY_ADJ.get(it.rarity, '')} · {kind} · {it.level} ур.", theme.MUTED, 9))
        head.addLayout(titles, 1)
        self.body.addLayout(head)

        # main numbers
        if it.is_weapon:
            self._section("")
            for dtype, (lo, hi) in [(it.damage_type, (it.min, it.max))] + list(it.extra_damage.items()):
                c = DAMAGE_COLORS.get(dtype, theme.TEXT)
                self.body.addWidget(self._label(
                    f"<span style='font-size:15pt; font-weight:700; color:{c}'>{lo}–{hi}</span>"
                    f"&nbsp; <span style='color:{theme.MUTED}'>{self.gd.damage_name(dtype).lower()}</span>"))
            if it.crit_chance:
                self.body.addWidget(self._label(f"Шанс крита оружия: {it.crit_chance}%", theme.MUTED, 9))
        elif it.phys_armor or it.magic_armor:
            self._section("")
            parts = []
            if it.phys_armor:
                parts.append(f"<span style='font-size:15pt; font-weight:700; color:{PHYS}'>{it.phys_armor}</span>"
                             f"&nbsp;<span style='color:{theme.MUTED}'>физ. броня</span>")
            if it.magic_armor:
                parts.append(f"<span style='font-size:15pt; font-weight:700; color:{MAGIC}'>{it.magic_armor}</span>"
                             f"&nbsp;<span style='color:{theme.MUTED}'>маг. броня</span>")
            self.body.addWidget(self._label("&nbsp;&nbsp;&nbsp;".join(parts)))

        # bonuses: attributes, abilities, civil, then special stats
        order = ATTRIBUTES + COMBAT_ABILITIES + CIVIL + list(SPECIAL_STATS)
        keys = sorted(it.bonuses, key=lambda k: order.index(k) if k in order else 999)
        if keys:
            self._section("Бонусы")
            for k in keys:
                v = it.bonuses[k]
                if k in SPECIAL_STATS:
                    self._stat_row(None, special_label(k), special_value(k, v), GOOD if v > 0 else theme.BAD)
                else:
                    self._stat_row(k, self.gd.name(k), f"{v:+d}", GOOD if v > 0 else theme.BAD)

        if it.effects:
            self._section("Эффекты")
            for line in it.effects:
                self.body.addWidget(self._label(f"◆&nbsp; {line}", EFFECT, 9.5))

        if it.skills:
            self._section("Даёт навык")
            for sid in it.skills:
                row = QHBoxLayout()
                row.setSpacing(8)
                sk = self.gd.skill_by_id.get(sid)
                pm = icons.framed(icons.skill(sk["icon"]), 28) if sk else None
                if pm is not None:
                    ic = QLabel()
                    ic.setStyleSheet("background: transparent;")
                    ic.setPixmap(pm)
                    ic.setFixedSize(28, 28)
                    row.addWidget(ic)
                row.addWidget(self._label(self.gd.skill_name(sid), theme.GOLD_HI, 10, bold=True), 1)
                self.body.addLayout(row)

        if hint:
            self.body.addSpacing(6)
            self.body.addWidget(self._label(hint, "#6f6555", 8))
        self.content.show()   # added to a window that may already be visible
        self.outer.activate()
        m = self.outer.contentsMargins()
        inner = self.WIDTH - m.left() - m.right()
        h = self.body.heightForWidth(inner) if self.body.hasHeightForWidth() else self.content.sizeHint().height()
        self.setFixedHeight(h + m.top() + m.bottom())

    # ---- showing -------------------------------------------------------------------------------
    def show_near(self, anchor: QWidget):
        """Right of the anchor if it fits on the screen, else left; kept inside the screen vertically."""
        self.adjustSize()
        top_left = anchor.mapToGlobal(QPoint(0, 0))
        screen = QGuiApplication.screenAt(top_left) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = top_left.x() + anchor.width() + 8
        if x + self.width() > area.right():
            x = top_left.x() - self.width() - 8
        y = max(area.top() + 4, min(top_left.y() - 10, area.bottom() - self.height() - 4))
        self.move(x, y)
        self.fade.stop()
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.start()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        ornate.frame(p, r, radius=6, glow=0.6)
        # rarity glow along the top edge, like the game's colored header
        g = QLinearGradient(QPointF(r.left(), r.top()), QPointF(r.right(), r.top()))
        c0, c1 = QColor(self.rarity_color), QColor(self.rarity_color)
        c0.setAlpha(0)
        c1.setAlpha(200)
        g.setColorAt(0, c0)
        g.setColorAt(0.5, c1)
        g.setColorAt(1, c0)
        p.setPen(QPen(g, 2))
        p.drawLine(QPointF(r.left() + 16, r.top() + 2), QPointF(r.right() - 16, r.top() + 2))
        p.end()
