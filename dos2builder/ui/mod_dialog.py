"""The in-game mod part of «Настройки»: install / update / remove it and switch its features on and off."""
from __future__ import annotations

import threading

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import mod_install as mi
from . import theme
from .anim import fit_window
from .emblems import StatusRow

# (group, [(setting, label, what it does)])
FEATURES = [
    ("Подсказки в игре", [
        ("hints_attributes", "Атрибуты", "Урон сейчас и после +1 очка"),
        ("hints_abilities", "Боевые способности", "Что даст +1 в школу или оружие"),
        ("hints_skills", "Навыки", "Прирост урона заклинания от +1 Интеллекта и +1 в школу"),
        ("hints_best", "Лучшее вложение", "Золотая строка: куда выгоднее вложить следующее очко"),
        ("hints_items", "Предметы", "Сравнение с надетым: урон, броня, бонусы"),
    ]),
    ("Связь с приложением", [
        ("bridge_export", "Передавать отряд", "Герои из игры обновляются здесь сами. В кооперативе данные шлёт хост"),
        ("apply_from_app", "Вложение очков", "Кнопка «Вложить в игре» тратит свободные очки по плану. "
                                                      "У хоста этот переключатель решает за всю игру"),
    ]),
    ("Прочее", [
        ("achievements", "Достижения Steam", "Не отключать достижения в сохранениях с модами"),
        ("debug", "Отладка", "Консоль Script Extender и файл проверки подсказок"),
    ]),
]


