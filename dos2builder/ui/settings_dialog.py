"""«Настройки» (the gear at the bottom of the sidebar): the app on the left, the in-game mod on the right."""
from __future__ import annotations

import json
import os
import time

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .. import __version__, bridge
from . import ornate, theme
from .emblems import StatusRow, WaxSeal
from .mod_dialog import ModPanel, caption


def _ago(t: float) -> str:
    s = max(0, int(time.time() - t))
    if s < 60:
        return f"{s} с назад"
    if s < 3600:
        return f"{s // 60} мин назад"
    if s < 86400:
        return f"{s // 3600} ч назад"
    return time.strftime("%d.%m %H:%M", time.localtime(t))


def _party_size() -> int | None:
    try:
        with open(bridge.PARTY_PATH, encoding="utf-8") as f:
            return len(json.load(f).get("heroes") or [])
    except (OSError, ValueError):
        return None


class SettingsDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window_ = window
        self.setWindowTitle("Настройки")
        v = QVBoxLayout(self)
        # no minimum width on the dialog itself: that stopped Qt from tracking the height, and notes that
        # appear later were squeezed over their neighbours. The panels carry the width; see ModPanel.relayout
        v.setContentsMargins(16, 14, 16, 12)
        cols = QHBoxLayout()
        cols.setSpacing(16)
        v.addLayout(cols)

        # ---- the app ----
        app = ornate.Panel("Приложение")
        a = QVBoxLayout(app)
        a.setContentsMargins(18, 34, 18, 16)
        a.setSpacing(4)
        head = QHBoxLayout()
        head.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        name = QLabel("DOS2 Builder")
        name.setStyleSheet(f"color: {theme.GOLD_HI}; font-size: 18pt;")
        titles.addWidget(name)
        ver = QLabel(f"Версия {__version__}")
        ver.setObjectName("muted")
        titles.addWidget(ver)
        head.addLayout(titles)
        head.addWidget(WaxSeal(50))
        head.addStretch()
        a.addLayout(head)

        a.addWidget(caption("Обновления"))
        self.status = QLabel()
        self.status.setWordWrap(True)
        a.addWidget(self.status)
        row = QHBoxLayout()
        self.update_btn = QPushButton(objectName="primary")
        self.update_btn.clicked.connect(window.open_update)
        row.addWidget(self.update_btn)
        row.addStretch()
        a.addLayout(row)

        a.addWidget(caption("Связь с игрой"))
        self.link = QVBoxLayout()
        self.link.setSpacing(2)
        a.addLayout(self.link)
        a.addStretch()
        a.addWidget(caption("Папки"))
        row = QHBoxLayout()
        for text, path in (("Герои", window.store.folder), ("Журнал мода", os.path.dirname(bridge.PARTY_PATH))):
            b = QPushButton(text)
            b.setToolTip(path)
            b.setEnabled(os.path.isdir(path))
            b.clicked.connect(lambda _=False, p=path: QDesktopServices.openUrl(QUrl.fromLocalFile(p)))
            row.addWidget(b)
        row.addStretch()
        a.addLayout(row)
        app.setMinimumWidth(380)
        cols.addWidget(app, 2)

        # ---- the mod ----
        mod = ornate.Panel("Мод для игры")
        m = QVBoxLayout(mod)
        m.setContentsMargins(18, 34, 18, 16)
        self.mod = ModPanel()
        self.mod.installed.connect(self._show_link)
        m.addWidget(self.mod)
        mod.setMinimumWidth(540)
        cols.addWidget(mod, 3)

        close = QPushButton("Закрыть")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(close)
        v.addLayout(row)

        window.update_state.changed.connect(self.show_state)
        self.show_state(*window.update_state.value)
        self._show_link()

    def show_state(self, button: str, status: str, enabled: bool, _highlight: bool):
        self.update_btn.setText(button)
        self.update_btn.setEnabled(enabled)
        self.status.setText(status or "Проверяется при запуске")

    def _show_link(self):
        heroes = self.window_.heroes
        linked = sum(1 for h in heroes if h.game_link)
        t = bridge.mtime()
        size = _party_size()
        if t and size is not None:
            game = (time.time() - t < 600, "Данные из игры", f"{_ago(t)}, героев: {size}")
        else:
            game = (None, "Данных из игры нет", "появятся, когда мод запустится")
        rows = [game,
                (linked > 0 or None, "Связано героев", f"{linked} из {len(heroes)}"),
                (None, "Без мода", "герои берутся из новых сохранений")]
        while self.link.count():
            w = self.link.takeAt(0).widget()
            if w:
                w.deleteLater()
        for row in rows:
            self.link.addWidget(StatusRow(*row))
