"""«Советник»: ask about the current hero, a language model answers from the calculator's numbers (advisor.py).

The answer streams in as the model writes it. Under it: which model answered and 👍 / 👎, which the server
keeps with the question to compare models and improve the advisor.
"""
from __future__ import annotations

import random
import threading

from PySide6.QtCore import QObject, QPointF, QRectF, QSettings, Qt, Signal, Slot
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextBrowser,
                               QVBoxLayout)
from shiboken6 import isValid

from .. import advisor
from ..calc import Rules
from ..model import Build
from . import ornate, theme
from .emblems import Switch, VoteMedal
from .squirrel import SquirrelKnight

INK = "#3b2712"          # as on the update herald's scroll
KNIGHT = 104
VOTE_ASK = "Оцени ответ Белки:"

# the two modes: «Торопыга» answers at once, «Мудрец» thinks first (slower, often sharper).
# What the knight says when you switch, and while she works on the answer.
QUICK_QUIPS = [
    "Ладно, без раздумий. Спрашивай.",
    "Отвечаю с ходу. Если что, я не виновата.",
    "Мозги на привале. Работаю на рефлексах.",
    "Быстро так быстро. Орех в зубы, погнали.",
]
WISE_QUIPS = [
    "Хорошо, подумаю как следует. Дай минутку.",
    "Включаю голову. Будет дольше.",
    "Сейчас подумаю. Не торопи белку.",
    "Ушла думать. Вернусь с ответом.",
]
QUICK_WAIT = "*Бегу…*"
WISE_WAIT = "*Думаю…*"
GREETING = ("Я Белка‑рыцарь. Спроси меня о герое: почему мало урона, куда вложить очки, что не так в билде. "
            "Числа беру из расчётов программы.")


class _Speech(QFrame):
    """The knight's words: a sheet of parchment with a tail pointing left, at the knight."""
    TAIL = 14

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(self.TAIL + 14, 12, 14, 12)
        self.text = QTextBrowser()
        self.text.setOpenExternalLinks(False)
        self.text.setFrameShape(QFrame.NoFrame)
        self.text.setStyleSheet(f"QTextBrowser {{ background: transparent; color: {INK}; font-size: 11.5pt; }}")
        self.text.viewport().setAutoFillBackground(False)
        lay.addWidget(self.text)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h, t = self.width(), self.height(), self.TAIL
        sheet = QRectF(t, 2, w - t - 2, h - 5)
        path = QPainterPath()
        path.addRoundedRect(sheet, 6, 6)
        tail = QPainterPath(QPointF(t + 1, KNIGHT * 0.42 - 9))   # level with the knight's face
        tail.lineTo(QPointF(1, KNIGHT * 0.42 + 2))
        tail.lineTo(QPointF(t + 1, KNIGHT * 0.42 + 9))
        tail.closeSubpath()
        path = path.united(tail)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 80))
        p.drawPath(path.translated(1.2, 2))   # shadow
        g = QLinearGradient(0, sheet.top(), 0, sheet.bottom())
        g.setColorAt(0, QColor(236, 220, 178))
        g.setColorAt(0.6, QColor(224, 203, 154))
        g.setColorAt(1, QColor(204, 176, 120))
        p.setBrush(g)
        p.setPen(QPen(QColor(120, 88, 48), 1.2))
        p.drawPath(path)
        p.setPen(QPen(QColor(150, 112, 62, 120), 1))   # an inner ruled border, like a letter
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(sheet.adjusted(5, 5, -5, -5), 3, 3)
        p.end()


class _Stream(QObject):
    """Lives in the UI thread; its bound slots make the worker thread's emits queued calls (see ui/update.py),
    so the callbacks always run in the UI thread."""
    text = Signal(str)
    done = Signal(object, str)

    def __init__(self, on_text, on_done):
        super().__init__()
        self.on_text, self.on_done = on_text, on_done
        self.text.connect(self._text)
        self.done.connect(self._done)
        _pending.add(self)   # keep it alive until the thread answers

    @Slot(str)
    def _text(self, text):
        self.on_text(text)

    @Slot(object, str)
    def _done(self, value, err):
        _pending.discard(self)
        self.on_done(value, err)

    def run(self, fn):
        """fn(emit_text) in a thread; its result or error goes to on_done."""
        def work():
            try:
                self.done.emit(fn(self.text.emit), "")
            except advisor.AdvisorError as e:
                self.done.emit(None, str(e))
            except Exception as e:  # noqa: BLE001  the thread must always answer
                self.done.emit(None, str(e) or type(e).__name__)
        threading.Thread(target=work, daemon=True).start()


_pending: set[_Stream] = set()


