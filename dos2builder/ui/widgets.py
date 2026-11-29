from __future__ import annotations

from PySide6.QtCore import QAbstractAnimation, QPoint, QRect, QSize, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLayout, QPushButton, QWidget

from . import anim, icons, theme


class InfoDot(QLabel):
    """A small "?" that shows its text the moment the pointer touches it, no waiting for a tooltip."""

    def __init__(self, text: str, parent=None):
        super().__init__("?", parent)
        self.text_ = text
        self.setFixedSize(16, 16)
        self.setAlignment(Qt.AlignCenter)
        self.setCursor(Qt.WhatsThisCursor)
        self.setStyleSheet(f"QLabel {{ color: {theme.MUTED}; border: 1px solid #4a3820; border-radius: 8px;"
                           f" font-size: 9pt; font-weight: 700; background: transparent; }}"
                           f" QLabel:hover {{ color: {theme.SOURCE}; border-color: {theme.SOURCE}; }}")

    def set_text(self, text: str):
        self.text_ = text

    def enterEvent(self, e):
        from PySide6.QtWidgets import QToolTip
        QToolTip.showText(self.mapToGlobal(self.rect().bottomRight()), self.text_, self)
        super().enterEvent(e)


class PointRow(QWidget):
    """[icon] name   [-] value [+]   (+N от вещей)"""

    changed = Signal(str, int)   # key, delta

    def __init__(self, key: str, name: str, color: str | None = None, tooltip: str = "", parent=None):
        super().__init__(parent)
        self.key = key
        self._clicked = False
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(6)
        ic = QLabel()
        ic.setPixmap(icons.stat(key, 24))
        ic.setFixedSize(26, 26)
        self.label = QLabel(name)
        self.label.setMinimumWidth(130)
        if color:
            self.label.setStyleSheet(f"color: {color};")
        self.info = InfoDot(tooltip) if tooltip else None
        self.minus = QPushButton("−", objectName="step")
        self.plus = QPushButton("+", objectName="step")
        self.value = QLabel("0")
        self.value.setAlignment(Qt.AlignCenter)
        self.value.setMinimumWidth(30)
        self.extra = QLabel("")
        self.extra.setMinimumWidth(36)
        self.extra.setObjectName("muted")
        self.extra.setToolTip("+N: бонус от надетых предметов. ×2: удвоено Одиноким волком")
        lay.addWidget(ic)
        lay.addWidget(self.label)
        if self.info:
            lay.addWidget(self.info)
        lay.addStretch(1)
        lay.addWidget(self.minus)
        lay.addWidget(self.value)
        lay.addWidget(self.plus)
        lay.addWidget(self.extra)
        self.minus.clicked.connect(lambda: self._emit(-1))
        self.plus.clicked.connect(lambda: self._emit(+1))

    def _emit(self, d: int):
        self._clicked = True
        self.changed.emit(self.key, d)

    def mark_clicked(self):
        """Animate the next value change (used when the change came from a hint button)."""
        self._clicked = True

    def set_state(self, shown: int, extra: str, can_plus: bool, can_minus: bool, highlight: bool = False,
                  invested: bool = False):
        rest = theme.GOLD_HI if invested else theme.TEXT
        weight = "font-weight: 700" if invested else "font-weight: 400"
        self.value._glow_base = f"{weight}; color: {rest}"
        running = getattr(self.value, "_glow", None)
        if running is None or running.state() != QAbstractAnimation.Running:
            self.value.setStyleSheet(f"{weight}; color: {rest};")
        changed = self.value.text() != str(shown)
        self.value.setText(str(shown))
        if changed and self._clicked:
            anim.glow(self.value, rest=rest, accent="#fff1c9")
        self._clicked = False
        self.extra.setText(extra)
        self.plus.setEnabled(can_plus)
        self.minus.setEnabled(can_minus)
        self.setStyleSheet("PointRow { background: rgba(209,170,94,0.10); border-radius: 3px; }" if highlight else "")


class FlowLayout(QLayout):
    """Lays widgets out left to right and wraps to the next row when the width runs out."""

    def __init__(self, parent=None, spacing: int = 4):
        super().__init__(parent)
        self._items = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._place(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._place(rect, apply=True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for it in self._items:
            size = size.expandedTo(it.minimumSize())
        return size

    def _place(self, rect, apply: bool) -> int:
        x, y, row_h = rect.x(), rect.y(), 0
        for it in self._items:
            hint = it.sizeHint()
            if x + hint.width() > rect.right() + 1 and row_h:
                x, y, row_h = rect.x(), y + row_h + self._spacing, 0
            if apply:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._spacing
            row_h = max(row_h, hint.height())
        return y + row_h - rect.y()
