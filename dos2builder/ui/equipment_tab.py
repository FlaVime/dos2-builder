"""Equipment: slots around the hero, an item editor, and the summed bonuses."""
from __future__ import annotations

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QScrollArea, QSpinBox, QVBoxLayout,
                               QWidget)

from ..calc import Rules
from ..gamedata import ATTRIBUTES, CIVIL, COMBAT_ABILITIES
from ..model import (KIND_NAMES, RACES, RARITIES, SLOTS, SPECIAL_STATS, WEAPONS, Build, Item, special_label,
                     special_value)
from .item_card import ItemCard
from .. import wiki
from . import icons, ornate, theme

DAMAGE_TYPES = ["Physical", "Fire", "Water", "Air", "Earth", "Poison", "Piercing"]
SLOT_ICON = {"ring1": "ring", "ring2": "ring", "main_hand": "sword_1h", "off_hand": "shield"}
QUICK = ["strength", "finesse", "intelligence", "constitution", "memory", "wits", "crit_chance"]


def stat_name(gd, key: str) -> str:
    return SPECIAL_STATS.get(key) or gd.name(key)


def short_stat(gd, key: str, v: int) -> str:
    if key == "crit_chance":
        return f"крит {v:+d}%"
    if key == "crit_multiplier":
        return f"крит. урон {v:+d}%"
    if key == "damage_pct":
        return f"урон {v:+d}%"
    if key in SPECIAL_STATS:
        return f"{special_label(key).lower()} {special_value(key, v)}"
    return f"{gd.name(key)} {v:+d}"


def item_line(gd, it: Item) -> str:
    """One short line under the slot: the most useful fact about the item."""
    if it.is_weapon:
        extra = "".join(f" +{lo}–{hi}" for lo, hi in it.extra_damage.values())
        return f"{it.min}–{it.max}{extra}"
    if it.bonuses:
        if len(it.bonuses) > 1:
            return f"бонусов: {len(it.bonuses)}"
        k, v = next(iter(it.bonuses.items()))
        return short_stat(gd, k, v)
    if it.phys_armor or it.magic_armor:
        return f"броня {it.phys_armor}/{it.magic_armor}"
    return ""


def framed_rarity(pm, size: int, rarity: str | None, dim: bool = False):
    """Game-like cell: bronze frame, or the rarity color when the slot holds an item."""
    out = icons.framed(pm, size, dim=dim)
    if rarity:
        p = QPainter(out)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(RARITIES.get(rarity, RARITIES["common"])[1]), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(1.5, 1.5, size - 3, size - 3), 4, 4)
        p.end()
    return out


class SlotIcon(QWidget):
    """Item cell: rarity halo behind a framed icon; the halo brightens smoothly on hover."""

    SIZE = 76

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.SIZE + 20, self.SIZE + 20)
        self.pm = QPixmap()
        self.rarity = None
        self.dim = False
        self.hover = 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(180)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._set_hover)

    def _set_hover(self, v):
        self.hover = float(v)
        self.update()

    def animate_hover(self, on: bool):
        self.anim.stop()
        self.anim.setStartValue(self.hover)
        self.anim.setEndValue(1.0 if on else 0.0)
        self.anim.start()

    def set_item(self, pm, rarity, dim):
        self.pm, self.rarity, self.dim = pm, rarity, dim
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        color = QColor(RARITIES.get(self.rarity, RARITIES["common"])[1]) if self.rarity else QColor(theme.GOLD)
        strength = (0.35 if self.rarity and self.rarity != "common" else 0.0) + 0.45 * self.hover
        if strength > 0:
            g = QRadialGradient(c, self.width() / 2)
            inner = QColor(color)
            inner.setAlphaF(min(1.0, strength))
            outer = QColor(color)
            outer.setAlpha(0)
            g.setColorAt(0.45, inner)
            g.setColorAt(1.0, outer)
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(c, self.width() / 2, self.height() / 2)
        off = (self.width() - self.SIZE) / 2
        cell = framed_rarity(self.pm, self.SIZE, self.rarity if not self.dim else None, dim=self.dim)
        p.drawPixmap(QPointF(off, off - 2 * self.hover), cell)
        p.end()


