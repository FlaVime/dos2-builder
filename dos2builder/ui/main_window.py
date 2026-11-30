from __future__ import annotations

import sys

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from shiboken6 import isValid
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QStackedWidget,
                               QToolButton, QVBoxLayout, QWidget)

from .. import __version__, bridge, updater
from ..calc import Rules
from ..gamedata import SCHOOLS
from ..model import RACES, Build
from ..profiles import ProfileStore
from . import anim, icons, ornate, theme
from .character_tab import CharacterTab
from .equipment_tab import EquipmentTab
from .skills_tab import SkillsTab
from .tabs import GameTabs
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


def party_portrait(hero: Build, size: int, active: bool) -> QPixmap:
    """Framed portrait with the level on a small round plate, like the party portraits in game."""
    pm = icons.framed(icons.hero(hero, 0), size, active=active)
    out = QPixmap(pm)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    d = 20
    r = QRectF(size - d - 1, size - d - 1, d, d)
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0, QColor("#4a3820"))
    g.setColorAt(1, QColor("#140f0a"))
    p.setBrush(g)
    p.setPen(QPen(QColor(theme.GOLD), 1.2))
    p.drawEllipse(r)
    f = QFont(theme.FONT_FAMILY)
    f.setPointSizeF(8)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor(theme.GOLD_HI))
    p.drawText(r, Qt.AlignCenter, str(hero.level))
    p.end()
    return out


class HeroCard(QFrame):
    """A hero in the party column: portrait, name, main schools. Right click (or the dots) for actions."""
    clicked = Signal(str)
    copy_requested = Signal(str)
    delete_requested = Signal(str)
    share_requested = Signal(str)
    link_requested = Signal(str)
    reset_plan_requested = Signal(str)

    def __init__(self, hero: Build, subtitle: str, parent=None):
        super().__init__(parent)
        self.hid = hero.id
        self.hero = hero
        self.active = False
        self.compact = False
        self.glow = 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(74)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        h = QHBoxLayout(self)
        h.setContentsMargins(11, 8, 6, 8)
        h.setSpacing(10)
        self.portrait = QLabel()
        self.portrait.setToolTip(hero.name)
        self.txt = QWidget()
        txt = QVBoxLayout(self.txt)
        txt.setContentsMargins(0, 0, 0, 0)
        txt.setSpacing(1)
        self.name = QLabel(hero.name)
        self.name.setStyleSheet(f"font-size: 12pt; color: {theme.GOLD_HI}; font-weight: 700; background: transparent;")
        self.sub = QLabel(subtitle)
        self.sub.setStyleSheet(f"color: {theme.MUTED}; font-size: 11pt; background: transparent;")
        txt.addWidget(self.name)
        txt.addWidget(self.sub)
        txt.addStretch()
        self.more = QToolButton()
        self.more.setText("\u22ee")
        self.more.setToolTip("Поделиться, копия, удалить")
        self.more.setCursor(Qt.PointingHandCursor)
        self.more.setStyleSheet(f"QToolButton {{ border: none; background: transparent; color: {theme.MUTED};"
                                f" font-size: 14pt; padding: 0 4px; }} QToolButton:hover {{ color: {theme.GOLD_HI}; }}")
        self.more.clicked.connect(lambda: self._menu(self.more.mapToGlobal(self.more.rect().bottomLeft())))
        self.rm = QToolButton()
        self.rm.setText("\u2715")
        self.rm.setToolTip("Удалить героя. Его можно будет вернуть")
        self.rm.setCursor(Qt.PointingHandCursor)
        self.rm.setStyleSheet(f"QToolButton {{ border: none; background: transparent; color: {theme.MUTED};"
                              f" font-size: 11pt; padding: 0 4px; }} QToolButton:hover {{ color: {theme.BAD}; }}")
        self.rm.clicked.connect(lambda: self.delete_requested.emit(self.hid))
        tools = QVBoxLayout()
        tools.setSpacing(2)
        tools.addWidget(self.rm)
        tools.addWidget(self.more)
        tools.addStretch()
        h.addWidget(self.portrait, 0, Qt.AlignTop)
        h.addWidget(self.txt, 1)
        h.addLayout(tools)
        self.fx = QVariantAnimation(self)
        self.fx.setDuration(160)
        self.fx.setEasingCurve(QEasingCurve.OutCubic)
        self.fx.valueChanged.connect(self._set_glow)
        self._render()

    def _render(self):
        self.portrait.setPixmap(party_portrait(self.hero, 56, self.active))
        shown = not self.compact and (self.active or self.underMouse())
        self.more.setVisible(shown)
        self.rm.setVisible(shown)

    def _set_glow(self, v):
        self.glow = float(v)
        self.update()

    def _glow_to(self, target: float):
        self.fx.stop()
        self.fx.setStartValue(self.glow)
        self.fx.setEndValue(target)
        self.fx.start()

    def set_compact(self, on: bool):
        self.compact = on
        self.txt.setVisible(not on)
        self.layout().setContentsMargins(8 if on else 11, 8, 8 if on else 6, 8)
        self._render()

    def set_active(self, on: bool):
        self.active = on
        self._render()
        self._glow_to(0.6 if on else 0.0)

    def refresh(self, hero: Build, subtitle: str):
        self.hero = hero
        self.name.setText(hero.name)
        self.sub.setText(subtitle)
        self.portrait.setToolTip(hero.name)
        self._render()

    def enterEvent(self, e):
        self.more.setVisible(not self.compact)
        self.rm.setVisible(not self.compact)
        if not self.active:
            self._glow_to(0.3)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.more.setVisible(not self.compact and self.active)
        self.rm.setVisible(not self.compact and self.active)
        if not self.active:
            self._glow_to(0.0)
        super().leaveEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        ornate.frame(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), radius=3, glow=self.glow, corners=self.active)
        if self.active:   # Source-blue lamp on the left edge marks the open hero
            c = QColor(theme.SOURCE)
            c.setAlpha(80)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(0, 14, 5, self.height() - 28), 2, 2)
            p.setBrush(QColor("#c8f3fb"))
            p.drawRoundedRect(QRectF(1, 16, 2.5, self.height() - 32), 1, 1)
        p.end()

    def _menu(self, pos):
        m = QMenu(self)
        m.addAction("Поделиться кодом", lambda: self.share_requested.emit(self.hid))
        m.addAction("Сделать копию", lambda: self.copy_requested.emit(self.hid))
        m.addAction("Не обновлять из игры" if self.hero.game_link else "Обновлять из игры",
                    lambda: self.link_requested.emit(self.hid))
        if bridge.planned(self.hero):
            m.addAction("Сбросить план (как в игре)", lambda: self.reset_plan_requested.emit(self.hid))
        m.addSeparator()
        m.addAction("Удалить", lambda: self.delete_requested.emit(self.hid))
        m.exec(pos)

    def contextMenuEvent(self, e):
        self._menu(e.globalPos())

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
        cap.setStyleSheet(f"font-size: 10pt; color: {theme.MUTED};")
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
def _gear_icon():
    """Monochrome gold gear (Segoe UI Symbol), not the colour emoji Qt would pick for the bare character."""
    from PySide6.QtGui import QIcon
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.TextAntialiasing)
    f = QFont("Segoe UI Symbol")
    f.setPixelSize(80)
    p.setFont(f)
    p.setPen(QColor(theme.GOLD))
    p.drawText(pm.rect(), Qt.AlignCenter, "⚙")
    p.end()
    return QIcon(pm)


