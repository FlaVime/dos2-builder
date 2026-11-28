"""Skill book: pick a school on the left, click skill tiles to learn or drop them."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QProgressBar, QPushButton, QScrollArea, QTextBrowser, QVBoxLayout, QWidget)

from ..calc import Rules
from ..gamedata import SCHOOLS
from ..model import Build
from . import icons, theme

TIERS = {"Starter": "начальный", "Novice": "новичок", "Adept": "адепт", "Master": "мастер"}
WEAPON_REQ = {"MeleeWeapon": "оружие ближнего боя", "RangedWeapon": "лук или арбалет", "DaggerWeapon": "кинжал",
              "ShieldWeapon": "щит", "StaffWeapon": "посох"}
TILE_W, ICON = 112, 60


class SkillTile(QFrame):
    clicked = Signal(str)
    hovered = Signal(str)

    def __init__(self, skill: dict, req_text: str, parent=None):
        super().__init__(parent)
        self.sid = skill["id"]
        self.pm = icons.skill(skill["icon"])
        self.setFixedWidth(TILE_W)
        self.setCursor(Qt.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 6, 4, 6)
        v.setSpacing(3)
        self.icon = QLabel(alignment=Qt.AlignCenter)
        self.name = QLabel(skill["name_ru"], alignment=Qt.AlignHCenter | Qt.AlignTop)
        self.name.setWordWrap(True)
        self.req = QLabel(req_text, alignment=Qt.AlignCenter)
        self.req.setWordWrap(True)
        v.addWidget(self.icon)
        v.addWidget(self.name)
        v.addWidget(self.req)
        v.addStretch()

    def set_state(self, chosen: bool, missing: str):
        self.icon.setPixmap(icons.framed(self.pm, ICON, dim=bool(missing) and not chosen, active=chosen))
        color = theme.GOLD_HI if chosen else (theme.MUTED if missing else theme.TEXT)
        self.name.setStyleSheet(f"font-size: 10pt; color: {color};" + ("font-weight: 700;" if chosen else ""))
        self.req.setStyleSheet(f"font-size: 9pt; color: {theme.BAD if missing else theme.MUTED};")
        self.setStyleSheet("SkillTile { background: rgba(209,170,94,0.10); border-radius: 4px; }" if chosen else "")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self.sid)

    def enterEvent(self, e):
        self.hovered.emit(self.sid)


class SchoolButton(QPushButton):
    def __init__(self, key: str, name: str, parent=None):
        super().__init__(parent)
        self.key = key
        self.base = name
        self.setCheckable(True)
        self.setText(name)
        if key != "all":
            self.setIcon(icons.qicon(icons.stat(key)))
            self.setIconSize(icons.stat(key, 26).size())
        self.setStyleSheet(
            "QPushButton { text-align: left; padding: 6px 10px; border: 1px solid transparent; background: transparent;"
            f" color: {theme.TEXT}; }}"
            f"QPushButton:hover {{ border-color: {theme.BORDER}; }}"
            f"QPushButton:checked {{ background: #2e2419; border-color: {theme.GOLD}; color: {theme.GOLD_HI}; }}")


class SkillsTab(QWidget):
    changed = Signal()
    message = Signal(str)

    def __init__(self, rules: Rules, get_build, parent=None):
        super().__init__(parent)
        self.rules, self.gd, self._get = rules, rules.gd, get_build
        self.school = "all"
        self.tiles: dict[str, SkillTile] = {}
        self._pending = False
        root = QVBoxLayout(self)

        # learned strip + memory
        strip = QFrame(objectName="card")
        sh = QHBoxLayout(strip)
        self.mem_label = QLabel()
        self.mem_bar = QProgressBar()
        self.mem_bar.setTextVisible(False)
        self.mem_bar.setFixedSize(160, 8)
        mem = QVBoxLayout()
        mem.addWidget(self.mem_label)
        mem.addWidget(self.mem_bar)
        sh.addLayout(mem)
        sh.addSpacing(12)
        self.strip = QHBoxLayout()
        self.strip.setSpacing(4)
        sh.addLayout(self.strip, 1)
        root.addWidget(strip)

        body = QHBoxLayout()
        rail = QVBoxLayout()
        rail.setSpacing(2)
        self.school_btns: dict[str, SchoolButton] = {}
        for key, name in [("all", "Все школы")] + [(s, self.gd.name(s)) for s in SCHOOLS]:
            b = SchoolButton(key, name)
            b.clicked.connect(lambda _c=False, k=key: self._pick_school(k))
            rail.addWidget(b)
            self.school_btns[key] = b
        rail.addStretch()
        self.school_btns["all"].setChecked(True)
        rw = QWidget()
        rw.setLayout(rail)
        rw.setFixedWidth(230)
        body.addWidget(rw)

        mid = QVBoxLayout()
        f = QHBoxLayout()
        self.search = QLineEdit(placeholderText="Найти навык")
        self.search.setClearButtonEnabled(True)
        self.only_avail = QCheckBox("Только доступные сейчас")
        f.addWidget(self.search, 1)
        f.addWidget(self.only_avail)
        mid.addLayout(f)
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setSpacing(6)
        self.grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.grid_host)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        mid.addWidget(self.scroll, 1)
        body.addLayout(mid, 1)

        side = QVBoxLayout()
        self.details = QTextBrowser()
        side.addWidget(self.details, 3)
        pbox = QGroupBox("Что нужно для изученных навыков")
        pl = QVBoxLayout(pbox)
        self.plan = QLabel(textFormat=Qt.RichText, wordWrap=True, alignment=Qt.AlignTop)
        pl.addWidget(self.plan, 1)
        self.apply_btn = QPushButton("Добавить недостающие очки в школы")
        self.apply_btn.clicked.connect(self._apply_plan)
        pl.addWidget(self.apply_btn)
        side.addWidget(pbox, 2)
        sw = QWidget()
        sw.setLayout(side)
        sw.setFixedWidth(360)
        body.addWidget(sw)
        root.addLayout(body, 1)

        self.search.textChanged.connect(lambda _t: self._rebuild_later())
        self.only_avail.toggled.connect(lambda _t: self._rebuild_later())
        self._details_for(None)

    # ---------- grid -----------------------------------------------------------------------
    def _req_text(self, sk) -> str:
        return ", ".join(f"{self.gd.name(r['ability'])} {r['points']}" for r in sk["requirements"])

    def _pick_school(self, key: str):
        self.school = key
        for k, b in self.school_btns.items():
            b.setChecked(k == key)
        self._rebuild_later()

    def _rebuild_later(self):
        # never rebuild inside a tile's own click handler: deleting the clicked widget crashes Qt
        if not self._pending:
            self._pending = True
            QTimer.singleShot(0, self._rebuild)

    def _visible_skills(self) -> list[dict]:
        b = self._get()
        q = self.search.text().strip().lower()
        out = []
        for sk in self.gd.skills:
            if sk["school"] == "special" and (not b or sk["id"] not in b.skills):
                continue   # skills from books/quests: shown only once the hero has them
            if self.school != "all" and sk["school"] != self.school and \
                    not any(r["ability"] == self.school for r in sk["requirements"]):
                continue
            if q and q not in sk["name_ru"].lower() and q not in sk["name_en"].lower():
                continue
            if self.only_avail.isChecked() and b and self.rules.missing_for_skill(b, sk):
                continue
            out.append(sk)
        order = {s: i for i, s in enumerate(SCHOOLS)}
        out.sort(key=lambda s: (order.get(s["school"], 99), max((r["points"] for r in s["requirements"]), default=0),
                                s["name_ru"]))
        return out

    def _rebuild(self):
        self._pending = False
        if not self._get():
            return
        self.grid_host.setUpdatesEnabled(False)
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.tiles.clear()
        cols = max(1, (self.scroll.viewport().width() - 10) // (TILE_W + 6))
        row = col = 0
        last_school = None
        for sk in self._visible_skills():
            if self.school == "all" and sk["school"] != last_school:
                if col:
                    row, col = row + 1, 0
                h = QLabel(self.gd.name(sk["school"]))
                h.setStyleSheet(f"color: {theme.SCHOOL_COLORS.get(sk['school'], theme.GOLD)}; font-size: 13pt;"
                                "font-weight: 700; padding-top: 8px;")
                self.grid.addWidget(h, row, 0, 1, cols)
                row += 1
                last_school = sk["school"]
            t = SkillTile(sk, self._req_text(sk))
            t.clicked.connect(self._toggle)
            t.hovered.connect(self._details_for)
            self.grid.addWidget(t, row, col)
            self.tiles[sk["id"]] = t
            col += 1
            if col >= cols:
                row, col = row + 1, 0
        if not self.tiles:
            empty = QLabel("Ничего не найдено. Сбросьте поиск или фильтр.")
            empty.setObjectName("muted")
            self.grid.addWidget(empty, 0, 0)
        self._update_states()
        self.grid_host.setUpdatesEnabled(True)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._rebuild_later()

    # ---------- state ----------------------------------------------------------------------
    def refresh(self):
        if not self.tiles or self.only_avail.isChecked():
            self._rebuild_later()
        else:
            self._update_states()

    def _update_states(self):
        b: Build = self._get()
        if not b:
            return
        r = self.rules
        for sid, tile in self.tiles.items():
            miss = r.missing_for_skill(b, self.gd.skill_by_id[sid])
            tile.set_state(sid in b.skills, ", ".join(f"{self.gd.name(a)} +{n}" for a, n in miss.items()))

        for key, btn in self.school_btns.items():
            n = sum(1 for s in b.skills if s in self.gd.skill_by_id and self.gd.skill_by_id[s]["school"] == key)
            btn.setText(f"{btn.base}   {n}" if n else btn.base)

        used, total = r.memory_used(b), r.memory_slots(b)
        over = used > total
        self.mem_label.setText(f"Память: {used} из {total}" + (", не хватает" if over else ""))
        self.mem_label.setStyleSheet(f"color: {theme.BAD if over else theme.TEXT};")
        self.mem_bar.setMaximum(max(total, used, 1))
        self.mem_bar.setValue(used)
        self.mem_bar.setStyleSheet(f"QProgressBar {{ background: #120e0a; border: 1px solid {theme.BORDER}; }}"
                                   f"QProgressBar::chunk {{ background: {theme.BAD if over else theme.GOLD}; }}")

        while self.strip.count():
            item = self.strip.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not b.skills:
            hint = QLabel("Нажмите на навык ниже, чтобы изучить его. Повторное нажатие убирает навык.")
            hint.setObjectName("muted")
            self.strip.addWidget(hint)
        for sid in b.skills:
            sk = self.gd.skill_by_id.get(sid)
            if not sk:
                continue
            ic = QPushButton()
            ic.setFlat(True)
            ic.setIcon(icons.qicon(icons.framed(icons.skill(sk["icon"]), 38, active=True)))
            ic.setIconSize(icons.framed(icons.skill(sk["icon"]), 38).size() / 2)
            ic.setFixedSize(42, 42)
            ic.setStyleSheet("QPushButton { border: none; background: transparent; padding: 0; }")
            ic.setToolTip(f"{sk['name_ru']}. Нажмите, чтобы убрать")
            ic.clicked.connect(lambda _c=False, s=sid: QTimer.singleShot(0, lambda: self._toggle(s)))
            self.strip.addWidget(ic)
        self.strip.addStretch()
        self._refresh_plan()

    def _toggle(self, sid: str):
        b = self._get()
        sk = self.gd.skill_by_id[sid]
        if sid in b.skills:
            b.skills.remove(sid)
            self.message.emit(f"«{sk['name_ru']}» убран")
        else:
            b.skills.append(sid)
            miss = self.rules.missing_for_skill(b, sk)
            if miss:
                need = ", ".join(f"{self.gd.name(a)} +{n}" for a, n in miss.items())
                self.message.emit(f"«{sk['name_ru']}» добавлен в план. Не хватает: {need}")
            else:
                self.message.emit(f"«{sk['name_ru']}» изучен")
        self.changed.emit()

    def _refresh_plan(self):
        b: Build = self._get()
        r = self.rules
        if not b.skills:
            self.plan.setText(f"<span style='color:{theme.MUTED}'>Изученных навыков пока нет.</span>")
            self.apply_btn.setEnabled(False)
            return
        p = r.plan_for_skills(b, b.skills)
        rows, lacking = [], False
        for a, need in sorted(p.need.items(), key=lambda kv: -kv[1]):
            have = r.ability(b, a)
            ok = have >= need
            lacking |= not ok
            state = "хватает" if ok else f"<span style='color:{theme.BAD}'>не хватает {need - have}</span>"
            rows.append(f"<span style='color:{theme.SCHOOL_COLORS.get(a, theme.TEXT)}'>{self.gd.name(a)}</span> "
                        f"{need}, у героя {have}: {state}")
        if p.source:
            rows.append(f"Очки Истока: до {p.source} на навык")
        if p.earliest_level is None:
            rows.append(f"<br><span style='color:{theme.BAD}'>Столько очков не набрать даже к {r.max_level} уровню.</span>")
        elif p.earliest_level <= b.level:
            rows.append("<br>Всё это можно взять на текущем уровне.")
        else:
            rows.append(f"<br>Всё сразу станет доступно на {p.earliest_level} уровне.")
        self.plan.setText("<br>".join(rows))
        self.apply_btn.setEnabled(lacking)

    def _details_for(self, sid: str | None):
        if not sid:
            self.details.setHtml(f"<p style='color:{theme.MUTED}'>Наведите на навык, чтобы прочитать описание.</p>")
            return
        sk = self.gd.skill_by_id[sid]
        color = theme.SCHOOL_COLORS.get(sk["school"], theme.TEXT)
        icon_path = os.path.join(icons.assets_dir(), "skills", f"{sk['icon']}.png")
        img = f"<img src='{icon_path}' width='56' height='56'>" if os.path.exists(icon_path) else ""
        sub = self.gd.name(sk["school"]) + (f", {TIERS.get(sk['tier'], '')}" if sk["tier"] else "")
        mt = theme.MUTED
        html = [f"<table><tr><td>{img}</td><td>&nbsp;&nbsp;</td><td valign='middle'>"
                f"<span style='font-size:15pt; color:{color}'><b>{sk['name_ru']}</b></span><br>"
                f"<span style='color:{mt}'>{sub}</span></td></tr></table>",
                f"<p style='line-height:130%'>{sk['desc_ru'].replace(chr(10), '<br>')}</p>",
                "<table cellspacing='0' cellpadding='2'>",
                f"<tr><td style='color:{mt}'>Нужно</td><td>{self._req_text(sk)}</td></tr>",
                f"<tr><td style='color:{mt}'>Память</td><td>{sk['memory']}</td></tr>",
                f"<tr><td style='color:{mt}'>ОД</td><td>{sk['ap']}</td></tr>"]
        if sk["source"]:
            html.append(f"<tr><td style='color:{mt}'>Исток</td><td>{sk['source']}</td></tr>")
        html.append(f"<tr><td style='color:{mt}'>Перезарядка&nbsp;&nbsp;</td><td>{sk['cooldown']} х.</td></tr>")
        if sk["damage_multiplier"]:
            base = "урона оружия" if sk["uses_weapon"] else "базового урона"
            dt = f", {self.gd.damage_name(sk['damage_type']).lower()}" if sk["damage_type"] else ""
            html.append(f"<tr><td style='color:{mt}'>Урон</td><td>{sk['damage_multiplier']}% {base}{dt}</td></tr>")
        if sk["weapon_requirement"]:
            html.append(f"<tr><td style='color:{mt}'>Оружие</td>"
                        f"<td>{WEAPON_REQ.get(sk['weapon_requirement'], sk['weapon_requirement'])}</td></tr>")
        html.append("</table>")
        if "[1]" in sk["desc_ru"]:
            html.append(f"<p style='color:{mt}'>Числа вместо [1] игра подставляет сама, они зависят от уровня.</p>")
        self.details.setHtml("".join(html))

    def _apply_plan(self):
        b = self._get()
        r = self.rules
        p = r.plan_for_skills(b, b.skills)
        lone = "lone_wolf" in b.talents
        gear = b.gear()
        added = 0
        for a, need in p.need.items():
            target = max(0, need - gear.abilities.get(a, 0))
            if lone and a != "polymorph":
                target = -(-target // 2)
            new = max(b.abilities.get(a, 0), min(target, r.combat_cap))
            added += new - b.abilities.get(a, 0)
            b.abilities[a] = new
        self.message.emit(f"В школы добавлено очков: {added}")
        self.changed.emit()
