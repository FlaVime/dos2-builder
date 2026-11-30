"""Share a hero by a short code (482 917) and add a hero from a friend's code or file."""
from __future__ import annotations

import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QVBoxLayout, QWidget)

from .anim import fit_window
from shiboken6 import isValid

from .. import cloud, share
from ..model import Build
from . import theme


def save_file(parent, build: Build) -> bool:
    """Save the hero as a .dos2hero file."""
    name = "".join(ch for ch in build.name if ch.isalnum() or ch in " -_") or "hero"
    path, _ = QFileDialog.getSaveFileName(parent, "Сохранить героя",
                                          os.path.join(os.path.expanduser("~"), "Desktop", name + share.FILE_EXT),
                                          f"Герой DOS2 (*{share.FILE_EXT})")
    if not path:
        return False
    with open(path, "w", encoding="utf-8") as f:
        f.write(share.encode(build))
    return True


class CodePlate(QWidget):
    """The code on a bronze plate: two groups of three digits in raised gold, a gold stud between them."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.parts: list[str] = []
        self.wait = ""
        self.setMinimumSize(460, 92)

    def set_code(self, code: str):
        self.parts, self.wait = cloud.pretty(code).split(), ""
        self.update()

    def set_wait(self, text: str):
        self.parts, self.wait = [], text
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(4, 4, -4, -4)
        c = 12   # chamfered corners, like the panels
        plate = QPainterPath(QPointF(r.left() + c, r.top()))
        for x, y in ((r.right() - c, r.top()), (r.right(), r.top() + c), (r.right(), r.bottom() - c),
                     (r.right() - c, r.bottom()), (r.left() + c, r.bottom()), (r.left(), r.bottom() - c),
                     (r.left(), r.top() + c)):
            plate.lineTo(x, y)
        plate.closeSubpath()
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QColor(92, 68, 38))
        g.setColorAt(0.45, QColor(58, 42, 24))
        g.setColorAt(1, QColor(30, 22, 13))
        p.fillPath(plate, g)
        p.setPen(QPen(QColor(theme.GOLD), 1.6))
        p.drawPath(plate)
        inner = QRectF(r).adjusted(6, 6, -6, -6)
        p.setPen(QPen(QColor(20, 14, 8), 1))
        p.drawRoundedRect(inner, 3, 3)

        f = QFont(theme.FONT_FAMILY)
        if self.wait:
            f.setPointSizeF(13)
            p.setFont(f)
            p.setPen(QColor(theme.MUTED))
            p.drawText(r, Qt.AlignCenter, self.wait)
            p.end()
            return
        gap = 46
        size = 30.0
        for _ in range(2):   # long words: shrink once to fit
            f.setPointSizeF(size)
            f.setBold(True)
            f.setLetterSpacing(QFont.AbsoluteSpacing, 2)
            p.setFont(f)
            fm = p.fontMetrics()
            widths = [fm.horizontalAdvance(t) for t in self.parts]
            total = sum(widths) + gap * max(0, len(self.parts) - 1)
            if total <= inner.width() - 20:
                break
            size *= (inner.width() - 20) / total
        x = r.center().x() - total / 2
        base = r.center().y() + fm.ascent() / 2 - 3
        for i, (t, w) in enumerate(zip(self.parts, widths)):
            p.setPen(QColor(16, 10, 4))   # the cut's shadow
            p.drawText(QPointF(x + 1, base + 2), t)
            p.setPen(QColor(theme.GOLD_HI))
            p.drawText(QPointF(x, base), t)
            x += w
            if i < len(self.parts) - 1:
                cx, cy, d = x + gap / 2, r.center().y(), 4.5
                stud = QPainterPath(QPointF(cx, cy - d))
                stud.lineTo(cx + d, cy)
                stud.lineTo(cx, cy + d)
                stud.lineTo(cx - d, cy)
                stud.closeSubpath()
                p.fillPath(stud, QColor(theme.GOLD))
                x += gap
        p.end()


class ShareCodeDialog(QDialog):
    """«Поделиться»: the hero goes to the code server, the plate shows its code."""

    def __init__(self, build: Build, parent=None):
        super().__init__(parent)
        self.build = build
        self.code = ""
        self.setWindowTitle(f"Код героя: {build.name}")
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 16)
        v.setSpacing(10)
        head = QLabel(f"«{build.name}», {build.level} уровень")
        head.setStyleSheet(f"color: {theme.GOLD_HI}; font-size: 14pt;")
        v.addWidget(head)
        self.plate = CodePlate()
        self.plate.set_wait("Белка несёт героя на сервер…")
        v.addWidget(self.plate)
        self.note = QLabel("Скажите код другу или отправьте в чат. Друг нажмёт «От друга» и введёт его. "
                           "Код живёт 90 дней.")
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        row = QHBoxLayout()
        self.copy = QPushButton("Скопировать код", objectName="primary")
        self.copy.setEnabled(False)
        self.copy.clicked.connect(self._copy)
        file_btn = QPushButton("Файлом")
        file_btn.setToolTip("Сохранить героя в файл .dos2hero: его можно отправить или перетащить в окно программы")
        file_btn.clicked.connect(lambda: save_file(self, build))
        close = QPushButton("Закрыть")
        close.clicked.connect(self.accept)
        row.addWidget(self.copy)
        row.addWidget(file_btn)
        row.addStretch()
        row.addWidget(close)
        v.addLayout(row)
        from .update import run_in_background
        run_in_background(lambda: cloud.upload(build), self._uploaded)

    def _uploaded(self, code, err):
        if not isValid(self):   # closed before the server answered
            return
        if err:
            self.plate.set_wait("Не вышло получить код")
            self.note.setText(f"{err} Можно отправить длинный код: он скопируется в буфер.")
            self.note.setStyleSheet(f"color: {theme.BAD};")
            self.copy.setText("Скопировать длинный код")
            self.copy.setEnabled(True)
            fit_window(self)
            return
        self.code = code
        self.plate.set_code(code)
        self.copy.setEnabled(True)

    def _copy(self):
        if self.code:
            QApplication.clipboard().setText(cloud.pretty(self.code))
            self.copy.setText("Скопировано")
        else:
            QApplication.clipboard().setText(share.message(self.build))
            self.copy.setText("Длинный код скопирован")


class AddByCodeDialog(QDialog):
    """«От друга»: type the short code (or paste a long one, or open a file)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result_build: Build | None = None
        self.setWindowTitle("Герой от друга")
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 16)
        v.setSpacing(10)
        t = QLabel("Введите код героя из 6 цифр, который назвал друг.")
        t.setWordWrap(True)
        v.addWidget(t)
        self.err = QLabel()
        self.code = QLineEdit()
        self.code.setPlaceholderText("482 917")
        self.code.setMinimumWidth(480)
        self.code.setAlignment(Qt.AlignCenter)
        self.code.setStyleSheet(f"font-size: 24pt; color: {theme.GOLD_HI}; padding: 8px; letter-spacing: 4px;")
        self.code.textChanged.connect(lambda: (self.err.setText(""), fit_window(self)))
        self.code.returnPressed.connect(self._accept)
        clip = QApplication.clipboard().text().strip()   # read once, because the player opened this window
        if cloud.looks_like_code(clip) or share.find(clip):
            self.code.setText(clip)
        v.addWidget(self.code)
        hint = QLabel("Пробелы и дефисы не важны. Длинный код из чата тоже подойдёт.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        v.addWidget(hint)
        self.err.setStyleSheet(f"color: {theme.BAD};")
        self.err.setWordWrap(True)
        v.addWidget(self.err)
        row = QHBoxLayout()
        self.ok = QPushButton("Найти героя", objectName="primary")
        self.ok.clicked.connect(self._accept)
        open_file = QPushButton("Открыть файл")
        open_file.clicked.connect(self._open)
        cancel = QPushButton("Отмена")
        cancel.clicked.connect(self.reject)
        row.addWidget(self.ok)
        row.addWidget(open_file)
        row.addStretch()
        row.addWidget(cancel)
        v.addLayout(row)

    def _open(self):
        path, _ = QFileDialog.getOpenFileName(self, "Открыть героя", os.path.expanduser("~"),
                                              f"Герой DOS2 (*{share.FILE_EXT} *.json)")
        if path:
            with open(path, encoding="utf-8") as f:
                self._finish_text(f.read())

    def _finish_text(self, text: str):
        try:
            self.result_build = share.decode(text)
        except Exception as e:  # noqa: BLE001
            self.err.setText(str(e) if isinstance(e, ValueError) else f"Не удалось прочитать: {e}")
            fit_window(self)
            return
        self.accept()

    def _accept(self):
        text = self.code.text().strip()
        if share.find(text) or text.startswith("{"):
            self._finish_text(text)
            return
        if not cloud.looks_like_code(text):
            self.err.setText("Код из 6 цифр, например: 482 917")
            fit_window(self)
            return
        self.ok.setEnabled(False)
        self.ok.setText("Ищу…")
        from .update import run_in_background
        run_in_background(lambda: cloud.fetch(text), self._fetched)

    def _fetched(self, b, err):
        if not isValid(self):
            return
        self.ok.setEnabled(True)
        self.ok.setText("Найти героя")
        if err:
            self.err.setText(str(err))
            fit_window(self)
            return
        self.result_build = b
        self.accept()
