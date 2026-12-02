"""«Советник»: ask about the current hero, a language model answers from the calculator's numbers (advisor.py)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextBrowser,
                               QVBoxLayout)
from shiboken6 import isValid

from .. import advisor
from ..calc import Rules
from ..model import Build
from . import ornate, theme
from .update import run_in_background


class AdvisorDialog(QDialog):
    def __init__(self, rules: Rules, build: Build, parent=None):
        super().__init__(parent)
        self.rules, self.build = rules, build.copy()   # a snapshot: edits while waiting don't mix in
        self.setWindowTitle(f"Советник: {build.name}")
        self.resize(620, 560)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 12)

        panel = ornate.Panel("Советник")
        p = QVBoxLayout(panel)
        p.setContentsMargins(18, 34, 18, 16)
        p.setSpacing(8)

        presets = QHBoxLayout()
        presets.setSpacing(6)
        self.preset_buttons = []
        for text in advisor.PRESETS:
            b = QPushButton(text)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, t=text: self.ask(t))
            presets.addWidget(b)
            self.preset_buttons.append(b)
        p.addLayout(presets)

        row = QHBoxLayout()
        self.question = QLineEdit()
        self.question.setPlaceholderText("Или свой вопрос о герое")
        self.question.setMaxLength(advisor.MAX_QUESTION)
        self.question.returnPressed.connect(lambda: self.ask(self.question.text()))
        row.addWidget(self.question, 1)
        self.send = QPushButton("Спросить", objectName="primary")
        self.send.setCursor(Qt.PointingHandCursor)
        self.send.clicked.connect(lambda: self.ask(self.question.text()))
        row.addWidget(self.send)
        p.addLayout(row)

        self.answer = QTextBrowser()
        self.answer.setOpenExternalLinks(False)
        self.answer.setStyleSheet(f"QTextBrowser {{ color: {theme.TEXT}; font-size: 11pt; }}")
        self.answer.setPlaceholderText("Ответ появится здесь. Числа советник берёт из расчётов программы.")
        p.addWidget(self.answer, 1)

        note = QLabel("Данные героя и вопрос уходят на сервер DOS2 Builder и в языковую модель "
                      "(Claude от Anthropic или открытую модель Cloudflare). "
                      "Советник может ошибаться: проверяйте его советы в программе.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        p.addWidget(note)
        v.addWidget(panel)

    def _busy(self, on: bool):
        for w in self.preset_buttons + [self.send, self.question]:
            w.setEnabled(not on)

    def ask(self, question: str):
        question = question.strip()
        if not question:
            self.question.setFocus()
            return
        self._busy(True)
        self.answer.setMarkdown(f"**{question}**\n\nДумаю…")
        rules, build = self.rules, self.build

        def done(text, err):
            if not isValid(self):   # the dialog was closed while waiting
                return
            self._busy(False)
            body = text if text else (err or "Не получилось спросить советника.")
            self.answer.setMarkdown(f"**{question}**\n\n{body}")

        run_in_background(lambda: self._ask(rules, build, question), done)

    @staticmethod
    def _ask(rules: Rules, build: Build, question: str) -> str:
        try:
            return advisor.ask(rules, build, question)
        except advisor.AdvisorError as e:
            return str(e)