class _GearButton(QPushButton):
    dot = None

    def resizeEvent(self, e):   # the "update waiting" dot sits in the top right corner
        super().resizeEvent(e)
        if self.dot:
            self.dot.move(self.width() - 15, 5)


SIDE_W = 296   # the hero cards need about 250 px inside the framed panel


class UpdateState(QObject):
    """What the update button says now; the settings window follows it while open."""
    changed = Signal(str, str, bool, bool)   # button text, status line, enabled, highlight

    def __init__(self):
        super().__init__()
        self.value = ("Проверить", "", True, False)

    def set(self, *value):
        self.value = value
        self.changed.emit(*value)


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
        # live link with the game: the bridge mod rewrites party.json, linked heroes follow it
        self._game_mtime = bridge.mtime()
        self._game_timer = QTimer(self, interval=1500)
        self._game_timer.timeout.connect(self._poll_game)
        self._game_timer.start()
        # without the mod: linked heroes follow new saves. One folder scan every 15 s, a save is read only
        # when it is newer than the mod's data, finished writing, and not read yet; in a background thread.
        self._seen_save = None
        self._save_busy = False
        self._saves_timer = QTimer(self, interval=15000)
        self._saves_timer.timeout.connect(self._poll_saves)
        self._saves_timer.start()
        updater.cleanup()
        # came up fine: run_app.py keeps using this code; then look for a newer release
        QTimer.singleShot(4000, updater.boot_ok)
        QApplication.instance().aboutToQuit.connect(updater.boot_ok)
        QTimer.singleShot(4000, lambda: self.check_update(silent=True))
        # a newer in-game mod comes with the app: offered after the update check, copied only on "Обновить";
        # while the game holds the file, retried every 30 s until it is closed
        self._mod_timer = QTimer(self, interval=30000)
        self._mod_timer.timeout.connect(self._update_mod)
        self.setWindowTitle("DOS2 Builder")
        # a first guess; _fit_to_content sizes the window to the widest tab once everything is built
        avail = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1600, avail.width() - 40), min(960, avail.height() - 60))

        central = ornate.Vignette()
        root = QHBoxLayout(central)

        # ---------- sidebar: one framed panel «Отряд» ----------
        from .emblems import Tiles, WaxSeal
        self.side_panel = ornate.Panel("Отряд")
        side = QVBoxLayout(self.side_panel)
        side.setContentsMargins(8, 50, 8, 10)
        side.setSpacing(8)
        self.collapse_btn = QPushButton("‹", self.side_panel)   # top right inside the frame, out of the flow
        self.collapse_btn.setToolTip("Свернуть панель героев")
        self.collapse_btn.setFixedSize(26, 26)
        self.collapse_btn.setStyleSheet(f"QPushButton {{ font-size: 14pt; padding: 0; background: transparent; "
                                        f"border: 1px solid {theme.BORDER}; border-radius: 13px; color: {theme.GOLD}; }}"
                                        f"QPushButton:hover {{ border-color: {theme.GOLD}; color: {theme.GOLD_HI}; }}")
        self.collapse_btn.clicked.connect(self.toggle_sidebar)
        self.tiles = Tiles([("new", "Новый", "Создать нового героя"),
                            ("save", "Сохранение", "Перенести героев отряда из сохранения игры"),
                            ("code", "От друга", "Добавить героя по коду из 6 цифр, который назвал друг.\n"
                                                    "Файл .dos2hero можно перетащить в окно.")])
        self.tiles.triggered.connect(lambda k: {"new": self.new_hero, "save": self.import_from_save,
                                                "code": self.add_by_code}[k]())
        side.addWidget(self.tiles)
        self.side_extra = []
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
        sc.viewport().setAutoFillBackground(False)
        self.cards_host.setStyleSheet("background: transparent;")
        side.addWidget(sc, 1)
        from .overlay import GlobalHotkey, OverlayBar
        # easter egg: the Konami code anywhere, or five quick clicks on the hero's portrait
        from .easter import KonamiWatcher
        self._konami = KonamiWatcher()
        self._portrait_clicks = 0
        self._click_reset = QTimer(self, singleShot=True, interval=1500)
        self._click_reset.timeout.connect(lambda: setattr(self, "_portrait_clicks", 0))
        QApplication.instance().installEventFilter(self)
        self.hotkey = GlobalHotkey(self)
        self.hotkey.pressed.connect(self.toggle_visible)
        from .hud import MiniHud
        self.hud = MiniHud(self)   # the strip over the game; switched on in the overlay bar
        self.overlay_bar = OverlayBar(self, self.hotkey.ok)
        rule = ornate.Rule()
        side.addWidget(rule)
        self.side_extra.append(rule)
        side.addWidget(self.overlay_bar)
        self.side_extra.append(self.overlay_bar)
        # settings live apart from the heroes: updates and the in-game mod behind one gear
        self.update_state = UpdateState()
        self._release = None
        self.gear = _GearButton("Настройки")
        self.gear.setIcon(_gear_icon())
        self.gear.setIconSize(QSize(22, 22))
        self.gear.setCursor(Qt.PointingHandCursor)
        self.gear.setStyleSheet(f"QPushButton {{ background: transparent; border: 1px solid {theme.BORDER};"
                                f" border-radius: 4px; color: {theme.GOLD}; text-align: left; padding: 5px 10px; }}"
                                f" QPushButton:hover {{ border-color: {theme.GOLD}; color: {theme.GOLD_HI}; }}")
        self.gear.clicked.connect(self.open_settings)
        self.gear_dot = QLabel(self.gear)   # gold dot: an update is waiting
        self.gear_dot.setFixedSize(9, 9)
        self.gear_dot.setStyleSheet(f"background: {theme.GOLD_HI}; border-radius: 4px;")
        self.gear.dot = self.gear_dot
        self.gear_dot.hide()
        foot = QHBoxLayout()
        foot.setSpacing(8)
        foot.addWidget(self.gear, 1)
        self.seal = WaxSeal(34)
        foot.addWidget(self.seal)
        side.addLayout(foot)
        self._set_update("Проверить")
        sw = self.side_panel
        sw.setFixedWidth(SIDE_W)
        self._place_collapse(SIDE_W)
        self.sidebar = sw
        self.side_compact = False
        self.side_anim = QVariantAnimation(self)
        self.side_anim.setDuration(260)
        self.side_anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.side_anim.valueChanged.connect(self._side_width)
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
        hl.addWidget(self.name)
        hl.addWidget(self.race)
        hl.addSpacing(10)
        hl.addWidget(self.level)
        hl.addSpacing(20)
        hl.addWidget(self.summary, 1)
        # the plan into the game: shown when the hero is linked to the running game and has planned points
        self.apply_btn = QPushButton("Вложить в игре", objectName="primary")
        self.apply_btn.setToolTip("Вложить очки из плана в игре: из свободных очков героя, вне боя.\n"
                                  "Нужна запущенная игра с модом; в кооперативе мод у всех.")
        self.apply_btn.clicked.connect(self.apply_plan)
        self.apply_btn.hide()
        hl.addWidget(self.apply_btn)
        self._pending_apply = None
        pv.addWidget(head)

        self.tabs = GameTabs()
        self.char_tab = CharacterTab(self.rules, lambda: self.build)
        self.talents_tab = TalentsTab(self.rules, lambda: self.build)
        self.skills_tab = SkillsTab(self.rules, lambda: self.build)
        self.equip_tab = EquipmentTab(self.rules, lambda: self.build)
        self.tabs.addTab(self.char_tab, "Персонаж", icons.stat("strength", 22))
        self.tabs.addTab(self.talents_tab, "Таланты", icons.talent("lone_wolf", 22))
        self.tabs.addTab(self.skills_tab, "Навыки", icons.stat("pyrokinetic", 22))
        self.tabs.addTab(self.equip_tab, "Снаряжение", icons.item("helmet", 22))
        self.tabs.currentChanged.connect(self._tab_changed)
        pv.addWidget(self.tabs, 1)
        self.stack.addWidget(page)
        root.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.toast = anim.Toast(central)
        from .squirrel import SquirrelHerald
        self.herald = SquirrelHerald(central)   # brings the news about updates

        self.statusBar().hide()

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
        self._fit_to_content()
        self.setAcceptDrops(True)   # a .dos2hero file dropped on the window adds the hero
        from PySide6.QtGui import QKeySequence, QShortcut
        QShortcut(QKeySequence.Paste, self, self.paste_hero)   # text fields keep their own Ctrl+V

    # around the character tab: the sidebar's margins, the hero header, the tab bar, page padding
    CHROME_W, CHROME_H = 64, 200
    FRAME_W, FRAME_H = 16, 40   # the Windows frame and title bar around the client area

    def _fit_to_content(self):
        """Open big enough for every tab without scrolling (the character tab is the widest), centred.
        A screen too small for that gets the window maximized. hotswap restores the old geometry instead."""
        avail = QApplication.primaryScreen().availableGeometry()
        hint = self.char_tab.sizeHint()
        w = SIDE_W + hint.width() + self.CHROME_W
        h = hint.height() + self.CHROME_H
        if w + self.FRAME_W > avail.width() or h + self.FRAME_H > avail.height():
            self.resize(min(w, avail.width() - self.FRAME_W), min(h, avail.height() - self.FRAME_H))
            self.setWindowState(Qt.WindowMaximized)
            return
        self.resize(w, h)
        self.move(avail.x() + (avail.width() - w - self.FRAME_W) // 2,
                  avail.y() + (avail.height() - h - self.FRAME_H) // 2)

    # ---------- sidebar ---------------------------------------------------------------------
    def toggle_sidebar(self):
        self.side_compact = not self.side_compact
        compact = self.side_compact
        self.side_anim.stop()
        self.side_anim.setStartValue(self.sidebar.width())
        self.side_anim.setEndValue(92 if compact else SIDE_W)
        if compact:   # hide text first, then shrink
            self._apply_compact(True)
        self.side_anim.start()   # expanding: text appears in _after_expand once the width is reached
        self.collapse_btn.setText("›" if compact else "‹")
        self.collapse_btn.setToolTip("Развернуть панель героев" if compact else "Свернуть панель героев")

    def _side_width(self, v):
        self.sidebar.setFixedWidth(int(v))
        self._place_collapse(int(v))

    def _place_collapse(self, w: int):
        self.collapse_btn.move(w - self.collapse_btn.width() - 10, 18)

    def _after_expand(self):
        if not self.side_compact:   # a fast second click may have collapsed it again
            self._apply_compact(False)

    def _apply_compact(self, on: bool):
        self.side_panel.setTitle("" if on else "Отряд")
        self.tiles.set_compact(on)
        self.gear.setText("" if on else "Настройки")
        self.seal.setVisible(not on)
        for w in self.side_extra:
            w.setVisible(not on)
        for c in self.card_widgets.values():
            c.set_compact(on)

    # ---------- heroes ----------------------------------------------------------------------
    def notify(self, text: str, action: str = "", callback=None):
        self.toast.show_message(text, action, callback, ms=5000 if action else 2200)

    def _subtitle(self, b: Build) -> str:
        top = sorted(((v, k) for k, v in b.abilities.items() if k in SCHOOLS and v), reverse=True)[:2]
        head = f"{b.level} уровень" + (" · из игры" if b.game_link else "")
        if b.owner:   # co-op: whose hero it is
            head += " · мой" if bridge.is_mine(b.owner) else f" · {b.owner}"
        return "\n".join([head] + [self.gd.name(k) for _v, k in top])

    # ---------- live link with the game -------------------------------------------------------
    def _game_party(self) -> list:
        try:
            return bridge.read_party(skill_ids=set(self.gd.skill_by_id), rules=self.rules)
        except (OSError, ValueError):  # file being rewritten right now: next tick
            return []

    def _poll_game(self):
        self._check_apply()
        self._check_selftest()
        m = bridge.mtime()
        if m == self._game_mtime:
            return
        self._game_mtime = m
        if not any(h.game_link for h in self.heroes):
            return
        game = self._game_party()
        if not game:
            return
        self._apply_game(game, "Из игры")

    # ---------- the plan into the game -----------------------------------------------------------
    def _plan_text(self, cmd: dict) -> str:
        names = {**{v: k for k, v in bridge._ATTR_TO_GAME.items()}, **{v: k for k, v in bridge._ABILITY_TO_GAME.items()},
                 **{v: k for k, v in bridge._CIVIL_TO_GAME.items()}}
        parts = [f"{self.gd.name(names.get(k, k))} +{n}" for f in ("attributes", "abilities", "civil")
                 for k, n in cmd.get(f, {}).items()]
        talents = {v: k for k, v in bridge._TALENT_TO_GAME.items()}
        parts += [f"талант «{self.gd.name(talents.get(t, t))}»" for t in cmd.get("talents", [])]
        return ", ".join(parts)

    def apply_plan(self):
        b = self.build
        if not b or self._pending_apply:
            return
        cmd, unknown = bridge.apply_command(b)
        if not cmd:
            self.notify("Нечего вкладывать: план совпадает с игрой")
            return
        what = self._plan_text(cmd)
        extra = ("\n\nНе получится передать: " + ", ".join(self.gd.name(t) for t in unknown)) if unknown else ""
        box = QMessageBox(QMessageBox.Question, "Вложить в игре",
                          f"«{b.name}»: {what}.\n\nОчки возьмутся из свободных очков героя. "
                          f"Работает вне боя и только для своих героев.{extra}", parent=self)
        yes = box.addButton("Вложить", QMessageBox.AcceptRole)
        box.addButton("Отмена", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is not yes:
            return
        try:
            cid = bridge.send_commands([cmd])
        except OSError as e:
            self.notify(f"Не вышло передать в игру: {e}")
            return
        import time
        self._pending_apply = (cid, time.time())
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("Жду игру…")
        self.notify("Передаю в игру…")

    def _check_selftest(self):
        """The mod's self-test report arrived (the settings window may be closed): say so once."""
        from .. import mod_install
        if not mod_install.selftest_pending():
            return
        if any(isinstance(w, QDialog) and w.isVisible() and type(w).__name__ == "SettingsDialog"
               for w in QApplication.topLevelWidgets()):
            return   # the settings window shows it itself
        text = mod_install.selftest_result()
        if text is not None:
            self.herald.say("Проверка мода готова. Выйдите из игры без сохранения.", ms=7000)

    def _check_apply(self):
        """The game's answer to «Вложить в игре», or give up after 20 s."""
        if not self._pending_apply:
            return
        import time
        cid, sent = self._pending_apply
        ans = bridge.read_answer(cid)
        if ans is None and time.time() - sent < 20:
            return
        self._pending_apply = None
        bridge.clear_command()
        if ans is None:
            self.notify("Игра не ответила. Она запущена, игра загружена, мод обновлён у всех?")
        else:
            lines = []
            for r in ans.get("results") or []:
                name = bridge.ru_name(str(r.get("name") or "герой"))
                lines.append(f"{name}: вложено" if r.get("ok") else f"{name}: {r.get('error') or 'не вышло'}")
            self.notify("В игре: " + "; ".join(lines) if lines else "Игра ответила без результата")
        self.refresh()

    def _poll_saves(self):
        import time

        from ..save_import import list_saves
        if self._save_busy or not any(h.game_link for h in self.heroes):
            return
        try:
            saves = list_saves()
        except OSError:
            return
        if not saves:
            return
        newest = saves[0]
        key = (newest.path, newest.mtime)
        if key == self._seen_save or time.time() - newest.mtime < 5:   # same save, or still being written
            return
        if newest.mtime <= bridge.mtime():   # the mod's data is newer than this save
            self._seen_save = key
            return
        self._seen_save = key
        self._save_busy = True
        from .update import run_in_background
        from ..save_import import read_party
        run_in_background(lambda: read_party(newest.path, set(self.gd.skill_by_id), self.rules),
                          lambda party, err: self._save_read(party, err, newest.title))

    def _save_read(self, party, err, title: str):
        self._save_busy = False
        if err or not party or not isValid(self.gear):
            return
        by_name = {bridge.ru_name(g.build.name): g for g in party}
        game = []
        for hero in self.heroes:   # a save has no character GUIDs: match the linked heroes by name
            g = by_name.get(bridge.ru_name(hero.name))
            if hero.game_link and g:
                g.build.game_link = hero.game_link
                game.append(g)
        self._apply_game(game, f"Сохранение «{title}»")

    def _apply_game(self, game: list, source: str):
        changed = bridge.sync(self.heroes, game)
        for hero, _note in changed:
            self.store.save(hero)
            c = self.card_widgets.get(hero.id)
            if c:
                c.refresh(hero, self._subtitle(hero))
        if self.build and any(hero is self.build for hero, _ in changed):
            self.refresh()
        news = [(hero, note) for hero, note in changed if note]
        if news:
            self.notify(f"{source}: " + "; ".join(f"{hero.name}: {note}" for hero, note in news))

    # ---------- app updates --------------------------------------------------------------------
    def _set_update(self, button: str, status: str = "", enabled: bool = True, highlight: bool = False):
        if not isValid(self.gear):   # the window was replaced by an update meanwhile
            return
        self.update_state.set(button, status, enabled, highlight)
        self.gear_dot.setVisible(highlight)
        self.gear.setToolTip("Есть обновление" if highlight else "Обновления и мод для игры")

    def check_update(self, silent: bool = False):
        from .update import check_in_background

        def answer(rel, err):
            if not isValid(self.gear):
                return
            if rel:
                self._release = rel
                self._set_update("Обновить", f"Вышла версия {rel.version}", highlight=True)
                self.herald.say(f"Вышла версия {rel.version}! Пора обновиться.", "Обновить", self.open_update)
                return
            self._set_update("Проверить", "Нет связи с GitHub" if err else "Последняя версия")
            if silent:
                self._check_mod()
            else:
                self.notify("Нет связи с GitHub" if err else "У вас последняя версия")
        if not silent:
            self._set_update("Проверяю…", enabled=False)
        check_in_background(answer)

    def announce_updated(self, version: str):
        """Called on the new window right after an in-place update."""
        self.herald.say(f"Готово! Теперь версия {version}.", ms=5000)
        QTimer.singleShot(5500, self._check_mod)

    def _check_mod(self):
        """Offer the newer in-game mod that came with this version of the app."""
        from .update import run_in_background
        from .. import mod_install

        def done(state, err):
            if isValid(self.gear) and not err and state == "outdated" and not self._mod_timer.isActive():
                self.herald.say("Мод для игры обновился. Поставить?", "Обновить", self._update_mod)
        run_in_background(mod_install.pak_state, done)

    def _update_mod(self):
        from .update import run_in_background
        from .. import mod_install

        def done(res, err):
            if not isValid(self.gear):
                return
            if err:
                self._mod_timer.stop()
                self.herald.say("Не вышло обновить мод.", ms=4000)
            elif res == "wait":
                if not self._mod_timer.isActive():
                    self._mod_timer.start()
                    self.herald.say("Закройте игру, и мод обновится.", ms=5000)
            else:
                self._mod_timer.stop()
                if res == "updated":
                    self.herald.say("Мод для игры обновлён.", ms=4000)
        run_in_background(mod_install.refresh_pak, done)

    def open_update(self):
        """One click: download the new code and switch to it without closing (restart if that fails)."""
        rel = self._release
        if not rel:
            self.check_update()
            return
        if not updater.can_self_update():
            self.notify("Запуск из исходников: обновитесь через git pull")
            return
        if rel.needs_new_exe:
            self._set_update("Обновить", "Нужен новый exe: попросите у автора", False, True)
            self.herald.say("Для этой версии нужен новый exe. Попросите у автора.", ms=6000)
            return
        from .update import install_in_background
        self._set_update("Скачиваю…", enabled=False, highlight=True)
        self.herald.say("Несу обновление…")

        def tick(done, total):
            if isValid(self.gear) and total:
                pct = done * 100 // total
                self._set_update(f"Скачиваю… {pct}%", enabled=False, highlight=True)
                self.herald.say(f"Несу обновление… {pct}%")

        def done(folder, err):
            if not isValid(self.gear):
                return
            if err:
                self._set_update("Обновить", f"Не вышло: {err}", highlight=True)
                self.herald.say("Не вышло обновиться. Попробуйте позже.", ms=5000)
                return
            from . import hotswap

            def restart(_err=""):
                self._set_update("Перезапуск…", enabled=False)
                self._save_now()
                updater.restart()
                QApplication.quit()
            if hotswap.available():
                for w in QApplication.topLevelWidgets():   # settings / mod windows belong to the old window
                    if isinstance(w, QDialog) and w.isVisible():
                        w.close()
                hotswap.swap(self, folder, rel.version, restart)
            else:
                restart()
        install_in_background(rel, done, tick)

    def open_settings(self):
        from .settings_dialog import SettingsDialog
        SettingsDialog(self).exec()

    def open_mod_dialog(self):
        self.open_settings()   # the mod lives in «Настройки» now

    def toggle_game_link(self, hid: str):
        hero = next((h for h in self.heroes if h.id == hid), None)
        if not hero:
            return
        if hero.game_link:
            hero.game_link = ""
            self.store.save(hero)
            self._update_card_for(hero)
            self.notify(f"«{hero.name}» больше не обновляется из игры")
            return
        game = self._game_party()
        if not game:
            self.notify("Нет данных из игры: запустите игру с модом DOS2 Builder Bridge")
            return
        if not bridge.link_by_name(hero, game):
            names = ", ".join(g.build.name for g in game)
            self.notify(f"В игре нет героя «{hero.name}». Есть: {names}")
            return
        hero.game_base = {}   # first sync after linking: the game's numbers win
        bridge.sync([hero], game)
        self.store.save(hero)
        self._update_card_for(hero)
        if self.build is hero:
            self.refresh()
        self.notify(f"«{hero.name}» теперь обновляется из игры")

    def reset_plan(self, hid: str):
        hero = next((h for h in self.heroes if h.id == hid), None)
        if not hero:
            return
        bridge.reset_plan(hero)
        self.store.save(hero)
        self._update_card_for(hero)
        if self.build is hero:
            self.refresh()
        self.notify(f"«{hero.name}»: план сброшен, всё как в игре")

    def _update_card_for(self, hero: Build):
        c = self.card_widgets.get(hero.id)
        if c:
            c.refresh(hero, self._subtitle(hero))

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
            c.link_requested.connect(self.toggle_game_link)
            c.reset_plan_requested.connect(self.reset_plan)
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
            c.refresh(self.build, self._subtitle(self.build))

    def select(self, hid: str):
        if self.build and self.build.id == hid:
            return
        self._save_now()
        before = self.tabs.snapshot() if self.build and self.isVisible() else None
        self.build = next((h for h in self.heroes if h.id == hid), None)
        self._mark_active()
        self.char_tab.snap()
        self.refresh()
        if before is not None:
            self.tabs.fade_from(before)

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
            if not h.build.game_link:   # from a save: follows newer saves by name (see _poll_saves)
                h.build.game_link = "save:" + h.build.name
                h.build.game_base = bridge.game_snapshot(h.build)
            self.heroes.append(h.build)
            self.store.save(h.build)
        if not chosen:
            return
        self._fill_cards()
        self.select(chosen[0].build.id)
        self.tabs.setCurrentIndex(0)
        names = ", ".join(h.build.name for h in chosen)
        where = "из игры (обновляются сами)" if not chosen[0].build.game_link.startswith("save:") else "из сохранения (обновляются с новыми сохранениями)"
        self.notify(f"Загружено {where}: {names}")

    # ---------- sharing: a hero travels as a chat message ---------------------------------------
    # Share = one click, the message is in the clipboard. The friend copies it in the chat and presses
    # «От друга» or Ctrl+V in the window; a dropped .dos2hero file works too. The clipboard is read only then.
    # In co-op no code is needed at all: the mod sends the whole party to every player.
    def share_hero(self, hid: str):
        from .. import cloud, share
        from .share_dialog import ShareCodeDialog, save_file
        hero = next(h for h in self.heroes if h.id == hid)
        self._save_now()
        if cloud.available():   # a short code: 482 917
            ShareCodeDialog(hero, self).exec()
            return
        QApplication.clipboard().setText(share.message(hero))
        self.notify(f"«{hero.name}» скопирован. Вставьте другу в чат", "Файлом", lambda: save_file(self, hero))

    def _shared_build(self, text: str):
        from .. import share
        if not share.find(text):
            return None
        try:
            return share.decode(text)
        except ValueError:
            return None

    def _add_shared(self, b: Build):
        self.herald.hide_away()
        self._add_hero(b, f"Герой «{b.name}» добавлен")

    def paste_hero(self):
        from .. import cloud
        text = QApplication.clipboard().text()
        b = self._shared_build(text)
        if b:
            self._add_shared(b)
        elif cloud.available() and cloud.looks_like_code(text):
            from .update import run_in_background
            self.notify("Ищу героя по коду…")
            run_in_background(lambda: cloud.fetch(text),
                              lambda b, err: self.notify(err) if err else self._add_shared(b))
        else:
            self.notify("В буфере нет героя: ни кода, ни сообщения друга")

    def add_by_code(self):
        """The «От друга» tile: a box for the friend's code (a code in the clipboard is already filled in)."""
        from .share_dialog import AddByCodeDialog
        dlg = AddByCodeDialog(self)
        if dlg.exec() == QDialog.Accepted and dlg.result_build:
            self._add_hero(dlg.result_build, f"Герой «{dlg.result_build.name}» добавлен")

    def dragEnterEvent(self, e):
        md = e.mimeData()
        if any(u.toLocalFile().lower().endswith(".dos2hero") for u in md.urls()) or \
                (md.hasText() and "DOS2B1:" in md.text()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        texts = []
        for u in md.urls():
            path = u.toLocalFile()
            if path.lower().endswith(".dos2hero"):
                try:
                    with open(path, encoding="utf-8") as f:
                        texts.append(f.read())
                except OSError:
                    pass
        if not texts and md.hasText():
            texts.append(md.text())
        added = 0
        for text in texts:
            b = self._shared_build(text) or self._file_build(text)
            if b:
                self._add_hero(b, f"Герой «{b.name}» добавлен")
                added += 1
        if not added:
            self.notify("Не похоже на героя DOS2 Builder")

    def _file_build(self, text: str):
        from .. import share
        try:
            return share.decode(text)
        except (ValueError, KeyError, TypeError):
            return None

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
        if self.hud.isVisible():
            self.hud.show_hero(b)
        if not b:
            return
        self._updating = True
        try:
            if self.name.text() != b.name:
                self.name.setText(b.name)
                self.name.setCursorPosition(0)   # a long name shows its start, not its end
            self.race.setCurrentIndex(max(0, self.race.findData(b.race)))
            self.level.set_value(b.level)
            self.portrait.setPixmap(icons.framed(icons.hero(b, 0), 64, active=True))
            s = self.rules.summary(b)
            plan = bridge.planned(b)
            n = sum(sum(v.values()) if isinstance(v, dict) else len(v) for v in plan.values())
            self.apply_btn.setVisible(bridge.can_apply(b) and n > 0)
            self.apply_btn.setText(f"Вложить в игре ({n})")
            self.apply_btn.setEnabled(self._pending_apply is None)

            rows = [("Атрибуты", s.attr_used, s.attr_total, 0), ("Боевые", s.combat_used, s.combat_total, 0),
                    ("Гражданские", s.civil_used, s.civil_total, 0), ("Таланты", s.talent_used, s.talent_total, 1),
                    ("Ячейки памяти", s.memory_used, s.memory_total, 2)]
            free_parts, over_parts = [], []
            free, over, tips = [0, 0, 0, 0], [0, 0, 0, 0], [[], [], [], []]
            for label, used, total, tab in rows:
                if used > total:
                    over[tab] += used - total
                    over_parts.append(f"{label.lower()} {used - total}")
                    tips[tab].append(f"{label}: лишних {used - total}")
                elif used < total:
                    free[tab] += total - used
                    free_parts.append(f"{label.lower()} {total - used}")
                    tips[tab].append(f"{label}: свободно {total - used}")
            for i in range(4):
                self.tabs.set_badge(i, over[i] or free[i], bool(over[i]), "\n".join(tips[i]))
            lines = []
            if free_parts:
                lines.append(f"<span style='color:{theme.MUTED}'>Свободно:</span> "
                             f"<span style='color:{theme.SOURCE}'>{', '.join(free_parts)}</span>")
            if over_parts:
                lines.append(f"<span style='color:{theme.MUTED}'>Лишние:</span> "
                             f"<span style='color:{theme.BAD}'>{', '.join(over_parts)}</span>")
            self.summary.setText("<br>".join(lines) if lines else
                                 f"<span style='color:{theme.MUTED}'>Все очки распределены</span>")
            self.tabs.currentWidget().refresh()
        finally:
            self._updating = False

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.toast.reposition()
        self.herald.reposition()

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
        if not getattr(self, "_warmed", False):
            self._warmed = True
            from . import mapart
            QTimer.singleShot(4000, mapart.prewarm)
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
        # runs for every event in the app, so it returns as early as it can
        t = e.type()
        if t == QEvent.Show:
            if isinstance(obj, QDialog):
                anim.fade_in_dialog(obj)
            return False
        if t not in (QEvent.KeyPress, QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            return False
        if t == QEvent.KeyPress and not e.isAutoRepeat() and self.isActiveWindow():
            # one press passes the filter several times (window, focus widget, its parents): count it once,
            # at the widget that gets it first
            first = QApplication.focusWidget() or self
            if obj is first and self._konami.feed(e.nativeVirtualKey()):
                self.open_journey()
        elif obj is getattr(self, "portrait", None) and t in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            # quick clicks arrive as press, double-click, press...: both count
            self._portrait_clicks += 1
            self._click_reset.start()
            if self._portrait_clicks >= 5:
                self._portrait_clicks = 0
                self.open_journey()
        return False

    def open_journey(self):
        from .easter import Journey
        if getattr(self, "_journey", None) is not None:   # already running
            return
        self._journey = Journey(self.centralWidget())
        # the scene deletes itself on close: forget it then, or the next open touches a dead object
        self._journey.destroyed.connect(lambda: setattr(self, "_journey", None))
        self._journey.start()

    def closeEvent(self, e):
        self.hud.close()   # a tool window of its own: it would outlive the main one
        QApplication.instance().removeEventFilter(self)
        self.hotkey.stop()
        self._save_now()
        super().closeEvent(e)
