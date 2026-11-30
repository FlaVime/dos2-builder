"""Pick a save (with its screenshot), click the heroes to bring over, import them."""
from __future__ import annotations

import datetime as dt
import os

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout, QWidget)

from .. import bridge, save_import
from ..calc import Rules
from ..gamedata import SCHOOLS
from ..lspk import Pak
from ..model import RACES
from ..paths import documents
import threading

from . import icons, ornate, theme
from .squirrel import LoadingOverlay


def save_screenshot(path: str) -> QPixmap:
    try:
        pak = Pak(path)
        png = [e for e in pak.entries if e.name.lower().endswith(".png")]
        pm = QPixmap()
        if png:
            pm.loadFromData(pak.read(png[0]))
        return pm
    except Exception:  # noqa: BLE001
        return QPixmap()


class Preview(QWidget):
    """Save screenshot with rounded corners and a soft fade at the bottom."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(230)
        self.pm = QPixmap()
        self.caption = ""

    def set(self, pm: QPixmap, caption: str):
        self.pm, self.caption = pm, caption
        self.setFixedHeight(230 if not pm.isNull() else 64)   # the mod's party has no screenshot: just a title
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, 6, 6)
        p.fillPath(path, QColor(20, 15, 11))
        if not self.pm.isNull():
            p.save()
            p.setClipPath(path)
            src = QRectF(self.pm.rect())
            scale = max(r.width() / src.width(), r.height() / src.height())
            w, h = src.width() * scale, src.height() * scale
            p.drawPixmap(QRectF(r.center().x() - w / 2, r.center().y() - h / 2, w, h), self.pm, src)
            p.restore()
        from PySide6.QtGui import QLinearGradient, QPen
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0.55, QColor(0, 0, 0, 0))
        g.setColorAt(1, QColor(10, 8, 6, 235))
        p.fillPath(path, g)
        p.setPen(QPen(QColor(theme.GOLD), 1.2))
        p.drawPath(path)
        f = p.font()
        f.setPointSizeF(15)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(theme.GOLD_HI))
        p.drawText(r.adjusted(16, 0, -16, -14), Qt.AlignLeft | Qt.AlignBottom, self.caption)
        p.end()


class HeroPick(QFrame):
    """Clickable hero card; gold frame when selected."""

    toggled = Signal()

    def __init__(self, hero, rules: Rules, parent=None):
        super().__init__(parent)
        self.hero = hero
        self.checked = True
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(96)
        b = hero.build
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 8, 12, 8)
        pic = QLabel()
        pic.setPixmap(icons.framed(icons.hero(b), 72))
        h.addWidget(pic)
        top = sorted(((v, k) for k, v in b.abilities.items() if k in SCHOOLS and v), reverse=True)[:2]
        schools = ", ".join(f"{rules.gd.name(k)} {v}" for v, k in top)
        txt = QLabel(f"<span style='font-size:14pt; color:{theme.GOLD_HI}'><b>{b.name}</b></span><br>"
                     f"<span style='color:{theme.TEXT}'>{RACES.get(b.race, b.race)}, {b.level} уровень</span><br>"
                     f"<span style='color:{theme.MUTED}'>{schools}</span>")
        txt.setWordWrap(True)
        h.addWidget(txt, 1)
        self.mark = QLabel()
        h.addWidget(self.mark)
        self._style()

    def _style(self):
        if self.checked:
            self.setStyleSheet(f"HeroPick {{ background: #33281a; border: 1px solid {theme.GOLD}; border-radius: 5px; }}")
            self.mark.setText(f"<span style='color:{theme.GOLD_HI}; font-size:16pt'>✓</span>")
        else:
            self.setStyleSheet("HeroPick { background: #18130e; border: 1px solid #3a2f20; border-radius: 5px; }"
                               f"HeroPick:hover {{ border-color: {theme.BORDER}; }}")
            self.mark.setText("")

    def set_checked(self, on: bool):
        self.checked = on
        self._style()
        self.toggled.emit()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.set_checked(not self.checked)


class ImportDialog(QDialog):
    def __init__(self, rules: Rules, parent=None):
        super().__init__(parent)
        self.rules = rules
        self.setWindowTitle("Загрузить героев из сохранения")
        self.resize(1080, 680)
        self.heroes: list = []
        self.picks: list[HeroPick] = []
        root = QHBoxLayout(self)
        root.setSpacing(14)

        left_panel = ornate.Panel("Сохранения")   # framed like the right side
        left = QVBoxLayout(left_panel)
        left.setContentsMargins(10, 30, 10, 10)
        self.saves = QListWidget()
        self.saves.setFixedWidth(300)
        self.saves.setStyleSheet(
            "QListWidget { background: transparent; border: none; }"
            "QListWidget::item { border: 1px solid transparent; border-radius: 4px; padding: 6px 8px; margin: 1px 0; }"
            f"QListWidget::item:hover {{ border-color: {theme.BORDER}; }}"
            f"QListWidget::item:selected {{ background: #33281a; border-color: {theme.GOLD}; color: {theme.GOLD_HI}; }}")
        today = dt.date.today()
        if bridge.available():
            d = dt.datetime.fromtimestamp(bridge.mtime())
            when = d.strftime("сегодня, %H:%M") if d.date() == today else d.strftime("%d.%m.%Y, %H:%M")
            it = QListWidgetItem(f"Из игры (мод)\n{when}")
            it.setToolTip("Отряд прямо из запущенной игры: мод DOS2 Builder Bridge обновляет его каждые 2 секунды")
            it.setData(Qt.UserRole, bridge.PARTY_PATH)
            it.setData(Qt.UserRole + 1, "Из игры")
            it.setSizeHint(QSize(280, 50))
            self.saves.addItem(it)
        for s in save_import.list_saves():
            d = dt.datetime.fromtimestamp(s.mtime)
            when = d.strftime("сегодня, %H:%M") if d.date() == today else d.strftime("%d.%m.%Y, %H:%M")
            it = QListWidgetItem(f"{s.title}\n{when}")
            it.setData(Qt.UserRole, s.path)
            it.setData(Qt.UserRole + 1, s.title)
            it.setSizeHint(QSize(280, 50))
            self.saves.addItem(it)
        left.addWidget(self.saves, 1)
        browse = QPushButton("Выбрать файл сохранения…")
        browse.setToolTip("Если сохранений нет в списке: укажите файл .lsv вручную")
        browse.clicked.connect(self._browse)
        left.addWidget(browse)
        root.addWidget(left_panel)

        right_frame = ornate.OrnateFrame()
        right = QVBoxLayout(right_frame)
        right.setContentsMargins(20, 18, 20, 16)
        self.preview = Preview()
        right.addWidget(self.preview)
        row = QHBoxLayout()
        self.party_cap = QLabel()
        self.party_cap.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        link = (f"QPushButton {{ background: transparent; border: none; color: {theme.GOLD}; "
                "text-decoration: underline; padding: 2px 6px; }}")
        self.all_btn = QPushButton("выбрать всех")
        self.none_btn = QPushButton("никого")
        for btn in (self.all_btn, self.none_btn):
            btn.setStyleSheet(link)
            btn.setCursor(Qt.PointingHandCursor)
        self.all_btn.clicked.connect(lambda: self._set_all(True))
        self.none_btn.clicked.connect(lambda: self._set_all(False))
        row.addWidget(self.party_cap, 1)
        row.addWidget(self.all_btn)
        row.addWidget(self.none_btn)
        right.addLayout(row)
        self.grid = QGridLayout()
        self.grid.setSpacing(8)
        right.addLayout(self.grid)
        right.addStretch()
        note = QLabel("Перенесутся уровень, атрибуты, способности, таланты, навыки в памяти, портрет "
                      "и надетые предметы с бонусами и рунами.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        note.setStyleSheet("background: transparent;")
        right.addWidget(note)
        bottom = QHBoxLayout()
        bottom.addStretch()
        cancel = QPushButton("Отмена")
        cancel.clicked.connect(self.reject)
        self.ok = QPushButton("Загрузить", objectName="primary")
        self.ok.setMinimumWidth(220)
        self.ok.clicked.connect(self.accept)
        bottom.addWidget(cancel)
        bottom.addWidget(self.ok)
        right.addLayout(bottom)
        root.addWidget(right_frame, 1)
        self.overlay = LoadingOverlay(right_frame)
        self._job = None
        self._poll = QTimer(self, interval=60)
        self._poll.timeout.connect(self._check_job)

        self.saves.currentItemChanged.connect(lambda cur, _p: QTimer.singleShot(0, lambda: self._load(cur)))
        if self.saves.count():
            self.saves.setCurrentRow(0)
        else:
            self.party_cap.setText(f"Сохранений не нашлось в папке {save_import.SAVES_ROOT}")
            self._update_ok()

    def _browse(self):
        start = save_import.SAVES_ROOT if os.path.isdir(save_import.SAVES_ROOT) else documents()
        path, _ = QFileDialog.getOpenFileName(self, "Файл сохранения DOS2", start, "Сохранения DOS2 (*.lsv)")
        if not path:
            return
        title = os.path.basename(os.path.dirname(path)) or os.path.basename(path)
        d = dt.datetime.fromtimestamp(os.path.getmtime(path))
        it = QListWidgetItem(f"{title}\n{d.strftime('%d.%m.%Y, %H:%M')}")
        it.setData(Qt.UserRole, path)
        it.setData(Qt.UserRole + 1, title)
        it.setSizeHint(QSize(280, 50))
        self.saves.insertItem(0, it)
        self.saves.setCurrentRow(0)

    def _load(self, item):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.picks.clear()
        self.heroes = []
        if not item:
            return
        path = item.data(Qt.UserRole)
        from_game = path == bridge.PARTY_PATH
        self.preview.set(QPixmap() if from_game else save_screenshot(path), item.data(Qt.UserRole + 1))
        self.party_cap.setText("")
        self.ok.setEnabled(False)
        self.overlay.show_over()
        job = {"path": path, "done": False, "heroes": [], "error": None}
        self._job = job
        skill_ids = set(self.rules.gd.skill_by_id)

        def work():   # parsing a save takes about a second; keep the UI (and the knight) moving
            try:
                reader = bridge.read_party if from_game else save_import.read_party
                job["heroes"] = reader(path, skill_ids, self.rules)
            except Exception as e:  # noqa: BLE001
                job["error"] = e
            job["done"] = True
        threading.Thread(target=work, daemon=True).start()
        self._poll.start()

    def _check_job(self):
        job = self._job
        if not job or not job["done"]:
            return
        self._poll.stop()
        self.overlay.hide()
        if job["error"]:
            self.party_cap.setText(f"Не удалось прочитать это сохранение: {job['error']}")
            self._update_ok()
            return
        self.heroes = job["heroes"]
        self.party_cap.setText("Нажмите на героя, чтобы отметить его или снять отметку:" if self.heroes else
                               "В этом сохранении нет героев отряда.")
        for i, h in enumerate(self.heroes):
            pick = HeroPick(h, self.rules)
            pick.toggled.connect(self._update_ok)
            self.grid.addWidget(pick, i // 2, i % 2)
            self.picks.append(pick)
        self._update_ok()

    def _set_all(self, on: bool):
        for p in self.picks:
            p.set_checked(on)

    def _update_ok(self, *_):
        n = sum(p.checked for p in self.picks)
        self.ok.setEnabled(n > 0)
        word = "героя" if n in (2, 3, 4) else ("героев" if n != 1 else "героя")
        self.ok.setText(f"Загрузить {n} {word}" if n else "Отметьте героев")
        self.all_btn.setVisible(bool(self.picks))
        self.none_btn.setVisible(bool(self.picks))

    def chosen(self) -> list:
        return [p.hero for p in self.picks if p.checked]
