"""Share a hero (code or file) and add a hero from a friend's code or file."""
from __future__ import annotations

import os

from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel,
                               QPlainTextEdit, QPushButton, QVBoxLayout)

from .. import share
from ..model import Build
from . import theme


class ShareDialog(QDialog):
    def __init__(self, build: Build, parent=None):
        super().__init__(parent)
        self.build = build
        self.copied = False
        self.setWindowTitle(f"Поделиться: {build.name}")
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        t = QLabel("Отправьте этот код другу в любом мессенджере. Он нажмёт «Добавить по коду» и вставит его. "
                   "В коде вся прокачка, навыки и снаряжение героя.")
        t.setWordWrap(True)
        v.addWidget(t)
        self.code = QPlainTextEdit(share.encode(build))
        self.code.setReadOnly(True)
        self.code.setFixedHeight(120)
        self.code.setStyleSheet("font-family: Consolas, monospace; font-size: 10pt;")
        v.addWidget(self.code)
        size = QLabel(f"Длина кода: {len(self.code.toPlainText())} символов")
        size.setObjectName("muted")
        v.addWidget(size)
        row = QHBoxLayout()
        copy = QPushButton("Скопировать код", objectName="primary")
        copy.clicked.connect(self._copy)
        save = QPushButton("Сохранить файлом")
        save.setToolTip("Файл можно отправить, если код слишком длинный для чата")
        save.clicked.connect(self._save)
        close = QPushButton("Закрыть")
        close.clicked.connect(self.accept)
        row.addWidget(copy)
        row.addWidget(save)
        row.addStretch()
        row.addWidget(close)
        v.addLayout(row)

    def _copy(self):
        QApplication.clipboard().setText(self.code.toPlainText())
        self.copied = True
        self.accept()

    def _save(self):
        name = "".join(ch for ch in self.build.name if ch.isalnum() or ch in " -_") or "hero"
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить героя",
                                              os.path.join(os.path.expanduser("~"), "Desktop", name + share.FILE_EXT),
                                              f"Герой DOS2 (*{share.FILE_EXT})")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(share.encode(self.build))
            self.accept()


class AddByCodeDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.result_build: Build | None = None
        self.setWindowTitle("Добавить героя по коду")
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        t = QLabel("Вставьте код, который прислал друг, или откройте файл героя.")
        t.setWordWrap(True)
        v.addWidget(t)
        self.code = QPlainTextEdit()
        self.code.setPlaceholderText("DOS2B1:…")
        self.code.setFixedHeight(120)
        self.code.setStyleSheet("font-family: Consolas, monospace; font-size: 10pt;")
        clip = QApplication.clipboard().text().strip()
        if clip.startswith(share.PREFIX):
            self.code.setPlainText(clip)
        v.addWidget(self.code)
        self.err = QLabel()
        self.err.setStyleSheet(f"color: {theme.BAD};")
        self.err.setWordWrap(True)
        v.addWidget(self.err)
        btns = QDialogButtonBox()
        ok = btns.addButton("Добавить героя", QDialogButtonBox.AcceptRole)
        ok.setObjectName("primary")
        open_file = btns.addButton("Открыть файл", QDialogButtonBox.ActionRole)
        open_file.clicked.connect(self._open)
        btns.addButton("Отмена", QDialogButtonBox.RejectRole)
        btns.accepted.connect(self._accept)
        btns.rejected.connect(self.reject)
        v.addWidget(btns)

    def _open(self):
        path, _ = QFileDialog.getOpenFileName(self, "Открыть героя", os.path.expanduser("~"),
                                              f"Герой DOS2 (*{share.FILE_EXT} *.json)")
        if path:
            with open(path, encoding="utf-8") as f:
                self.code.setPlainText(f.read())
            self._accept()

    def _accept(self):
        try:
            self.result_build = share.decode(self.code.toPlainText())
        except Exception as e:  # noqa: BLE001
            self.err.setText(str(e) if isinstance(e, ValueError) else f"Не удалось прочитать: {e}")
            return
        self.accept()