def caption(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setStyleSheet(f"color: {theme.GOLD}; font-weight: 700; margin-top: 8px;")
    return lab


class ModPanel(QWidget):
    installed = Signal()   # the mod was installed, updated or removed

    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        intro = QLabel("Подсказки в тултипах игры и связь отряда с приложением. "
                       "В кооперативе мод одной версии нужен у всех игроков.")
        intro.setWordWrap(True)
        intro.setObjectName("muted")
        v.addWidget(intro)

        self.state = QVBoxLayout()
        self.state.setSpacing(2)
        self.state.setContentsMargins(0, 6, 0, 4)
        v.addLayout(self.state)

        row = QHBoxLayout()
        self.install_btn = QPushButton("Установить мод", objectName="primary")
        self.install_btn.clicked.connect(self._install)
        self.remove_btn = QPushButton("Удалить")
        self.remove_btn.clicked.connect(self._remove)
        row.addWidget(self.install_btn)
        row.addWidget(self.remove_btn)
        # progress of install / remove: one line beside the buttons, so nothing below moves
        self.log = QLabel()
        self.log.setObjectName("muted")
        self.log.setMinimumWidth(10)
        row.addWidget(self.log, 1)
        v.addLayout(row)

        self.settings = mi.load_settings()
        self.boxes: dict[str, QCheckBox] = {}
        for group, items in FEATURES:
            v.addWidget(caption(group))
            for key, label, tip in items:
                line = QHBoxLayout()
                line.setSpacing(10)
                cb = QCheckBox(label)
                cb.setMinimumWidth(170)
                cb.setChecked(bool(self.settings.get(key)))
                cb.toggled.connect(self._settings_changed)
                self.boxes[key] = cb
                hint = QLabel(tip)
                hint.setObjectName("muted")
                hint.setWordWrap(True)
                line.addWidget(cb, 0, Qt.AlignTop)
                line.addWidget(hint, 1)
                v.addLayout(line)
        v.addWidget(caption("Проверка"))
        trow = QHBoxLayout()
        self.test_btn = QPushButton("Проверить мод в игре")
        self.test_btn.setToolTip("Мод сам проверит вложение очков и связь с программой на загруженной игре "
                                 "и всё вернёт назад. Друг не нужен.")
        self.test_btn.clicked.connect(self._selftest)
        trow.addWidget(self.test_btn)
        trow.addStretch()
        v.addLayout(trow)
        self.test_note = QLabel()
        self.test_note.setObjectName("muted")
        self.test_note.setWordWrap(True)
        self.test_note.hide()
        v.addWidget(self.test_note)
        self._test_timer = QTimer(self, interval=2000)
        self._test_timer.timeout.connect(self._selftest_check)
        if mi.selftest_pending():
            self._selftest_wait()

        self.saved_note = QLabel("")
        self.saved_note.setObjectName("muted")
        self.saved_note.setWordWrap(True)
        v.addWidget(self.saved_note)
        v.addStretch()

        self._job = None
        self._poll = QTimer(self, interval=100)
        self._poll.timeout.connect(self._check_job)
        self._refresh()

    # ---------- status ----------------------------------------------------------------------
    def _refresh(self):
        st = mi.status()
        mod = {"current": (True, "Мод установлен", "последняя версия"),
               "outdated": (False, "Мод установлен", "есть новая версия"),
               "missing": (False, "Мод не установлен", "")}[st["mod"]]
        on = [p for p, e in st["profiles"].items() if e]
        rows = [
            (bool(st["game"]), "Игра", st["game"] or "не найдена: нужна Definitive Edition"),
            (st["extender"], "Script Extender", "стоит" if st["extender"] else "не установлен"),
            mod,
            (bool(on), "Профили", ", ".join(on) if on else "мод нигде не включён"),
        ]
        if st["running"]:
            rows.append((None, "Игра запущена", "закройте её, чтобы поставить или удалить мод"))
        while self.state.count():
            w = self.state.takeAt(0).widget()
            if w:
                w.deleteLater()
        for row in rows:
            self.state.addWidget(StatusRow(*row))
        fit_window(self)
        installed = st["mod"] != "missing"
        self.install_btn.setText("Обновить мод" if st["mod"] == "outdated" else
                                 ("Переустановить" if installed else "Установить мод"))
        busy = self._job is not None
        self.install_btn.setEnabled(bool(st["game"]) and not st["running"] and not busy)
        self.remove_btn.setEnabled(installed and not st["running"] and not busy)

    # ---------- self-test -------------------------------------------------------------------
    def _selftest(self):
        try:
            mi.selftest_start()
        except OSError as e:
            self.test_note.setText(f"Не удалось: {e}")
            return
        self.settings = mi.load_settings()
        self._selftest_wait()

    def _selftest_wait(self):
        self.test_btn.setEnabled(False)
        self.test_note.show()
        self.test_note.setStyleSheet("")
        self.test_note.setText("Запустите игру и загрузите любое сохранение. Когда появится сообщение "
                               "«проверка готова», выйдите БЕЗ сохранения.")
        fit_window(self)
        self._test_timer.start()

    def _selftest_check(self):
        text = mi.selftest_result()
        if text is None:
            return
        self._test_timer.stop()
        self.settings = mi.load_settings()
        self.test_btn.setEnabled(True)
        self.test_note.show()
        bad = [line for line in text.splitlines() if "FAILED" in line or "crashed" in line]
        self.test_note.setStyleSheet(f"color: {theme.BAD if bad else theme.OK};")
        self.test_note.setText("Готово, есть ошибки: подробности в отчёте" if bad else "Готово: отчёт записан")
        self.test_note.setToolTip(text)
        fit_window(self)

    # ---------- settings --------------------------------------------------------------------
    def _settings_changed(self, *_):
        for key, cb in self.boxes.items():
            self.settings[key] = cb.isChecked()
        self.settings["hints_report"] = self.settings.get("debug", False)
        try:
            mi.save_settings(self.settings)
            self.saved_note.setText("Сохранено. Подсказки сразу, достижения и отладка после перезапуска игры.")
            fit_window(self)
        except OSError as e:
            self.saved_note.setText(f"Не удалось сохранить: {e}")

    # ---------- install / remove in the background -----------------------------------------
    def _run(self, fn):
        self.log.setStyleSheet("")
        self.log.setText("Работаю…")
        self._lines = []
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
            self._lines.append(job["lines"].pop(0))
            self.log.setText(self._lines[-1])
        if not job["done"]:
            return
        self._poll.stop()
        self._job = None
        self.log.setToolTip("\n".join(self._lines))   # the whole log on hover
        if job["error"]:
            self.log.setStyleSheet(f"color: {theme.BAD};")
            self.log.setText(job["error"])
            self.log.setWordWrap(True)
            fit_window(self)
        else:
            self.log.setText("Готово")
        self._refresh()
        self.installed.emit()

    def _install(self):
        self._run(lambda log: mi.install(log=log))

    def _remove(self):
        self._run(lambda log: mi.uninstall(log=log))
