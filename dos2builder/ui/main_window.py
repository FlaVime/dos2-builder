from __future__ import annotations

import sys

from PySide6.QtCore import QEasingCurve, QEvent, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QMainWindow, QMessageBox, QPushButton, QScrollArea, QStackedWidget,
                               QTabWidget, QToolButton, QVBoxLayout, QWidget)

from ..calc import UNVERIFIED, Rules
from ..gamedata import SCHOOLS
from ..model import RACES, Build
from ..profiles import ProfileStore
from . import anim, icons, ornate, theme
from .character_tab import CharacterTab
from .equipment_tab import EquipmentTab
from .skills_tab import SkillsTab
from .talents_tab import TalentsTab

# ---------------------------------------------------------------------------------------------
class NewHeroDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Новый герой")
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        v.setSpacing(10)
        cap = QLabel("Имя")
        cap.setObjectName("muted")
        v.addWidget(cap)
        self.name = QLineEdit(placeholderText="Например, Себилла")
        self.name.setStyleSheet("font-size: 14pt; padding: 6px;")
        v.addWidget(self.name)
        cap = QLabel("Раса")
        cap.setObjectName("muted")
        v.addWidget(cap)
        races = QHBoxLayout()
        self.group = QButtonGroup(self)
        for i, (k, n) in enumerate(RACES.items()):
            btn = QToolButton()
            btn.setCheckable(True)
            btn.setText(n)
            btn.setIcon(icons.qicon(icons.framed(icons.race(k), 64)))
            btn.setIconSize(QSize(64, 64))
            btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            btn.setFixedSize(96, 96)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setProperty("race", k)
            btn.setStyleSheet(f"QToolButton {{ border: 1px solid transparent; border-radius: 4px; background: transparent; }}"
                              f"QToolButton:hover {{ border-color: {theme.BORDER}; }}"
                              f"QToolButton:checked {{ border-color: {theme.GOLD}; background: #2e2419; color: {theme.GOLD_HI}; }}")
            self.group.addButton(btn, i)
            races.addWidget(btn)
        self.group.button(0).setChecked(True)
        races.addStretch()
        v.addLayout(races)
        cap = QLabel("Уровень")
        cap.setObjectName("muted")
        v.addWidget(cap)
        self.level = LevelControl(1, 25)
        lh = QHBoxLayout()
        lh.addWidget(self.level)
        note = QLabel("Укажите текущий уровень героя в игре. Очки потом распределите на вкладках.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        lh.addSpacing(14)
        lh.addWidget(note, 1)
        v.addLayout(lh)
        btns = QDialogButtonBox()
        ok = btns.addButton("Создать героя", QDialogButtonBox.AcceptRole)
        ok.setObjectName("primary")
        btns.addButton("Отмена", QDialogButtonBox.RejectRole)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        v.addWidget(btns)
        self.name.setFocus()

    def result_build(self) -> Build:
        b = Build(level=self.level.value)
        b.name = self.name.text().strip() or "Новый герой"
        b.race = self.group.checkedButton().property("race")
        return b


class HeroCard(QFrame):
    clicked = Signal(str)
    copy_requested = Signal(str)
    delete_requested = Signal(str)
    share_requested = Signal(str)

    def __init__(self, hero: Build, subtitle: str, parent=None):
        super().__init__(parent)
        self.hid = hero.id
        self.setObjectName("card")
        self.setCursor(Qt.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        top = QHBoxLayout()
        self.portrait = QLabel()
        self.portrait.setPixmap(icons.framed(icons.hero(hero, 0), 52))
        self.portrait.setToolTip(hero.name)
        self.txt = QWidget()
        txt = QVBoxLayout(self.txt)
        txt.setContentsMargins(0, 0, 0, 0)
        txt.setSpacing(0)
        self.name = QLabel(hero.name)
        self.name.setStyleSheet(f"font-size: 12pt; color: {theme.GOLD_HI}; font-weight: 700;")
        self.sub = QLabel(subtitle)
        self.sub.setObjectName("muted")
        self.sub.setWordWrap(True)
        txt.addWidget(self.name)
        txt.addWidget(self.sub)
        top.addWidget(self.portrait)
        top.addWidget(self.txt, 1)
        v.addLayout(top)
        self.actions = QWidget()
        ah = QHBoxLayout(self.actions)
        ah.setContentsMargins(0, 4, 0, 0)
        sh = QPushButton("Поделиться")
        sh.setToolTip("Получить код героя, чтобы отправить другу")
        sh.clicked.connect(lambda: self.share_requested.emit(self.hid))
        cp = QPushButton("Копия")
        cp.setToolTip("Создать копию, чтобы попробовать другой вариант прокачки")
        rm = QPushButton("Удалить")
        cp.clicked.connect(lambda: self.copy_requested.emit(self.hid))
        rm.clicked.connect(lambda: self.delete_requested.emit(self.hid))
        ah.setSpacing(4)
        for btn in (sh, cp, rm):
            btn.setStyleSheet("padding: 3px 6px; font-size: 10pt;")
            ah.addWidget(btn)
        v.addWidget(self.actions)
        self.set_active(False)

    def set_compact(self, on: bool):
        self.compact = on
        self.txt.setVisible(not on)
        self.actions.setVisible(not on and self.property("active") == "true")

    def set_active(self, on: bool):
        self.setProperty("active", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self.actions.setVisible(on and not getattr(self, "compact", False))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self.hid)


class LevelControl(QWidget):
    changed = Signal(int)

    def __init__(self, lo: int, hi: int, parent=None):
        super().__init__(parent)
        self.lo, self.hi, self.value = lo, hi, lo
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(4)
        self.minus = QPushButton("−", objectName="step")
        self.plus = QPushButton("+", objectName="step")
        mid = QVBoxLayout()
        mid.setSpacing(0)
        self.num = QLabel(alignment=Qt.AlignCenter)
        self.num.setStyleSheet(f"font-size: 20pt; font-weight: 700; color: {theme.GOLD_HI};")
        self.num.setMinimumWidth(46)
        cap = QLabel("уровень", alignment=Qt.AlignCenter)
        cap.setStyleSheet(f"font-size: 9pt; color: {theme.MUTED};")
        mid.addWidget(self.num)
        mid.addWidget(cap)
        h.addWidget(self.minus)
        h.addLayout(mid)
        h.addWidget(self.plus)
        self.minus.clicked.connect(lambda: self._step(-1))
        self.plus.clicked.connect(lambda: self._step(+1))
        self.setToolTip("Колесо мыши тоже меняет уровень")
        self.set_value(lo, animate=False)

    def wheelEvent(self, e):
        self._step(1 if e.angleDelta().y() > 0 else -1)

    def _step(self, d: int):
        v = max(self.lo, min(self.hi, self.value + d))
        if v != self.value:
            self.set_value(v)
            self.changed.emit(v)

    def set_value(self, v: int, animate: bool = True):
        changed = v != self.value
        self.value = v
        self.num.setText(str(v))
        self.minus.setEnabled(v > self.lo)
        self.plus.setEnabled(v < self.hi)
        if animate and changed:
            anim.glow(self.num, rest=theme.GOLD_HI, accent="#fff6dc")


# ---------------------------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self, store: ProfileStore | None = None):
        super().__init__()
        self.rules = Rules()
        self.gd = self.rules.gd
        self.store = store or ProfileStore()
        self.heroes: list[Build] = self.store.load_all()
        self.build: Build | None = None
        self._updating = False
        self._save_timer = QTimer(self, singleShot=True, interval=400)
        self._save_timer.timeout.connect(self._save_now)
        self.setWindowTitle("DOS2 Builder")
        self.resize(1600, 960)

        central = ornate.Vignette()
        root = QHBoxLayout(central)

        # ---------- sidebar ----------
        side = QVBoxLayout()
        head_row = QHBoxLayout()
        self.side_title = QLabel("Герои", objectName="title")
        self.collapse_btn = QPushButton("‹")
        self.collapse_btn.setToolTip("Свернуть панель героев")
        self.collapse_btn.setFixedSize(28, 28)
        self.collapse_btn.setStyleSheet(f"QPushButton {{ font-size: 15pt; padding: 0; background: transparent; "
                                        f"border: 1px solid {theme.BORDER}; border-radius: 14px; color: {theme.GOLD}; }}"
                                        f"QPushButton:hover {{ border-color: {theme.GOLD}; color: {theme.GOLD_HI}; }}")
        self.collapse_btn.clicked.connect(self.toggle_sidebar)
        head_row.addWidget(self.side_title)
        head_row.addStretch()
        head_row.addWidget(self.collapse_btn)
        side.addLayout(head_row)
        add = QPushButton("+ Новый герой", objectName="primary")
        self.add_btn = add
        add.clicked.connect(self.new_hero)
        side.addWidget(add)
        quiet = (f"QPushButton {{ background: transparent; border: 1px solid transparent; color: {theme.GOLD};"
                 f" text-align: left; padding: 4px 8px; }} QPushButton:hover {{ border-color: {theme.BORDER}; }}")
        imp = QPushButton("Загрузить из сохранения")
        imp.setStyleSheet(quiet)
        imp.setToolTip("Перенести героев отряда из сохранения игры")
        imp.clicked.connect(self.import_from_save)
        side.addWidget(imp)
        self.side_extra = [imp]
        code = QPushButton("Добавить по коду от друга")
        code.setStyleSheet(quiet)
        code.setToolTip("Вставить код героя, который прислал друг")
        code.clicked.connect(self.add_by_code)
        side.addWidget(code)
        self.side_extra.append(code)
        self.cards_host = QWidget()
        self.cards = QVBoxLayout(self.cards_host)
        self.cards.setContentsMargins(0, 4, 0, 0)
        self.cards.setSpacing(6)
        self.cards.addStretch()
        sc = QScrollArea()
        sc.setWidget(self.cards_host)
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        side.addWidget(sc, 1)
        from .overlay import GlobalHotkey, OverlayBar
        # easter egg: the Konami code anywhere, or five quick clicks on the hero's portrait
        from .beach import KonamiWatcher
        self._konami = KonamiWatcher()
        self._portrait_clicks = 0
        self._click_reset = QTimer(self, singleShot=True, interval=1500)
        self._click_reset.timeout.connect(lambda: setattr(self, "_portrait_clicks", 0))
        QApplication.instance().installEventFilter(self)
        self.hotkey = GlobalHotkey(self)
        self.hotkey.pressed.connect(self.toggle_visible)
        self.overlay_bar = OverlayBar(self, self.hotkey.ok)
        side.addWidget(self.overlay_bar)
        self.side_extra.append(self.overlay_bar)
        sw = QWidget()
        sw.setLayout(side)
        sw.setFixedWidth(270)
        self.sidebar = sw
        self.side_compact = False
        self.side_anim = QVariantAnimation(self)
        self.side_anim.setDuration(260)
        self.side_anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.side_anim.valueChanged.connect(lambda v: self.sidebar.setFixedWidth(int(v)))
        self.side_anim.finished.connect(self._after_expand)
        root.addWidget(sw)
        self.card_widgets: dict[str, HeroCard] = {}

        # ---------- main ----------
        self.stack = QStackedWidget()
        empty = QWidget()
        ev = QVBoxLayout(empty)
        ev.addStretch()
        from .squirrel import SquirrelKnight, random_phrase
        knight = SquirrelKnight(170, 4200)
        knight.setToolTip("Белка‑рыцарь")
        knight.clicked.connect(lambda: self.notify(random_phrase()))
        kh = QHBoxLayout()
        kh.addStretch()
        kh.addWidget(knight)
        kh.addStretch()
        ev.addLayout(kh)
        t = QLabel("Героев пока нет", objectName="big", alignment=Qt.AlignCenter)
        d = QLabel("Загрузите героев из сохранения игры или создайте нового и спланируйте прокачку.",
                   alignment=Qt.AlignCenter)
        d.setObjectName("muted")
        eb = QPushButton("+ Новый герой", objectName="primary")
        eb.clicked.connect(self.new_hero)
        eb2 = QPushButton("Загрузить из сохранения")
        eb2.clicked.connect(self.import_from_save)
        ev.addWidget(t)
        ev.addWidget(d)
        hb = QHBoxLayout()
        hb.addStretch()
        hb.addWidget(eb)
        hb.addWidget(eb2)
        hb.addStretch()
        ev.addLayout(hb)
        ev.addStretch()
        self.stack.addWidget(empty)

        page = QWidget()
        pv = QVBoxLayout(page)
        head = ornate.OrnateFrame()
        hl = QHBoxLayout(head)
        self.portrait = QLabel()
        self.name = QLineEdit()
        self.name.setToolTip("Имя героя. Нажмите, чтобы изменить")
        self.name.setStyleSheet(f"font-size: 18pt; font-weight: 700; color: {theme.GOLD_HI}; background: transparent;"
                                f"border: none; border-bottom: 1px solid {theme.BORDER};")
        self.name.setMaximumWidth(330)
        self.race = QComboBox()
        for k, n in RACES.items():
            self.race.addItem(icons.qicon(icons.race(k, 24)), n, k)
        self.race.setToolTip("Человек получает +5% к шансу крита и +10% к критическому урону")
        self.level = LevelControl(1, self.rules.max_level)
        self.summary = QLabel(textFormat=Qt.RichText)
        hl.addWidget(self.portrait)
        self.portrait.installEventFilter(self)   # five clicks: easter egg
        hl.addWidget(self.name)
        hl.addWidget(self.race)
        hl.addSpacing(10)
        hl.addWidget(self.level)
        hl.addSpacing(20)
        hl.addWidget(self.summary, 1)
        pv.addWidget(head)

        self.tabs = QTabWidget()
        self.char_tab = CharacterTab(self.rules, lambda: self.build)
        self.talents_tab = TalentsTab(self.rules, lambda: self.build)
        self.skills_tab = SkillsTab(self.rules, lambda: self.build)
        self.equip_tab = EquipmentTab(self.rules, lambda: self.build)
        self.tabs.addTab(self.char_tab, "Персонаж")
        self.tabs.addTab(self.talents_tab, "Таланты")
        self.tabs.addTab(self.skills_tab, "Навыки")
        self.tabs.addTab(self.equip_tab, "Снаряжение")
        self.tabs.setIconSize(QSize(22, 22))
        for i, pm in enumerate((icons.stat("strength", 22), icons.talent("lone_wolf", 22),
                                icons.stat("pyrokinetic", 22), icons.item("helmet", 22))):
            self.tabs.setTabIcon(i, icons.qicon(pm))
        self.tabs.currentChanged.connect(self._tab_changed)
        pv.addWidget(self.tabs, 1)
        self.stack.addWidget(page)
        root.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.toast = anim.Toast(central)

        warn = QLabel("Какие правила стоит сверить с игрой")
        warn.setStyleSheet(f"color: {theme.GOLD}; text-decoration: underline;")
        warn.setCursor(Qt.PointingHandCursor)
        warn.mousePressEvent = lambda _e: self.show_unverified()
        self.statusBar().addPermanentWidget(warn)

        for tab in (self.char_tab, self.talents_tab, self.skills_tab, self.equip_tab):
            tab.changed.connect(self.on_changed)
            if hasattr(tab, "message"):
                tab.message.connect(self.notify)
        self.char_tab.go_equipment.connect(lambda: self.tabs.setCurrentWidget(self.equip_tab))
        self.name.textEdited.connect(self._meta_changed)
        self.race.currentIndexChanged.connect(self._meta_changed)
        self.level.changed.connect(self._meta_changed)

        self._fill_cards()
        if self.heroes:
            self.select(self.heroes[0].id)
        else:
            self.refresh()

    # ---------- sidebar ---------------------------------------------------------------------
    def toggle_sidebar(self):
        self.side_compact = not self.side_compact
        compact = self.side_compact
        self.side_anim.stop()
        self.side_anim.setStartValue(self.sidebar.width())
        self.side_anim.setEndValue(84 if compact else 270)
        if compact:   # hide text first, then shrink
            self._apply_compact(True)
        self.side_anim.start()   # expanding: text appears in _after_expand once the width is reached
        self.collapse_btn.setText("›" if compact else "‹")
        self.collapse_btn.setToolTip("Развернуть панель героев" if compact else "Свернуть панель героев")

    def _after_expand(self):
        if not self.side_compact:   # a fast second click may have collapsed it again
            self._apply_compact(False)

    def _apply_compact(self, on: bool):
        self.side_title.setVisible(not on)
        self.add_btn.setText("+" if on else "+ Новый герой")
        self.add_btn.setToolTip("Новый герой" if on else "")
        for w in self.side_extra:
            w.setVisible(not on)
        for c in self.card_widgets.values():
            c.set_compact(on)

    # ---------- heroes ----------------------------------------------------------------------
    def notify(self, text: str, action: str = "", callback=None):
        self.toast.show_message(text, action, callback, ms=5000 if action else 2200)

    def _subtitle(self, b: Build) -> str:
        top = sorted(((v, k) for k, v in b.abilities.items() if k in SCHOOLS and v), reverse=True)[:2]
        schools = ", ".join(self.gd.name(k) for _v, k in top)
        return f"{b.level} уровень" + (f", {schools}" if schools else "")

    def _fill_cards(self):
        for c in self.card_widgets.values():
            c.deleteLater()
        self.card_widgets.clear()
        for h in self.heroes:
            c = HeroCard(h, self._subtitle(h))
            c.clicked.connect(self.select)
            c.copy_requested.connect(self.duplicate)
            c.delete_requested.connect(self.delete)
            c.share_requested.connect(self.share_hero)
            self.cards.insertWidget(self.cards.count() - 1, c)
            self.card_widgets[h.id] = c
            c.set_compact(self.side_compact)
        self._mark_active()

    def _mark_active(self):
        for hid, c in self.card_widgets.items():
            c.set_active(bool(self.build) and hid == self.build.id)

    def _update_card(self):
        c = self.card_widgets.get(self.build.id) if self.build else None
        if c:
            c.name.setText(self.build.name)
            c.sub.setText(self._subtitle(self.build))
            c.portrait.setPixmap(icons.framed(icons.hero(self.build, 0), 52))

    def select(self, hid: str):
        if self.build and self.build.id == hid:
            return
        self._save_now()
        self.build = next((h for h in self.heroes if h.id == hid), None)
        self._mark_active()
        self.char_tab.snap()
        self.refresh()

    def _add_hero(self, b: Build, message: str):
        self.heroes.append(b)
        self.store.save(b)
        self._fill_cards()
        self.select(b.id)
        self.tabs.setCurrentIndex(0)
        self.notify(message)

    def new_hero(self):
        dlg = NewHeroDialog(self)
        if dlg.exec() == QDialog.Accepted:
            b = dlg.result_build()
            self._add_hero(b, f"Герой «{b.name}» создан")

    def import_from_save(self):
        from .import_dialog import ImportDialog
        dlg = ImportDialog(self.rules, self)
        if dlg.exec() != QDialog.Accepted:
            return
        chosen = dlg.chosen()
        for h in chosen:
            self.heroes.append(h.build)
            self.store.save(h.build)
        if not chosen:
            return
        self._fill_cards()
        self.select(chosen[0].build.id)
        self.tabs.setCurrentIndex(0)
        names = ", ".join(h.build.name for h in chosen)
        self.notify(f"Загружено из сохранения: {names}")

    def share_hero(self, hid: str):
        from .share_dialog import ShareDialog
        hero = next(h for h in self.heroes if h.id == hid)
        self._save_now()
        dlg = ShareDialog(hero, self)
        dlg.exec()
        if dlg.copied:
            self.notify("Код скопирован. Вставьте его в чат другу")

    def add_by_code(self):
        from .share_dialog import AddByCodeDialog
        dlg = AddByCodeDialog(self)
        if dlg.exec() == QDialog.Accepted and dlg.result_build:
            self._add_hero(dlg.result_build, f"Герой «{dlg.result_build.name}» добавлен")

    def duplicate(self, hid: str):
        src = next(h for h in self.heroes if h.id == hid)
        b = Build.from_dict({k: v for k, v in src.to_dict().items() if k != "id"})
        b.name = f"{src.name} (копия)"
        self._add_hero(b, f"Создана копия «{src.name}»")

    def delete(self, hid: str):
        QTimer.singleShot(0, lambda: self._delete(hid))  # the card's own button triggered this

    def _delete(self, hid: str):
        hero = next((h for h in self.heroes if h.id == hid), None)
        if not hero:
            return
        self._save_timer.stop()
        idx = self.heroes.index(hero)
        self.heroes.remove(hero)
        self.store.delete(hid)
        if self.build is hero:
            self.build = None
        self._fill_cards()
        if not self.build and self.heroes:
            self.select(self.heroes[min(idx, len(self.heroes) - 1)].id)
        else:
            self.refresh()

        def undo():
            self.heroes.insert(min(idx, len(self.heroes)), hero)
            self.store.save(hero)
            self._fill_cards()
            self.build = None
            self.select(hero.id)
            self.notify(f"«{hero.name}» восстановлен")
        self.notify(f"Герой «{hero.name}» удалён", "Вернуть", undo)

    # ---------- changes ---------------------------------------------------------------------
    def on_changed(self):
        self._save_timer.start()
        self.refresh()
        self._update_card()

    def _save_now(self):
        if self.build and self.build in self.heroes:
            self.store.save(self.build)

    def _meta_changed(self, *_):
        if self._updating or not self.build:
            return
        self.build.name = self.name.text()
        self.build.race = self.race.currentData()
        self.build.level = self.level.value
        self.on_changed()

    def _tab_changed(self, _i):
        self.char_tab.snap()
        self.refresh()

    def refresh(self):
        b = self.build
        self.stack.setCurrentIndex(1 if b else 0)
        if not b:
            return
        self._updating = True
        try:
            if self.name.text() != b.name:
                self.name.setText(b.name)
            self.race.setCurrentIndex(max(0, self.race.findData(b.race)))
            self.level.set_value(b.level)
            self.portrait.setPixmap(icons.framed(icons.hero(b, 0), 64, active=True))
            s = self.rules.summary(b)

            def chip(label, used, total, free_word="свободно"):
                if used > total:
                    tail = f"<span style='color:{theme.BAD}'>лишних {used - total}</span>"
                elif used < total:
                    tail = f"<span style='color:{theme.GOLD_HI}'>{free_word} {total - used}</span>"
                else:
                    tail = f"<span style='color:{theme.MUTED}'>всё занято</span>"
                return f"{label}: {tail}"

            parts = [chip("Атрибуты", s.attr_used, s.attr_total), chip("Способности", s.combat_used, s.combat_total),
                     chip("Таланты", s.talent_used, s.talent_total), chip("Память", s.memory_used, s.memory_total)]
            self.summary.setText("&nbsp;&nbsp;&nbsp;".join(parts))
            self.tabs.currentWidget().refresh()
        finally:
            self._updating = False

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.toast.reposition()

    def set_on_top(self, on: bool):
        self._on_top = on
        if sys.platform == "win32" and self.isVisible():
            from .overlay import set_topmost
            set_topmost(int(self.winId()), on)   # SetWindowPos: reliable, no hide/show flicker
        else:
            self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self._apply_opacity()

    def set_overlay_opacity(self, value: float):
        self._overlay_opacity = value
        self._apply_opacity()

    def _apply_opacity(self):
        """Transparent only while the game has the focus; solid as soon as the window is in use."""
        see_through = getattr(self, "_on_top", False) and not self.isActiveWindow()
        self.setWindowOpacity(getattr(self, "_overlay_opacity", 1.0) if see_through else 1.0)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.ActivationChange:
            self._apply_opacity()

    def showEvent(self, e):
        super().showEvent(e)
        if getattr(self, "_on_top", False) and sys.platform == "win32":
            from .overlay import set_topmost
            set_topmost(int(self.winId()), True)

    def bring_up(self):
        """Show the window over everything and give it the keyboard, even when the game has the focus."""
        self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()
        if sys.platform == "win32":
            from .overlay import force_foreground
            force_foreground(int(self.winId()))

    def toggle_visible(self):
        """Global hotkey: bring the window up over the game, or tuck it away (focus goes back to the game)."""
        if self.isVisible() and not self.isMinimized() and self.isActiveWindow():
            self.showMinimized()
            return
        self.bring_up()

    def eventFilter(self, obj, e):
        if not hasattr(self, "_konami"):
            return False
        if e.type() == QEvent.KeyPress and not e.isAutoRepeat() and self.isActiveWindow():
            # one press passes the filter several times (window, focus widget, its parents): count it once,
            # at the widget that gets it first
            first = QApplication.focusWidget() or self
            if obj is first and self._konami.feed(e.nativeVirtualKey()):
                self.beach_run()
        elif obj is getattr(self, "portrait", None) and e.type() == QEvent.MouseButtonPress:
            self._portrait_clicks += 1
            self._click_reset.start()
            if self._portrait_clicks >= 5:
                self._portrait_clicks = 0
                self.beach_run()
        return super().eventFilter(obj, e)

    def beach_run(self):
        from .beach import BeachRun
        if getattr(self, "_beach", None) and self._beach.isVisible():
            return
        self._beach = BeachRun(self.centralWidget())
        self._beach.start()

    def closeEvent(self, e):
        QApplication.instance().removeEventFilter(self)
        self.hotkey.stop()
        self._save_now()
        super().closeEvent(e)

    def show_unverified(self):
        text = ("Эти правила зашиты в саму игру, в файлах данных их нет. Я взял их с dos2.wiki. "
                "Если в игре увидите другие цифры, напишите, поправлю.\n\n"
                + "\n".join(f"• {v}" for v in UNVERIFIED.values()))
        QMessageBox.information(self, "Что сверить с игрой", text)