class Slot(QWidget):
    edit = Signal(str)
    clear = Signal(str)
    hovered = Signal(str, bool)   # slot, entered

    def __init__(self, slot: str, gd, parent=None):
        super().__init__(parent)
        self.slot, self.gd = slot, gd
        self.setFixedWidth(150)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.icon = SlotIcon()
        self.name = QLabel(alignment=Qt.AlignCenter)
        self.name.setWordWrap(True)
        self.line = QLabel(alignment=Qt.AlignCenter)
        self.line.setWordWrap(True)
        self.line.setStyleSheet(f"font-size: 10pt; color: {theme.MUTED}; background: transparent;")
        v.addWidget(self.icon, 0, Qt.AlignHCenter)
        v.addWidget(self.name)
        v.addWidget(self.line)
        self.blocked = ""
        self.item: Item | None = None

    def show_item(self, item: Item | None, blocked: str = ""):
        self.item, self.blocked = item, blocked
        if item:
            self.icon.set_item(icons.item(item.kind), item.rarity, False)
            self.name.setText(item.title())
            color = RARITIES.get(item.rarity, RARITIES["common"])[1]
            self.line.setText(item_line(self.gd, item))
        else:
            self.icon.set_item(icons.item(SLOT_ICON.get(self.slot, self.slot)), None, True)
            self.name.setText(blocked or SLOTS[self.slot][0])
            color = "#5e533f" if blocked else theme.MUTED
            self.line.setText("" if blocked else "пусто")
        self.name.setStyleSheet(f"font-size: 11pt; color: {color}; background: transparent;")
        self.setCursor(Qt.ForbiddenCursor if blocked else Qt.PointingHandCursor)

    def enterEvent(self, e):
        if not self.blocked:
            self.icon.animate_hover(True)
            self.hovered.emit(self.slot, True)

    def leaveEvent(self, e):
        self.icon.animate_hover(False)
        self.hovered.emit(self.slot, False)

    def mousePressEvent(self, e):
        self.hovered.emit(self.slot, False)
        if self.blocked:
            return
        if e.button() == Qt.LeftButton:
            QTimer.singleShot(0, lambda: self.edit.emit(self.slot))
        elif e.button() == Qt.RightButton and self.item:
            m = QMenu(self)
            m.addAction("Изменить", lambda: self.edit.emit(self.slot))
            m.addAction("Снять", lambda: self.clear.emit(self.slot))
            en = wiki.item_english(self.item.name)
            if en:   # crafted and generic names rarely have a page, the search still finds mentions
                m.addSeparator()
                m.addAction("Страница в вики", lambda: wiki.open_page(en))
                m.addAction("Найти в вики", lambda: wiki.open_search(en))
            m.exec(e.globalPosition().toPoint())


class Doll(QFrame):
    """Ornate panel with warm light behind the hero."""

    def paintEvent(self, e):
        p = QPainter(self)
        r = QRectF(self.rect())
        ornate.frame(p, r, radius=6)
        g = QRadialGradient(r.center(), min(r.width(), r.height()) * 0.55)
        g.setColorAt(0, QColor(120, 84, 40, 70))
        g.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRect(r.adjusted(6, 6, -6, -6))
        p.end()


class PortraitArch(QWidget):
    """Hero portrait under an arch, like a character sheet in BG3 / The Witcher."""

    W, H = 190, 240

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.W, self.H)
        self.pm = QPixmap()
        self.is_portrait = False

    def set_hero(self, b: Build):
        pm = icons.portrait(getattr(b, "portrait", ""))
        self.is_portrait = not pm.isNull()
        self.pm = pm if self.is_portrait else icons.hero(b)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(6, 6, self.W - 12, self.H - 12)
        arch = QPainterPath()
        top = r.top() + r.width() / 2
        arch.moveTo(r.left(), r.bottom())
        arch.lineTo(r.left(), top)
        arch.arcTo(QRectF(r.left(), r.top(), r.width(), r.width()), 180, -180)
        arch.lineTo(r.right(), r.bottom())
        arch.closeSubpath()
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QColor(48, 36, 24))
        g.setColorAt(1, QColor(14, 11, 8))
        p.fillPath(arch, g)
        if not self.pm.isNull():
            p.save()
            p.setClipPath(arch)
            if self.is_portrait:
                target = r
                src = QRectF(self.pm.rect())
                scale = max(target.width() / src.width(), target.height() / src.height())
                w, h = src.width() * scale, src.height() * scale
                p.drawPixmap(QRectF(target.center().x() - w / 2, target.top(), w, h), self.pm, src)
            else:
                side = r.width() * 0.62
                p.setOpacity(0.9)
                p.drawPixmap(QRectF(r.center().x() - side / 2, r.center().y() - side / 2, side, side), self.pm,
                             QRectF(self.pm.rect()))
            p.restore()
            shade = QLinearGradient(r.topLeft(), r.bottomLeft())
            shade.setColorAt(0.65, QColor(0, 0, 0, 0))
            shade.setColorAt(1, QColor(10, 8, 6, 220))
            p.fillPath(arch, shade)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(theme.GOLD), 2))
        p.drawPath(arch)
        inner = QPainterPath(arch)
        p.setPen(QPen(QColor(209, 170, 94, 70), 1))
        p.save()
        p.translate(r.center())
        p.scale(0.94, 0.96)
        p.translate(-r.center())
        p.drawPath(inner)
        p.restore()
        ornate.corner(p, r.left() - 2, r.bottom() + 2, 1, -1, 16)
        ornate.corner(p, r.right() + 2, r.bottom() + 2, -1, -1, 16)
        p.end()