def _refresh_icon(size: int = 18) -> QIcon:
    """A gold circular arrow: «другие вопросы»."""
    pm = QPixmap(size * 2, size * 2)   # drawn at 2x, crisp on high-DPI screens
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#ecd296"), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    r = QRectF(3, 3, size - 6, size - 6)
    p.drawArc(r, 60 * 16, 280 * 16)
    tip = QPointF(r.center().x() + r.width() / 2 * 0.5, r.top() + r.height() / 2 * 0.134)   # the arc's start
    head = QPainterPath(tip + QPointF(-4.5, -1.5))
    head.lineTo(tip)
    head.lineTo(tip + QPointF(-1.0, 4.5))
    p.drawPath(head)
    p.end()
    return QIcon(pm)


def _model_name(model: str) -> str:
    """@cf/google/gemma-4-26b-a4b-it -> gemma-4-26b-a4b-it"""
    return model.rsplit("/", 1)[-1] if model else ""


class AdvisorDialog(QDialog):
    def __init__(self, rules: Rules, build: Build, parent=None):
        super().__init__(parent)
        self.rules, self.build = rules, build.copy()   # a snapshot: edits while waiting don't mix in
        self.answer_id = ""
        self.settings = QSettings("DOS2 Builder", "DOS2 Builder")   # remembers the mode, as hud.py does
        self.setWindowTitle(f"Советник: {build.name}")
        self.resize(700, 600)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 12)

        panel = ornate.Panel("Советник")
        p = QVBoxLayout(panel)
        p.setContentsMargins(18, 34, 18, 16)
        p.setSpacing(8)

        # three questions from the pool, the ones this hero's numbers call for first; ↻ deals new ones
        presets = QHBoxLayout()
        presets.setSpacing(6)
        self.preset_buttons = []
        for _ in range(3):
            b = QPushButton()
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, btn=b: self.ask(btn.text()))
            presets.addWidget(b, 1)
            self.preset_buttons.append(b)
        self.shuffle = QPushButton()
        self.shuffle.setIcon(_refresh_icon())   # the app font has no ↻
        self.shuffle.setFixedWidth(36)
        self.shuffle.setCursor(Qt.PointingHandCursor)
        self.shuffle.setToolTip("Другие вопросы")
        self.shuffle.clicked.connect(self._deal)
        presets.addWidget(self.shuffle)
        p.addLayout(presets)
        self._deal()

        row = QHBoxLayout()
        self.question = QLineEdit()
        self.question.setPlaceholderText("Или спроси Белку‑рыцаря о своём")
        self.question.setMaxLength(advisor.MAX_QUESTION)
        self.question.setClearButtonEnabled(True)
        self.question.returnPressed.connect(lambda: self.ask(self.question.text()))
        row.addWidget(self.question, 1)
        self.send = QPushButton("Спросить", objectName="primary")
        self.send.setCursor(Qt.PointingHandCursor)
        self.send.clicked.connect(lambda: self.ask(self.question.text()))
        row.addWidget(self.send)
        self.clear = QPushButton("Очистить")
        self.clear.setCursor(Qt.PointingHandCursor)
        self.clear.setToolTip("Стереть вопрос и ответ")
        self.clear.clicked.connect(self.reset)
        row.addWidget(self.clear)
        p.addLayout(row)

        mode = QHBoxLayout()
        mode.setSpacing(8)
        mode.addStretch()
        self.quick_lbl = QLabel("Торопыга")
        self.wise_lbl = QLabel("Мудрец")
        self.mode = Switch()
        self.mode.setToolTip("Торопыга отвечает сразу. Мудрец сначала думает: дольше, зато вдумчивее.")
        self.mode.setChecked(bool(self.settings.value("advisor/wise", False, type=bool)))
        self.mode.toggled.connect(self._mode_changed)
        for lbl, wise in ((self.quick_lbl, False), (self.wise_lbl, True)):
            lbl.setCursor(Qt.PointingHandCursor)
            lbl.mousePressEvent = lambda _e, w=wise: self.mode.setChecked(w) if self.mode.isChecked() != w \
                else None
        mode.addWidget(self.quick_lbl)
        mode.addWidget(self.mode)
        mode.addWidget(self.wise_lbl)
        p.addLayout(mode)
        self._paint_mode()

        talk = QHBoxLayout()
        talk.setSpacing(4)
        knight_col = QVBoxLayout()
        self.knight = SquirrelKnight(KNIGHT, 3400, herald=True)
        self.knight.setToolTip("Белка‑рыцарь")
        knight_col.addWidget(self.knight)
        knight_col.addStretch()
        talk.addLayout(knight_col)
        self.speech = _Speech()
        self.answer = self.speech.text
        self.answer.setMarkdown(GREETING)
        talk.addWidget(self.speech, 1)
        p.addLayout(talk, 1)

        foot = QHBoxLayout()
        self.model_lbl = QLabel()
        self.model_lbl.setObjectName("muted")
        foot.addWidget(self.model_lbl, 1)
        self.vote_lbl = QLabel(VOTE_ASK)
        self.vote_lbl.setObjectName("muted")
        foot.addWidget(self.vote_lbl)
        self.up = VoteMedal(True)
        self.down = VoteMedal(False)
        for btn, good in ((self.up, True), (self.down, False)):
            btn.clicked.connect(lambda _=False, g=good: self.rate(g))
            foot.addWidget(btn)
        p.addLayout(foot)
        self._show_votes(False)

        note = QLabel("Белка учится на твоих оценках: ставь их честно. "
                      "Вопрос и данные героя уходят на наш сервер и в ИИ‑модель.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        p.addWidget(note)
        v.addWidget(panel)

    # ---- asking ----------------------------------------------------------------------------------
    def _busy(self, on: bool):
        for w in self.preset_buttons + [self.shuffle, self.send, self.clear, self.question, self.mode]:
            w.setEnabled(not on)

    def _paint_mode(self):
        """The chosen mode's caption in gold, the other one muted."""
        wise = self.mode.isChecked()
        for lbl, on in ((self.quick_lbl, not wise), (self.wise_lbl, wise)):
            lbl.setStyleSheet(f"color: {theme.GOLD_HI if on else theme.MUTED}; font-weight: {700 if on else 400};")

    def _mode_changed(self, wise: bool):
        self.settings.setValue("advisor/wise", wise)
        self._paint_mode()
        self.answer_id = ""
        self.model_lbl.setText("")
        self._show_votes(False)
        self.answer.setMarkdown(random.choice(WISE_QUIPS if wise else QUICK_QUIPS))
        self.knight.anim.setCurrentTime(0)   # a hop: she heard you

    def _deal(self):
        for b, q in zip(self.preset_buttons, advisor.suggestions(self.rules, self.build, len(self.preset_buttons))):
            b.setText(q)

    def reset(self):
        """Back to the greeting: no question, no answer, no votes."""
        self.question.clear()
        self.answer_id = ""
        self.model_lbl.setText("")
        self._show_votes(False)
        self.answer.setMarkdown(GREETING)
        self.question.setFocus()

    def _show_votes(self, on: bool):
        for w in (self.vote_lbl, self.up, self.down):
            w.setVisible(on)
        self.up.setEnabled(on)
        self.down.setEnabled(on)
        self.up.set_chosen(False)
        self.down.set_chosen(False)
        self.vote_lbl.setText(VOTE_ASK)

    def ask(self, question: str):
        question = question.strip()
        if not question:
            self.question.setFocus()
            return
        self._busy(True)
        self._show_votes(False)
        self.answer_id = ""
        self.model_lbl.setText("")
        head = f"**{question}**\n\n"
        if advisor.is_easter_question(question):   # the hidden question: she knows this one by heart
            self._busy(False)
            self.answer.setMarkdown(head + advisor.EASTER_ANSWER)
            return
        wise = self.mode.isChecked()
        self.answer.setMarkdown(head + (WISE_WAIT if wise else QUICK_WAIT))
        self.knight.anim.setDuration(900)   # quick hops while she thinks
        rules, build = self.rules, self.build

        def on_text(text):
            if isValid(self):
                self.answer.setMarkdown(head + text)

        _Stream(on_text, lambda ans, err: self._done(head, ans, err)).run(
            lambda emit: advisor.ask(rules, build, question, on_text=emit, thinking=wise))

    def _done(self, head: str, ans, err: str):
        if not isValid(self):   # the dialog was closed while waiting
            return
        self._busy(False)
        self.knight.anim.setDuration(3400)
        if ans is None:
            self.answer.setMarkdown(head + (err or "Не получилось спросить советника."))
            return
        self.answer.setMarkdown(head + ans.text)
        self.answer_id = ans.id
        name = _model_name(ans.model)
        mode = " · мудрец" if ans.thinking else " · торопыга"
        self.model_lbl.setText(f"Белке подсказывает {name}{mode}" + (" · из кэша" if ans.cached else "")
                               if name else "")
        self._show_votes(bool(ans.id))

    # ---- 👍 / 👎 ----------------------------------------------------------------------------------
    def rate(self, good: bool):
        answer_id = self.answer_id
        self.up.setEnabled(False)
        self.down.setEnabled(False)
        (self.up if good else self.down).set_chosen(True)
        self.vote_lbl.setText("Отправляю…")
        def done(_value, err):
            if isValid(self) and self.answer_id == answer_id:
                self.vote_lbl.setText(err or "Спасибо! Белка запомнит.")

        _Stream(lambda _t: None, done).run(lambda _emit: advisor.vote(answer_id, good))
