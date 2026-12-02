from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QToolButton, QVBoxLayout, QWidget)

from .. import advisor, bridge
from ..calc import GOALS, Rules, effect_text
from ..gamedata import ATTRIBUTES, CIVIL, DEFENCE_ABILITIES, SCHOOLS, WEAPON_ABILITIES
from ..model import Build
from . import anim, icons, ornate, skill_text, theme
from .damage_view import DAMAGE_COLORS, BudgetBar, DamageCard
from .widgets import InfoDot, PointRow

ATTR_TIPS = {
    "strength": "Каждое очко выше 10 даёт +5% урона мечами, топорами, булавами и молотами, "
                "а также навыкам Военного дела и Превращения.",
    "finesse": "Каждое очко выше 10 даёт +5% урона кинжалами, копьями, луками и арбалетами, "
               "а также навыкам Охоты и Искусства убийства.",
    "intelligence": "Каждое очко выше 10 даёт +5% урона посохами, жезлами и заклинаниями стихий.",
    "constitution": "Каждое очко выше 10 даёт +7% к здоровью.",
    "memory": "Каждое очко выше 10 даёт ещё одну ячейку памяти для навыков.",
    "wits": "Каждое очко выше 10 даёт +1% к шансу крита и +1 к инициативе.",
}
ABILITY_TIPS = {
    "warfare": "За очко весь физический урон становится больше на 5%.",
    "huntsman": "За очко +5% к урону с возвышенности.",
    "scoundrel": "За очко +5% к критическому урону и чуть выше скорость.",
    "pyrokinetic": "За очко весь урон огнём становится больше на 5%.",
    "hydrosophist": "За очко +5% урона водой, лечения и восстановления магической брони.",
    "aerotheurge": "За очко весь урон воздухом становится больше на 5%.",
    "geomancer": "За очко +5% урона землёй и ядом и восстановления физической брони.",
    "necromancer": "За очко герой лечится на 10% урона, нанесённого по здоровью врага.",
    "summoning": "За очко призванные существа получают +10% ко всем характеристикам.",
    "polymorph": "За очко даёт одно свободное очко атрибутов.",
    "single_handed": "За очко +5% урона и +5% точности, если во второй руке щит или ничего.",
    "two_handed": "За очко +5% урона и +5% к критическому урону с двуручным оружием, посохом или копьём.",
    "ranged": "За очко +5% урона и +1% к шансу крита с луком или арбалетом.",
    "dual_wielding": "За очко +5% урона и +1% уклонения с двумя оружиями.",
    "leadership": "Союзники рядом получают +2% уклонения и +3% к сопротивлениям за очко. На самого героя не действует.",
    "perseverance": "Восстанавливает броню, когда герой приходит в себя после оглушения или падения.",
    "retribution": "За очко герой отражает 5% полученного урона обратно.",
    "bartering": "Цены у торговцев лучше.",
    "lucky_charm": "В сундуках и на телах чаще попадается добыча.",
    "persuasion": "Легче уговорить собеседника в диалоге.",
    "loremaster": "Опознаёт предметы и показывает сведения о врагах.",
    "telekinesis": "Двигает тяжёлые предметы на расстоянии.",
    "sneaking": "Помогает двигаться незаметно.",
    "thievery": "Кражи из карманов и взлом замков.",
}


def pct(v: float) -> str:
    return f"{v * 100:+.0f}%"