class Medallion(QWidget):
    """Stat plate: the same bronze cell as the item slots, the value large, its name underneath."""

    def __init__(self, caption: str, color: str = theme.TEXT, parent=None):
        super().__init__(parent)
        self.setMinimumSize(84, 70)   # four in a row: they narrow with the column instead of overlapping
        self.setMaximumSize(104, 70)
        self.caption, self.color, self.value = caption, color, "—"

    def set_value(self, v: str):
        self.value = v
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        ornate.frame(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), radius=3, corners=False)
        f = QFont(theme.FONT_FAMILY)
        f.setPointSizeF(15 if len(self.value) < 6 else 12)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(self.color))
        p.drawText(QRectF(0, 6, self.width(), 34), Qt.AlignCenter, self.value)
        f.setPointSizeF(9.5)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(4, 40, self.width() - 8, 26), Qt.AlignHCenter | Qt.AlignTop, self.caption)
        p.end()


class ItemDialog(QDialog):
    def __init__(self, gd, slot: str, item: Item | None, parent=None):
        super().__init__(parent)
        self.gd = gd
        self.setWindowTitle(SLOTS[slot][0])
        self.setMinimumWidth(620)
        self.removed = False
        kinds = SLOTS[slot][1]
        it = item or Item(kind=kinds[0])
        self.orig = it   # fields the editor does not show (level, granted skills) are kept from here
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.icon = QLabel()
        top.addWidget(self.icon)
        form = QFormLayout()
        self.kind = QComboBox()
        for k in kinds:
            self.kind.addItem(icons.qicon(icons.item(k, 24)), KIND_NAMES.get(k, k), k)
        self.kind.setCurrentIndex(max(0, self.kind.findData(it.kind)))
        self.kind.setEnabled(len(kinds) > 1)
        self.name = QLineEdit(it.name)
        self.name.setPlaceholderText("Как называется в игре (можно не писать)")
        self.rarity = QComboBox()
        for k, (n, color) in RARITIES.items():
            self.rarity.addItem(n, k)
            self.rarity.setItemData(self.rarity.count() - 1, QColor(color), Qt.ForegroundRole)
        self.rarity.setCurrentIndex(max(0, self.rarity.findData(it.rarity)))
        form.addRow("Тип", self.kind)
        form.addRow("Название", self.name)
        form.addRow("Редкость", self.rarity)
        top.addLayout(form, 1)
        v.addLayout(top)

        self.wbox = ornate.Panel("Оружие")
        wf = QFormLayout(self.wbox)
        self.wmin, self.wmax, self.wcrit = QSpinBox(), QSpinBox(), QSpinBox()
        for sp in (self.wmin, self.wmax):
            sp.setRange(0, 9999)
        self.wcrit.setRange(0, 100)
        self.wcrit.setSuffix(" %")
        self.wmin.setValue(it.min)
        self.wmax.setValue(it.max)
        self.wcrit.setValue(it.crit_chance)
        dmg = QHBoxLayout()
        dmg.addWidget(self.wmin)
        dmg.addWidget(QLabel("до"))
        dmg.addWidget(self.wmax)
        self.dtype = QComboBox()
        for d in DAMAGE_TYPES:
            self.dtype.addItem(gd.damage_name(d), d)
        self.dtype.setCurrentIndex(max(0, self.dtype.findData(it.damage_type)))
        wf.addRow("Урон", dmg)
        wf.addRow("Тип урона", self.dtype)
        wf.addRow("Шанс крита", self.wcrit)
        v.addWidget(self.wbox)

        self.abox = ornate.Panel("Броня")
        af = QFormLayout(self.abox)
        self.phys, self.magic = QSpinBox(), QSpinBox()
        for sp in (self.phys, self.magic):
            sp.setRange(0, 9999)
        self.phys.setValue(it.phys_armor)
        self.magic.setValue(it.magic_armor)
        af.addRow("Физическая", self.phys)
        af.addRow("Магическая", self.magic)
        v.addWidget(self.abox)

        bbox = ornate.Panel("Бонусы, как написано на предмете")
        bl = QVBoxLayout(bbox)
        cap = QLabel("Быстро добавить:")
        cap.setObjectName("muted")
        bl.addWidget(cap)
        chips = QGridLayout()
        chips.setSpacing(4)
        for i, key in enumerate(QUICK):
            c = QPushButton("+1 крит %" if key == "crit_chance" else f"+1 {gd.name(key)}")
            if key != "crit_chance":
                c.setIcon(icons.qicon(icons.stat(key, 20)))
            c.setToolTip("Повторное нажатие прибавляет ещё 1")
            c.clicked.connect(lambda _c=False, k=key: self._quick(k))
            chips.addWidget(c, i // 3, i % 3)
        bl.addLayout(chips)
        self.blay = QVBoxLayout()
        bl.addLayout(self.blay)
        self.bonus_rows: list = []
        for k, val in it.bonuses.items():
            self._add_bonus(k, val)
        add = QPushButton("Другой бонус")
        add.clicked.connect(lambda: self._add_bonus("warfare", 1))
        bl.addWidget(add, 0, Qt.AlignLeft)
        v.addWidget(bbox)

        btns = QDialogButtonBox()
        btns.addButton("Сохранить", QDialogButtonBox.AcceptRole).setObjectName("primary")
        if item:
            rm = btns.addButton("Снять предмет", QDialogButtonBox.DestructiveRole)
            rm.clicked.connect(self._remove)
        btns.addButton("Отмена", QDialogButtonBox.RejectRole)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        v.addWidget(btns)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.rarity.currentIndexChanged.connect(self._update_icon)
        self._kind_changed(initial=True)

    def _stat_combo(self, current: str) -> QComboBox:
        c = QComboBox()
        for group, keys in (("Атрибуты", ATTRIBUTES), ("Способности", COMBAT_ABILITIES), ("Гражданские", CIVIL),
                            ("Особые", list(SPECIAL_STATS))):
            c.addItem(group, None)
            c.model().item(c.count() - 1).setEnabled(False)
            for k in keys:
                c.addItem(icons.qicon(icons.stat(k, 20)), stat_name(self.gd, k), k)
        c.setCurrentIndex(max(0, c.findData(current)))
        return c

    def _quick(self, key: str):
        for _row, combo, spin in self.bonus_rows:
            if combo.currentData() == key:
                spin.setValue(spin.value() + 1)
                return
        self._add_bonus(key, 1)

    def _add_bonus(self, key: str, val: int):
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        combo = self._stat_combo(key)
        spin = QSpinBox()
        spin.setRange(-50, 500)
        spin.setValue(val)
        x = QPushButton("✕", objectName="step")
        x.setToolTip("Убрать бонус")
        h.addWidget(combo, 1)
        h.addWidget(spin)
        h.addWidget(x)
        entry = (row, combo, spin)
        x.clicked.connect(lambda: (self.bonus_rows.remove(entry), row.deleteLater()))
        self.bonus_rows.append(entry)
        self.blay.addWidget(row)

    def _kind_changed(self, *_a, initial=False):
        k = self.kind.currentData()
        weapon = k in WEAPONS
        self.wbox.setVisible(weapon)
        self.abox.setVisible(not weapon and k not in ("ring", "amulet"))
        if weapon and not initial:
            self.dtype.setCurrentIndex(self.dtype.findData(WEAPONS[k][3]))
        self._update_icon()
        self.adjustSize()

    def _update_icon(self, *_):
        self.icon.setPixmap(framed_rarity(icons.item(self.kind.currentData()), 72, self.rarity.currentData()))

    def _remove(self):
        self.removed = True
        self.accept()

    def result_item(self) -> Item:
        k = self.kind.currentData()
        bonuses: dict[str, int] = {}
        for _row, combo, spin in self.bonus_rows:
            if combo.currentData() and spin.value():
                bonuses[combo.currentData()] = bonuses.get(combo.currentData(), 0) + spin.value()
        weapon = k in WEAPONS
        return Item(kind=k, name=self.name.text().strip(), rarity=self.rarity.currentData(),
                    min=self.wmin.value() if weapon else 0,
                    max=max(self.wmin.value(), self.wmax.value()) if weapon else 0,
                    damage_type=self.dtype.currentData() if weapon else "Physical",
                    crit_chance=self.wcrit.value() if weapon else 0,
                    phys_armor=0 if weapon else self.phys.value(), magic_armor=0 if weapon else self.magic.value(),
                    bonuses=bonuses, level=self.orig.level, skills=list(self.orig.skills))


class Drawer(QFrame):
    """Panel that slides in from the right edge of its parent."""

    WIDTH = 560

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet(f"Drawer {{ background: #17120d; border-left: 1px solid {theme.GOLD}; }}")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(16, 14, 16, 14)
        self.anim = QPropertyAnimation(self, b"pos", self)
        self.anim.setDuration(260)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.finished.connect(self._after_slide)
        self._closing = False
        self.hide()

    def _after_slide(self):
        if self._closing:
            self.hide()

    def open(self, widget: QWidget):
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.lay.addWidget(widget)
        par = self.parentWidget()
        self._closing = False
        self.anim.stop()
        start = self.pos() if self.isVisible() else QPoint(par.width(), 0)   # already open: no re-slide
        self.setGeometry(start.x(), 0, self.WIDTH, par.height())
        self.show()
        self.raise_()
        self.anim.setStartValue(start)
        self.anim.setEndValue(QPoint(par.width() - self.WIDTH, 0))
        self.anim.start()

    def close_drawer(self):
        par = self.parentWidget()
        self._closing = True
        self.anim.stop()
        self.anim.setStartValue(self.pos())
        self.anim.setEndValue(QPoint(par.width(), 0))
        self.anim.start()

    def fit(self):
        if self.isVisible() and not self._closing:
            self.anim.stop()
            par = self.parentWidget()
            self.setGeometry(par.width() - self.WIDTH, 0, self.WIDTH, par.height())


class EquipmentTab(QWidget):
    changed = Signal()
    message = Signal(str)

    def __init__(self, rules: Rules, get_build, parent=None):
        super().__init__(parent)
        self.rules, self.gd, self._get = rules, rules.gd, get_build
        root = QHBoxLayout(self)

        doll = Doll()
        g = QGridLayout(doll)
        g.setContentsMargins(30, 26, 30, 18)
        g.setVerticalSpacing(4)
        self.slots: dict[str, Slot] = {}
        layout = {"helmet": (0, 0), "chest": (1, 0), "gloves": (2, 0), "legs": (3, 0), "boots": (4, 0),
                  "amulet": (0, 2), "ring1": (1, 2), "ring2": (2, 2), "belt": (3, 2)}
        for slot, (r, c) in layout.items():
            g.addWidget(self._slot(slot), r, c, Qt.AlignCenter)

        center = QVBoxLayout()
        center.setSpacing(6)
        self.arch = PortraitArch()
        self.hero = QLabel(alignment=Qt.AlignCenter)
        self.hero.setStyleSheet(f"font-size: 20pt; font-weight: 700; color: {theme.GOLD_HI}; background: transparent;")
        self.sub = QLabel(alignment=Qt.AlignCenter)
        self.sub.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        meds = QHBoxLayout()
        meds.setSpacing(4)
        self.m_phys = Medallion("физ. броня", "#c9d2dc")
        self.m_mag = Medallion("маг. броня", "#8fb4f0")
        self.m_dmg = Medallion("удар оружием", theme.GOLD_HI)
        self.m_crit = Medallion("шанс крита", theme.TEXT)
        for m in (self.m_phys, self.m_mag, self.m_dmg, self.m_crit):
            meds.addWidget(m)
        center.addStretch()
        center.addWidget(self.arch, 0, Qt.AlignHCenter)
        center.addWidget(self.hero)
        center.addWidget(self.sub)
        center.addSpacing(6)
        center.addLayout(meds)
        center.addStretch()
        cw = QWidget()
        cw.setStyleSheet("background: transparent;")
        cw.setLayout(center)
        cw.setMinimumWidth(400)
        g.addWidget(cw, 0, 1, 4, 1)
        hands = QHBoxLayout()
        hands.addStretch()
        hands.addWidget(self._slot("main_hand"))
        hands.addSpacing(24)
        hands.addWidget(self._slot("off_hand"))
        hands.addStretch()
        g.addLayout(hands, 4, 1)
        hint = QLabel("Левый клик: надеть или изменить предмет. Правый клик: меню.", alignment=Qt.AlignCenter)
        hint.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        g.addWidget(hint, 5, 0, 1, 3)
        root.addWidget(doll, 3)

        side = ornate.Panel("Бонусы предметов")
        sv = QVBoxLayout(side)
        sv.setContentsMargins(8, 4, 8, 4)
        host = QWidget()
        host.setStyleSheet("background: transparent;")
        self.totals = QVBoxLayout(host)
        self.totals.setContentsMargins(0, 0, 4, 0)
        self.totals.setSpacing(1)
        self.totals.setAlignment(Qt.AlignTop)
        tsc = QScrollArea(objectName="plain")   # a long list scrolls here instead of stretching the whole page
        tsc.setWidget(host)
        tsc.setWidgetResizable(True)
        tsc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        tsc.viewport().setAutoFillBackground(False)
        sv.addWidget(tsc, 1)
        side.setMaximumWidth(360)
        root.addWidget(side, 1)

        self.drawer = Drawer(self)
        self._editing = None
        self.card = ItemCard(self.gd, self)
        self._card_slot = None
        self._card_timer = QTimer(self, singleShot=True, interval=220)
        self._card_timer.timeout.connect(self._show_card)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.drawer.fit()

    def _slot(self, slot: str) -> Slot:
        s = Slot(slot, self.gd)
        s.edit.connect(self._edit)
        s.clear.connect(self._clear)
        s.hovered.connect(self._hover)
        self.slots[slot] = s
        return s

    # ---- item card on hover ------------------------------------------------------------------
    def _hover(self, slot: str, entered: bool):
        if entered and self._get() and self._get().equipment.get(slot):
            self._card_slot = slot
            self._card_timer.start()
        else:
            self._card_timer.stop()
            self._card_slot = None
            self.card.hide()

    def _show_card(self):
        b = self._get()
        it = b.equipment.get(self._card_slot) if b and self._card_slot else None
        if not it or not self.isVisible():
            return
        self.card.set_item(it, "Левый клик: изменить · правый клик: меню")
        self.card.show_near(self.slots[self._card_slot])

    def hideEvent(self, e):
        self.card.hide()
        super().hideEvent(e)

    def _edit(self, slot: str):
        b = self._get()
        dlg = ItemDialog(self.gd, slot, b.equipment.get(slot), self.drawer)
        dlg.setWindowFlags(Qt.Widget)
        dlg.setMinimumWidth(0)
        title = QLabel(SLOTS[slot][0])
        title.setStyleSheet(f"color: {theme.GOLD_HI}; font-size: 16pt; font-weight: 700;")
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.addWidget(title)
        bl.addWidget(dlg)
        bl.addStretch()
        sc = QScrollArea()
        sc.setWidget(box)
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        box = sc
        dlg.accepted.connect(lambda d=dlg, s=slot: self._apply(s, d))
        dlg.finished.connect(lambda _r: self.drawer.close_drawer())
        self.drawer.open(box)
        dlg.show()

    def _apply(self, slot: str, dlg):
        b = self._get()
        if dlg.removed:
            self._clear(slot)
            return
        it = dlg.result_item()
        b.equipment[slot] = it
        if slot == "main_hand" and it.is_two_handed and b.equipment.pop("off_hand", None):
            self.message.emit(f"«{it.title()}» двуручное, вторая рука освобождена")
        else:
            self.message.emit(f"Надето: {it.title()}")
        self.changed.emit()

    def _clear(self, slot: str):
        it = self._get().equipment.pop(slot, None)
        if it:
            self.message.emit(f"Снято: {it.title()}")
            self.changed.emit()

    def refresh(self):
        b: Build = self._get()
        main = b.equipment.get("main_hand")
        for slot, w in self.slots.items():
            blocked = "занята двуручным оружием" if slot == "off_hand" and main and main.is_two_handed else ""
            it = b.equipment.get(slot)
            w.show_item(it, blocked)
            w.setToolTip("")
        self.arch.set_hero(b)
        self.hero.setText(b.name)
        self.sub.setText(f"{RACES.get(b.race, b.race)}, {b.level} уровень")
        g = b.gear()
        self.m_phys.set_value(str(g.phys_armor) if g.phys_armor else "—")
        self.m_mag.set_value(str(g.magic_armor) if g.magic_armor else "—")
        if b.main_weapon():
            b2 = b.copy()
            b2.attack, b2.high_ground, b2.backstab = "", False, False
            d = self.rules.damage(b2)
            self.m_dmg.set_value(f"{d.lo:.0f}–{d.hi:.0f}")
            self.m_crit.set_value(f"{d.crit_chance:.0f}%")
        else:
            self.m_dmg.set_value("—")
            self.m_crit.set_value("—")

        while self.totals.count():
            item = self.totals.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        sections = []
        for title, group, keys in (("Атрибуты", g.attributes, ATTRIBUTES),
                                   ("Боевые способности", g.abilities, COMBAT_ABILITIES),
                                   ("Гражданские", g.civil, CIVIL)):
            sections.append((title, [(k, self.gd.name(k), f"{group[k]:+d}") for k in keys if group.get(k)]))
        special = [(k, special_label(k), special_value(k, getattr(g, k))) for k in SPECIAL_STATS if getattr(g, k)]
        sections.append(("Сопротивления", [x for x in special if x[0].startswith("res")]))
        sections.append(("Прочее", [x for x in special if not x[0].startswith("res")]))
        sections.append(("Навыки с предметов", [(None, self.gd.skill_name(sk), "") for sk in g.skills]))
        sections = [(t, rows) for t, rows in sections if rows]
        rows2 = [r for _t, rows in sections for r in rows]
        if not rows2:
            empty = QLabel("Наденьте предметы с бонусами, и они сложатся здесь.")
            empty.setObjectName("muted")
            empty.setWordWrap(True)
            self.totals.addWidget(empty)
        for si, (title, rows) in enumerate(sections):
            head = QLabel(title)
            head.setStyleSheet(f"color: {theme.GOLD}; font-size: 10.5pt; font-weight: 700; letter-spacing: 1px;"
                               f" background: transparent; border-bottom: 1px solid #4a3820;"
                               f" padding: {10 if si else 0}px 0 3px 0;")
            self.totals.addWidget(head)
            for i, (key, name, val) in enumerate(rows):
                w = QWidget()
                w.setAttribute(Qt.WA_StyledBackground)
                w.setStyleSheet("background: rgba(201,164,101,0.06);" if i % 2 else "background: transparent;")
                h = QHBoxLayout(w)
                h.setContentsMargins(4, 2, 6, 2)
                h.setSpacing(8)
                ic = QLabel()
                has_icon = key and key in ATTRIBUTES + COMBAT_ABILITIES + CIVIL
                if has_icon:
                    ic.setPixmap(icons.stat(key, 22))
                ic.setFixedSize(24 if has_icon else 0, 24)
                n = QLabel(name)
                n.setStyleSheet("background: transparent;")
                v = QLabel(val)
                v.setMinimumWidth(64)
                v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                good = not val.startswith("-")
                v.setStyleSheet(f"color: {theme.OK if good else theme.BAD}; font-weight: 700; background: transparent;")
                h.addWidget(ic)
                h.addWidget(n, 1)
                h.addWidget(v)
                self.totals.addWidget(w)

    def _tooltip(self, it: Item) -> str:
        color = RARITIES.get(it.rarity, RARITIES["common"])[1]
        lines = [f"<b style='color:{color}'>{it.title()}</b>",
                 f"<span style='color:{theme.MUTED}'>{RARITIES.get(it.rarity, ('', ''))[0]}, "
                 f"{KIND_NAMES.get(it.kind, it.kind).lower()}, {it.level} уровень</span>"]
        if it.is_weapon:
            lines.append(f"Урон {it.min}–{it.max}, {self.gd.damage_name(it.damage_type).lower()}")
        if it.phys_armor or it.magic_armor:
            lines.append(f"Броня: физическая {it.phys_armor}, магическая {it.magic_armor}")
        lines += [short_stat(self.gd, k, v) for k, v in it.bonuses.items()]
        lines += [f"<span style='color:{theme.GOLD_HI}'>Даёт навык: {self.gd.skill_name(sk)}</span>"
                  for sk in it.skills]
        return "<br>".join(lines)
