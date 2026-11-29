"""«Настройки» (the gear at the bottom of the sidebar): app updates and the in-game mod, apart from the heroes."""
from __future__ import annotations

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import __version__
from . import theme


def _section(title: str, text: str) -> tuple[QWidget, QVBoxLayout]:
    box = QWidget(objectName="setSection")
    box.setStyleSheet(f"#setSection {{ border: 1px solid {theme.BORDER}; border-radius: 4px; }}")
    v = QVBoxLayout(box)
    v.setContentsMargins(12, 10, 12, 10)
    head = QLabel(title)
    head.setStyleSheet(f"color: {theme.GOLD_HI}; font-weight: bold;")
    v.addWidget(head)
    body = QLabel(text)
    body.setWordWrap(True)
    body.setStyleSheet(f"color: {theme.MUTED};")
    v.addWidget(body)
    return box, v


class SettingsDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window_ = window
        self.setWindowTitle("Настройки")
        self.setMinimumWidth(520)
        v = QVBoxLayout(self)
        v.setSpacing(10)

        box, s = _section("Обновления программы",
                          f"Установлена версия {__version__}. Обновления приходят с GitHub автора и ставятся "
                          "одной кнопкой, программа при этом не закрывается.")
        self.status = QLabel()
        self.status.setWordWrap(True)
        s.addWidget(self.status)
        row = QHBoxLayout()
        self.update_btn = QPushButton(objectName="primary")
        self.update_btn.clicked.connect(window.open_update)
        row.addWidget(self.update_btn)
        row.addStretch()
        s.addLayout(row)
        v.addWidget(box)

        box, s = _section("Мод для игры",
                          "Подсказки в тултипах игры и связь отряда с программой. Здесь же его установка, "
                          "обновление, удаление и включение отдельных функций.")
        row = QHBoxLayout()
        mod = QPushButton("Открыть настройки мода")
        mod.clicked.connect(window.open_mod_dialog)
        row.addWidget(mod)
        row.addStretch()
        s.addLayout(row)
        v.addWidget(box)

        close = QPushButton("Закрыть")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(close)
        v.addLayout(row)

        window.update_state.changed.connect(self.show_state)
        self.show_state(*window.update_state.value)

    def show_state(self, button: str, status: str, enabled: bool, _highlight: bool):
        self.update_btn.setText(button)
        self.update_btn.setEnabled(enabled)
        self.status.setText(status)
        self.status.setVisible(bool(status))