class StatBlock(QWidget):
    """Big number with a caption under it."""

    def __init__(self, caption: str, color: str = theme.GOLD_HI, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.num = QLabel(alignment=Qt.AlignLeft)
        self.num.setStyleSheet(f"font-size: 22pt; font-weight: 700; color: {color};")
        self.cap = QLabel(caption)
        self.cap.setStyleSheet(f"font-size: 10pt; color: {theme.MUTED};")
        v.addWidget(self.num)
        v.addWidget(self.cap)
        self.counter = anim.Counter(self.num, lambda x: f"{x:.0f}")


class HintRow(QWidget):
    invest = Signal(str, str)   # key, kind

    def __init__(self, big: bool = False, parent=None):
        super().__init__(parent)
        self.big = big
        h = QHBoxLayout(self)
        h.setContentsMargins(6 if big else 0, 6 if big else 1, 6 if big else 0, 8 if big else 1)
        h.setSpacing(10 if big else 8)
        self.icon = QLabel()
        self.icon.setFixedSize(40 if big else 24, 40 if big else 24)
        self.name = QLabel()
        self.name.setMinimumWidth(100)
        self.bar = QFrame()
        self.bar.setFixedHeight(6)
        self.bar_host = QWidget()
        self.bar_host.setFixedWidth(40)
        bh = QHBoxLayout(self.bar_host)
        bh.setContentsMargins(0, 0, 0, 0)
        bh.addWidget(self.bar)
        bh.addStretch()
        self.val = QLabel()
        self.val.setMinimumWidth(84)
        self.btn = QPushButton("+", objectName="step")
        self.btn.clicked.connect(lambda: self.invest.emit(self.key, self.kind))
        h.addWidget(self.icon)
        if big:   # the best choice reads as a sentence: what, how much, one button
            col = QVBoxLayout()
            col.setSpacing(0)
            self.cap = QLabel("Лучше всего сейчас")
            self.cap.setStyleSheet(f"color: {theme.MUTED}; font-size: 10pt; background: transparent;")
            col.addWidget(self.cap)
            col.addWidget(self.name)
            col.addWidget(self.val)
            h.addLayout(col, 1)
            self.bar_host.hide()
            self.btn.hide()   # the + buttons on the rows above do the investing
        else:
            h.addWidget(self.name, 1)
            h.addWidget(self.bar_host)
            h.addWidget(self.val)
            h.addWidget(self.btn)
        self.key = self.kind = ""

    def set(self, key, kind, name, gain, best_gain, text, can, best):
        self.key, self.kind = key, kind
        self.icon.setPixmap(icons.stat(key, 40 if self.big else 24))
        color = theme.GOLD_HI if best else theme.TEXT
        self.name.setText(name)
        if self.big:
            self.name.setStyleSheet(f"color: {theme.GOLD_HI}; font-size: 15pt; font-weight: 700; background: transparent;")
            self.val.setText(text)
            self.val.setStyleSheet(f"color: {theme.SOURCE}; font-size: 12pt; background: transparent;")
            return
        self.name.setStyleSheet(f"color: {color};" + ("font-weight: 700;" if best else ""))
        w = int(38 * gain / best_gain) if best_gain > 0 and gain > 0 else 0
        self.bar.setFixedWidth(max(w, 2))
        self.bar.setStyleSheet(f"background: {theme.GOLD if best else theme.BORDER}; border-radius: 3px;")
        self.val.setText(text)
        self.val.setStyleSheet(f"color: {color};")
        self.btn.setEnabled(can)
        self.btn.setToolTip("Вложить очко сюда" if can else "Свободных очков нет")


class AttackRow(QFrame):
    """One way to hit: icon, name, a "?" with what it does, average damage and damage per action point."""
    picked = Signal(str)

    def __init__(self, sid: str, pm, name: str, parent=None):
        super().__init__(parent)
        self.sid = sid
        self.selected = False
        self.hover = False
        self.setCursor(Qt.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 2, 8, 2)
        h.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(icons.framed(pm, 28))
        ic.setFixedSize(28, 28)
        self.name = QLabel(name)
        self.name.setStyleSheet("background: transparent;")
        self.info = InfoDot("")
        self.avg = QLabel(alignment=Qt.AlignRight | Qt.AlignVCenter)
        self.avg.setFixedWidth(64)
        self.per_ap = QLabel(alignment=Qt.AlignRight | Qt.AlignVCenter)
        self.per_ap.setFixedWidth(60)
        h.addWidget(ic)
        h.addWidget(self.name)
        h.addWidget(self.info)
        h.addStretch(1)
        h.addWidget(self.avg)
        h.addWidget(self.per_ap)

    def set_values(self, avg: float, per_ap: float, top: bool, tip: str):
        self.avg.setText(f"{avg:.0f}")
        self.per_ap.setText(f"{per_ap:.0f}")
        color = theme.GOLD_HI if top else theme.TEXT
        self.avg.setStyleSheet(f"color: {color}; font-weight: {700 if top else 400}; background: transparent;")
        self.per_ap.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        self.info.set_text(tip)

    def set_selected(self, on: bool):
        if on != self.selected:
            self.selected = on
            self.name.setStyleSheet(f"color: {theme.GOLD_HI if on else theme.TEXT}; background: transparent;"
                                    + ("font-weight: 700;" if on else ""))
            self.update()

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.picked.emit(self.sid)

    def paintEvent(self, e):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor, QPainter
        p = QPainter(self)
        r = QRectF(self.rect())
        if self.selected:
            p.fillRect(r, QColor(92, 207, 230, 26))
            p.fillRect(QRectF(0, 3, 3, r.height() - 6), QColor(theme.SOURCE))
        elif self.hover:
            p.fillRect(r, QColor(201, 164, 101, 18))
        p.end()


class CharacterTab(QWidget):
    changed = Signal()
    message = Signal(str)
    go_equipment = Signal()

    def __init__(self, rules: Rules, get_build, parent=None):
        super().__init__(parent)
        self.rules, self.gd, self._get = rules, rules.gd, get_build
        self._updating = False
        self._animate = False
        root = QHBoxLayout(self)

        # ---------- left & middle: points (one page, no scrolling) ----------
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(6)
        self.rows: dict[str, PointRow] = {}
        self.attr_box = ornate.Panel("Атрибуты")
        al = QVBoxLayout(self.attr_box)
        al.setSpacing(0)
        self.attr_budget = BudgetBar(theme.GOLD)
        al.addWidget(self.attr_budget)
        for a in ATTRIBUTES:
            al.addWidget(self._row(a, None, ATTR_TIPS[a], "attributes"))
        lv.addWidget(self.attr_box)
        self.civil_box = ornate.Panel("Гражданские способности")
        vl = QVBoxLayout(self.civil_box)
        vl.setSpacing(0)
        self.civil_budget = BudgetBar("#7fb08a")
        vl.addWidget(self.civil_budget)
        for a in CIVIL:
            vl.addWidget(self._row(a, None, ABILITY_TIPS.get(a, ""), "civil"))
        lv.addWidget(self.civil_box)
        self.hints_box = ornate.Panel("Куда вложить следующее очко")
        lv.insertWidget(0, self.hints_box)
        lv.addStretch()

        mid = QWidget()
        mv = QVBoxLayout(mid)
        mv.setContentsMargins(0, 0, 0, 0)
        self.combat_box = ornate.Panel("Боевые способности")
        cl = QVBoxLayout(self.combat_box)
        cl.setSpacing(0)
        self.combat_budget = BudgetBar("#d98c4f")
        cl.addWidget(self.combat_budget)
        for title, keys in (("Школы", SCHOOLS), ("Оружие", WEAPON_ABILITIES), ("Защита", DEFENCE_ABILITIES)):
            h = QLabel(title)
            h.setObjectName("muted")
            h.setContentsMargins(4, 6, 0, 2)
            cl.addWidget(h)
            for a in keys:
                cl.addWidget(self._row(a, theme.SCHOOL_COLORS.get(a), ABILITY_TIPS.get(a, ""), "abilities"))
        mv.addWidget(self.combat_box)
        mv.addStretch()
        root.addWidget(left, 4)
        root.addWidget(mid, 4)

        # ---------- right: damage ----------
        right = QVBoxLayout()
        abox = ornate.Panel("Урон")
        av = QVBoxLayout(abox)
        av.setSpacing(8)
        head = QHBoxLayout()
        head.setContentsMargins(8, 0, 8, 0)
        cap = QLabel("Чем бить")
        cap.setToolTip("Нажмите на строку, чтобы разобрать её урон ниже")
        cap.setObjectName("muted")
        head.addWidget(cap, 1)
        for text, w in (("в среднем", 64), ("за 1 ОД", 60)):
            lab = QLabel(text, alignment=Qt.AlignRight)
            lab.setStyleSheet(f"color: {theme.MUTED}; font-size: 10pt;")
            lab.setFixedWidth(w)
            head.addWidget(lab)
        av.addLayout(head)
        self.attacks_box = QVBoxLayout()
        self.attacks_box.setSpacing(1)
        av.addLayout(self.attacks_box)
        self.more_attacks = QPushButton()
        self.more_attacks.setCursor(Qt.PointingHandCursor)
        self.more_attacks.setStyleSheet(f"QPushButton {{ border: none; background: transparent; color: {theme.GOLD};"
                                        " text-decoration: underline; text-align: left; padding: 2px 8px; }}")
        self.more_attacks.clicked.connect(self._toggle_attacks)
        av.addWidget(self.more_attacks)
        self._all_attacks = False
        self._attack_ids: list[str] = []
        self.attack_rows: list[AttackRow] = []

        toggles = QHBoxLayout()
        self.high = QCheckBox("Цель ниже героя")
        self.high.setToolTip("Бонус высоты: +20% урона и ещё +5% за каждое очко Мастерства охоты. "
                             "Нужна разница высот около 2,5 м, поэтому в ближнем бою он бывает редко.")
        self.back = QCheckBox("Удар в спину")
        self.back.setToolTip("Кинжал, ударивший в спину, всегда наносит критический урон.")
        self.high.toggled.connect(self._toggles_changed)
        self.back.toggled.connect(self._toggles_changed)
        toggles.addWidget(self.high)
        toggles.addWidget(self.back)
        toggles.addStretch()
        av.addLayout(toggles)

        self.card = DamageCard()
        av.addWidget(self.card)
        cap2 = QLabel("Как складывается урон")
        cap2.setObjectName("muted")
        av.addSpacing(4)
        av.addWidget(cap2)
        self.formula = QLabel(textFormat=Qt.RichText, wordWrap=True)
        self.formula.setStyleSheet("background: transparent;")
        av.addWidget(self.formula)
        self.notes = QLabel(wordWrap=True)
        self.notes.setObjectName("muted")
        av.addWidget(self.notes)
        self.weapon_lbl = QLabel(textFormat=Qt.RichText, wordWrap=True)
        self.weapon_lbl.linkActivated.connect(lambda _l: self.go_equipment.emit())
        av.addWidget(self.weapon_lbl)
        right.addWidget(abox)
        if advisor.available():
            ask = QPushButton("Спросить советника")
            ask.setToolTip("Советник объяснит цифры этого героя: почему мало урона, куда вложить очки, "
                           "что не так в билде")
            ask.setCursor(Qt.PointingHandCursor)
            ask.clicked.connect(self._open_advisor)
            right.addWidget(ask)

        hv = QVBoxLayout(self.hints_box)
        hv.setSpacing(0)
        goal_row = QHBoxLayout()
        goal_row.setContentsMargins(0, 0, 0, 4)
        goal_lbl = QLabel("Цель:")
        goal_lbl.setStyleSheet(f"color: {theme.MUTED};")
        self.goal = QComboBox()
        for key, label in GOALS.items():
            self.goal.addItem(label, key)
        self.goal.setToolTip("Что важнее для этого героя. Подсказка ищет очко, которое лучше всего растит это.")
        self.goal.currentIndexChanged.connect(self._goal_changed)
        goal_row.addWidget(goal_lbl)
        goal_row.addWidget(self.goal)
        goal_row.addStretch()
        hv.addLayout(goal_row)
        self.hint_sub = QLabel()   # explanation lives in the box tooltip to save height
        self.hint_rows = [HintRow(big=True)] + [HintRow() for _ in range(4)]
        for hr in self.hint_rows:
            hr.invest.connect(self._invest)
            hv.addWidget(hr)

        self.problems = QLabel(objectName="bad", wordWrap=True)
        right.addWidget(self.problems)
        right.addStretch()
        right.setContentsMargins(0, 0, 0, 0)
        rw = QWidget()
        rw.setLayout(right)
        rw.setMinimumWidth(400)
        root.addWidget(rw, 5)

    # ------------------------------------------------------------------------------------
    def _row(self, key, color, tip, group) -> PointRow:
        r = PointRow(key, self.gd.name(key), color, tip)
        r.changed.connect(lambda k, d, g=group: self._points(g, k, d))
        self.rows[key] = r
        return r

    def _points(self, group, key, delta):
        d = getattr(self._get(), group)
        d[key] = max(0, d.get(key, 0) + delta)
        self._animate = True
        self.changed.emit()

    def _invest(self, key: str, kind: str):
        b = self._get()
        group = b.attributes if kind == "attribute" else b.abilities
        group[key] = group.get(key, 0) + 1
        self.rows[key].mark_clicked()
        self._animate = True
        self.message.emit(f"+1 {self.gd.name(key)}")
        self.changed.emit()

    def _toggles_changed(self, *_):
        if self._updating:
            return
        b = self._get()
        b.high_ground = self.high.isChecked()
        b.backstab = self.back.isChecked()
        self._animate = True
        self.changed.emit()

    def _pick_attack(self, sid: str):
        b = self._get()
        b.attack = sid
        self._animate = True
        QTimer.singleShot(0, self.changed.emit)

    def snap(self):
        """Next refresh shows numbers without easing (hero switched)."""
        self._animate = False

    # ------------------------------------------------------------------------------------
    def refresh(self):
        self._updating = True
        try:
            self._refresh()
        finally:
            self._updating = False
            self._animate = False

    def _formula(self, b: Build, d) -> str:
        """Damage as one line of arithmetic, base times each multiplier, with a short key under it."""
        accent = DAMAGE_COLORS.get(d.damage_type, theme.GOLD_HI)
        mult = (1 + d.add_total) * (1 + (d.school_part[1] if d.school_part else 0)) * (1 + d.high_ground)
        base = d.hit / mult if mult else d.hit
        if d.uses_weapon:
            w = b.main_weapon()
            extra = "".join(f" + {lo}–{hi} {self.gd.damage_name(t).lower()}" for t, (lo, hi) in w.extra_damage.items())                 if w else ""
            detail = f"оружие {d.base_lo:.0f}–{d.base_hi:.0f}{extra}" if w else "удар кулаком"
        else:
            detail = f"базовый урон заклинаний на {b.level} уровне"
        if d.skill_mult != 1:
            detail += f", сила навыка ×{d.skill_mult:.2f}"
        mt = theme.MUTED
        terms = [(f"{base:.0f}", theme.TEXT, detail)]
        adds = [(n, x) for n, x in d.add_parts if x]
        if adds:
            terms.append((f"×{1 + d.add_total:.2f}", theme.GOLD,
                          f"прибавки {pct(d.add_total)}: " + ", ".join(f"{n} {pct(x)}" for n, x in adds)))
        if d.school_part:
            key = next((k for k in SCHOOLS if self.gd.name(k) == d.school_part[0]), "")
            terms.append((f"×{1 + d.school_part[1]:.2f}", theme.SCHOOL_COLORS.get(key, theme.GOLD_HI),
                          f"школа: {d.school_part[0]}"))
        if d.high_ground:
            terms.append((f"×{1 + d.high_ground:.2f}", "#9cc25f", "высота: цель ниже героя"))
        line = " ".join(f"<span style='color:{c}'>{t}</span>" for t, c, _x in terms)
        html = [f"<div style='font-size:17pt'>{line} <span style='color:{mt}'>=</span> "
                f"<b style='color:{accent}'>{d.hit:.0f}</b></div>"]
        if d.crit_multiplier:
            html.append(f"<div style='font-size:12pt; margin-top:2px'>с критами в среднем "
                        f"<b style='color:{theme.GOLD_HI}'>{d.expected:.0f}</b>"
                        f"<span style='color:{mt}'>: крит {d.crit_multiplier:.0f}% урона, шанс {d.crit_chance:.0f}%</span>"
                        "</div>")
        key_rows = "".join(f"<tr><td style='color:{c}; padding-right:10px' align='right'>{t}</td>"
                           f"<td style='color:{mt}'>{x}</td></tr>" for t, c, x in terms)
        html.append(f"<table style='margin-top:6px; font-size:10.5pt' cellspacing='0' cellpadding='1'>{key_rows}</table>")
        html.append(f"<div style='color:{mt}; font-size:10.5pt; margin-top:4px'>разброс одного удара "
                    f"{d.lo:.0f}–{d.hi:.0f}</div>")
        return "".join(html)

    def _rebuild_attacks(self, b: Build):
        damaging = [self.gd.skill_by_id[s] for s in b.skills if s in self.gd.skill_by_id]
        damaging = [s for s in damaging if s["damage_multiplier"] or s["uses_weapon"]]
        w = b.main_weapon()
        ids = [""] + [s["id"] for s in damaging] + [w.kind if w else "-"]
        if ids == self._attack_ids:
            return
        self._attack_ids = ids
        for row in self.attack_rows:
            row.hide()
            row.deleteLater()
        self.attack_rows = []
        basic = AttackRow("", icons.item(w.kind) if w else icons.item("sword_1h"), "Обычная атака")
        self.attack_rows.append(basic)
        for s in damaging:
            self.attack_rows.append(AttackRow(s["id"], icons.skill(s["icon"]), s["name_ru"]))
        for row in self.attack_rows:
            row.picked.connect(self._pick_attack)
            self.attacks_box.addWidget(row)

    SHOWN = 6

    def _fill_attacks(self, b: Build):
        """Every attack's average damage for this hero, strongest first, so the choice is a glance."""
        values = []
        for row in self.attack_rows:
            t = b.copy()
            t.attack = row.sid
            d = self.rules.damage(t)
            sk = self.gd.skill_by_id.get(row.sid)
            ap = max(1, sk["ap"]) if sk else 2   # a basic attack costs 2 AP
            if sk:
                tip = (f"<b>{sk['name_ru']}</b><br>{skill_text.description(self.rules, b, sk)}"
                       f"<br><span style='color:{theme.MUTED}'>ОД {sk['ap']}, перезарядка {sk['cooldown']} х.</span>")
            else:
                tip = "<b>Обычная атака</b><br>Удар оружием в руках. Стоит 2 ОД, перезарядки нет."
            values.append((d.expected, d.expected / ap, row, tip))
        values.sort(key=lambda v: -v[0])
        top = values[0][0] if values else 0
        for i, (avg, per_ap, row, tip) in enumerate(values):
            row.set_values(avg, per_ap, avg == top and avg > 0, tip)
            if self.attacks_box.indexOf(row) != i:
                self.attacks_box.insertWidget(i, row)
            row.set_selected(row.sid == b.attack)
            # the six strongest and the chosen one; the rest wait behind "show all"
            row.setVisible(self._all_attacks or i < self.SHOWN or row.sid == b.attack)
        hidden = sum(1 for r in self.attack_rows if not r.isVisibleTo(self))
        self.more_attacks.setVisible(len(self.attack_rows) > self.SHOWN)
        self.more_attacks.setText("Свернуть" if self._all_attacks else f"Показать все ({hidden} ещё)")

    def _open_advisor(self):
        from .advisor_dialog import AdvisorDialog
        b = self._get()
        if b:
            AdvisorDialog(self.rules, b, self.window()).show()

    def _goal_changed(self, _i):
        if self._updating:
            return
        b = self._get()
        b.hint_goal = self.goal.currentData()
        self.changed.emit()
        self.refresh()

    def _toggle_attacks(self):
        self._all_attacks = not self._all_attacks
        self._fill_attacks(self._get())

    def _refresh(self):
        b: Build = self._get()
        r = self.rules
        s = r.summary(b)
        gear = b.gear()
        free_attr = s.attr_total - s.attr_used
        free_combat = s.combat_total - s.combat_used
        free_civil = s.civil_total - s.civil_used

        animate = self._animate
        self.attr_budget.set_points(s.attr_used, s.attr_total, animate)
        self.combat_budget.set_points(s.combat_used, s.combat_total, animate)
        self.civil_budget.set_points(s.civil_used, s.civil_total, animate)

        lone = "lone_wolf" in b.talents
        goal = b.hint_goal if b.hint_goal in GOALS else "damage"
        if self.goal.currentData() != goal:
            self.goal.blockSignals(True)
            self.goal.setCurrentIndex(self.goal.findData(goal))
            self.goal.blockSignals(False)
        hints = r.next_point_hints(b, goal)
        # attributes and combat abilities are separate points: the best of each pool, never one against the other
        best_of = {}
        for h in hints:
            if h.gain_pct > 0 and h.kind not in best_of:
                best_of[h.kind] = h.key
        best_keys = set(best_of.values())

        plan = bridge.planned(b)   # points added in the app on top of what the game has

        def extra(g: int, doubled: bool, key: str = "", field: str = "") -> str:
            parts = []
            if g:
                parts.append(f"{g:+d}")
            if doubled:
                parts.append("×2")
            n = plan.get(field, {}).get(key, 0) if field else 0
            if n:
                parts.append(f"план +{n}")
            return " ".join(parts)

        for a in ATTRIBUTES:
            inv = b.attributes.get(a, 0)
            self.rows[a].set_state(r.attribute(b, a), extra(gear.attributes[a], lone and inv > 0, a, "attributes"),
                                   free_attr > 0 and r.attr_base + inv < r.attr_cap, inv > 0, a in best_keys, inv > 0)
        for a in WEAPON_ABILITIES + DEFENCE_ABILITIES + SCHOOLS:
            inv = b.abilities.get(a, 0)
            self.rows[a].set_state(r.ability(b, a), extra(gear.abilities[a], lone and inv > 0 and a != "polymorph", a, "abilities"),
                                   free_combat > 0 and inv < r.combat_cap, inv > 0, a in best_keys, inv > 0)
        for a in CIVIL:
            inv = b.civil.get(a, 0)
            self.rows[a].set_state(r.civil(b, a), extra(gear.civil[a], False, a, "civil"),
                                   free_civil > 0 and inv < r.civil_cap, inv > 0, False, inv > 0)

        # attack picker
        self._rebuild_attacks(b)
        if b.attack and b.attack not in self._attack_ids:
            b.attack = ""
        self._fill_attacks(b)
        w = b.main_weapon()
        self.back.setVisible(bool(w) and w.kind == "dagger")
        self.high.setChecked(b.high_ground)
        self.back.setChecked(b.backstab)

        d = r.damage(b)
        self.card.set_damage(d, animate)
        self.formula.setText(self._formula(b, d))
        self.notes.setText(" ".join(d.notes))
        self.notes.setVisible(bool(d.notes))
        mt = theme.MUTED
        if w:
            self.weapon_lbl.setText(f"<span style='color:{mt}'>В руках: {w.title()}.</span> "
                                    f"<a href='eq' style='color:{theme.GOLD}'>Сменить оружие</a>")
        else:
            self.weapon_lbl.setText(f"<a href='eq' style='color:{theme.GOLD}'>Надеть оружие</a>"
                                    f"<span style='color:{mt}'>, чтобы посчитать урон точнее.</span>")

        # hints
        # only pools with points to spend; with none left, the same list reads as advice for the next level
        free_kind = {"attribute": free_attr > 0, "ability": free_combat > 0}
        useful = [h for h in hints if h.gain_pct > 0]
        spendable = [h for h in useful if free_kind.get(h.kind)]
        later = not spendable
        shown = (spendable or useful)[:len(self.hint_rows)]
        best_gain = max((h.gain_pct for h in shown), default=0)
        target = {"damage": f"для атаки «{d.label}»", "crit_hit": f"для крита атакой «{d.label}»",
                  "crit_chance": "для шанса крита", "hp": "для здоровья", "initiative": "для инициативы"}[goal]
        self.hints_box.setToolTip(f"Что даст одно очко. Цель: {GOALS[goal].lower()}. Кнопка «+» сразу вкладывает очко.")
        pool = {"attribute": "очко атрибута", "ability": "очко боевого умения"}
        top = pool.get(shown[0].kind, "очко") if shown else "очко"
        if not shown:
            self.hint_rows[0].setVisible(False)
        elif later:
            self.hint_rows[0].cap.setText(f"Очков нет. На следующем уровне лучшее {top} {target}")
        else:
            self.hint_rows[0].cap.setText(f"Лучшее {top} {target}")
        for i, hr in enumerate(self.hint_rows):
            if i >= len(shown):
                hr.setVisible(False)
                continue
            h = shown[i]
            hr.setVisible(True)
            text = effect_text(goal, h.gain_pct)
            others = ", ".join(effect_text(k, v) for k, v in h.effects.items() if k != goal)
            if hr.big and others:
                text += f"<br><span style='color:{theme.MUTED}; font-size:10pt'>а ещё {others}</span>"
            hr.setToolTip(f"+1 {self.gd.name(h.key)}: {h.extra}")
            if h.kind == "attribute":
                can = free_attr > 0 and r.attr_base + b.attributes.get(h.key, 0) < r.attr_cap
            else:
                can = free_combat > 0 and b.abilities.get(h.key, 0) < r.combat_cap
            hr.set(h.key, h.kind, self.gd.name(h.key), h.gain_pct, best_gain, text, can, i == 0)
        # while points wait to be spent the panel glows with Source light, so it is the first thing seen
        glow = 1.0 if (free_attr > 0 or free_combat > 0) and shown else 0.0
        if getattr(self.hints_box, "glow", 0.0) != glow:
            self.hints_box.glow = glow
            self.hints_box.update()
        self.problems.setText("\n".join("⚠ " + p for p in s.problems))
