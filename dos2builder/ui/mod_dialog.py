"""«Мод для игры»: install / update / remove the in-game mod and switch its features on and off."""
from __future__ import annotations

import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QVBoxLayout, QWidget)

from .. import mod_install as mi
from . import theme

FEATURES = [
    ("hints_attributes", "Подсказки на атрибутах",
     "Урон сейчас и после +1 очка, реальный прирост урона"),
    ("hints_abilities", "Подсказки на боевых способностях",
     "Сколько даст +1 очко в школу или оружейную способность"),
    ("hints_skills", "Подсказки на навыках",
     "Сколько урона заклинанию даст +1 Интеллект и +1 в его школу"),
    ("hints_best", "«Лучшее вложение для урона»",
     "Золотая строка: куда выгоднее всего вложить следующее очко"),
    ("bridge_export", "Связь с билдером",
     "Отряд из игры попадает в приложение и обновляется сам"),
    ("achievements", "Достижения Steam с модами",
     "Script Extender снимает запрет на достижения в сохранениях с модами"),
    ("debug", "Режим отладки",
     "Консоль и логи Script Extender, файл проверки подсказок. Обычно не нужен"),
]


class ModDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Мод для игры")
        self.setMinimumWidth(620)
        v = QVBoxLayout(self)
        v.setSpacing(4)
        intro = QLabel("Мод DOS2 Builder Bridge показывает подсказки прямо в тултипах игры и передаёт отряд в "
                       "приложение. Для него нужен Script Extender: установка скачает его с GitHub автора "
                       "(Norbyte). В совместной игре мод нужен у всех игроков.")
        intro.setWordWrap(True)
        v.addWidget(intro)

        box = QWidget(objectName="modState")
        box.setStyleSheet(f"#modState {{ border: 1px solid {theme.BORDER}; border-radius: 4px; }}")
        self.state = QVBoxLayout(box)
        self.state.setContentsMargins(10, 8, 10, 8)
        self.state.setSpacing(2)
        v.addWidget(box)

        row = QHBoxLayout()
        self.install_btn = QPushButton("Установить мод", objectName="primary")
        self.install_btn.clicked.connect(self._install)
        self.remove_btn = QPushButton("Удалить мод")
        self.remove_btn.clicked.connect(self._remove)
        row.addWidget(self.install_btn)
        row.addWidget(self.remove_btn)
        row.addStretch()
        v.addLayout(row)

        cap = QLabel("Что включено")
        cap.setStyleSheet(f"color: {theme.GOLD}; font-weight: 700; margin-top: 6px;")
        v.addWidget(cap)
        self.settings = mi.load_settings()
        self.boxes: dict[str, QCheckBox] = {}
        for key, label, tip in FEATURES:
            cb = QCheckBox(label)
            cb.setToolTip(tip)
            cb.setChecked(bool(self.settings.get(key)))
            cb.toggled.connect(self._settings_changed)
            self.boxes[key] = cb
            v.addWidget(cb)
            hint = QLabel(tip)
            hint.setObjectName("muted")
            hint.setStyleSheet("margin-left: 26px; margin-bottom: 2px;")
            v.addWidget(hint)
        self.saved_note = QLabel("")
        self.saved_note.setObjectName("muted")
        v.addWidget(self.saved_note)

        self.log = QPlainTextEdit(readOnly=True)
        self.log.setFixedHeight(110)
        self.log.setVisible(False)
        v.addWidget(self.log)

        close = QPushButton("Закрыть")
        close.clicked.connect(self.accept)
        bottom = QHBoxLayout()
        bottom.addStretch()
        bottom.addWidget(close)
        v.addLayout(bottom)

        self._job = None
        self._poll = QTimer(self, interval=100)
        self._poll.timeout.connect(self._check_job)
        self._refresh()

    # ---------- status ----------------------------------------------------------------------
    def _refresh(self):
        st = mi.status()
        ok, bad, muted = theme.SOURCE, theme.BAD, theme.MUTED

        def line(good: bool, text: str, fix: str = "") -> str:
            out = f"<span style='color:{ok if good else bad}'>{text}</span>"
            return out + (f" <span style='color:{muted}'>({fix})</span>" if fix and not good else "")

        mod_text = {"current": "Мод установлен, последняя версия", "outdated": "Мод установлен, есть новая версия",
                    "missing": "Мод не установлен"}[st["mod"]]
        on = [p for p, e in st["profiles"].items() if e]
        lines = [
            line(bool(st["game"]), f"Игра: {st['game']}" if st["game"] else "Игра не найдена",
                 "Steam или GOG, Definitive Edition"),
            line(st["extender"], "Script Extender установлен" if st["extender"] else "Script Extender не установлен"),
            line(st["mod"] == "current", mod_text),
            line(bool(on), "Включён в профилях: " + ", ".join(on) if on else "Мод не включён ни в одном профиле"),
        ]
        if st["running"]:
            lines.append(f"<span style='color:{bad}'>Игра запущена: закройте её, чтобы установить или удалить мод</span>")
        while self.state.count():
            w = self.state.takeAt(0).widget()
            if w:
                w.deleteLater()
        for text in lines:
            lab = QLabel(text)
            lab.setTextFormat(Qt.RichText)
            lab.setMinimumHeight(lab.fontMetrics().height() + 6)
            self.state.addWidget(lab)
        installed = st["mod"] != "missing"
        self.install_btn.setText("Обновить мод" if st["mod"] == "outdated" else
                                 ("Переустановить" if installed else "Установить мод"))
        busy = self._job is not None
        self.install_btn.setEnabled(bool(st["game"]) and not st["running"] and not busy)
        self.remove_btn.setEnabled(installed and not st["running"] and not busy)

    # ---------- settings --------------------------------------------------------------------
    def _settings_changed(self, *_):
        for key, cb in self.boxes.items():
            self.settings[key] = cb.isChecked()
        self.settings["hints_report"] = self.settings.get("debug", False)
        try:
            mi.save_settings(self.settings)
            self.saved_note.setText("Сохранено. Подсказки применятся сразу, достижения и отладка — "
                                    "при следующем запуске игры.")
        except OSError as e:
            self.saved_note.setText(f"Не удалось сохранить: {e}")

    # ---------- install / remove in the background -----------------------------------------
    def _run(self, fn):
        self.log.clear()
        self.log.setVisible(True)
        job = {"lines": [], "done": False, "error": None}
        self._job = job

        def work():
            try:
                fn(lambda s: job["lines"].append(s))
            except Exception as e:  # noqa: BLE001
                job["error"] = str(e)
            job["done"] = True
        threading.Thread(target=work, daemon=True).start()
        self._refresh()
        self._poll.start()

    def _check_job(self):
        job = self._job
        if not job:
            return
        while job["lines"]:
            self.log.appendPlainText(job["lines"].pop(0))
        if not job["done"]:
            return
        self._poll.stop()
        self._job = None
        self.log.appendPlainText(f"Ошибка: {job['error']}" if job["error"] else "Готово.")
        self._refresh()

    def _install(self):
        self._run(lambda log: mi.install(log=log))

    def _remove(self):
        self._run(lambda log: mi.uninstall(log=log))
