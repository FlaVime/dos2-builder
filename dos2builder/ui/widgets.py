from __future__ import annotations

from PySide6.QtCore import QAbstractAnimation, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from . import anim, icons, theme


class PointRow(QWidget):
    """[icon] name   [-] value [+]   (+N от вещей)"""

    changed = Signal(str, int)   # key, delta

    def __init__(self, key: str, name: str, color: str | None = None, tooltip: str = "", parent=None):
        super().__init__(parent)
        self.key = key
        self._clicked = False
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 1, 4, 1)
        lay.setSpacing(6)
        ic = QLabel()
        ic.setPixmap(icons.stat(key, 26))
        ic.setFixedSize(28, 28)
        self.label = QLabel(name)
        self.label.setMinimumWidth(150)
        if color:
            self.label.setStyleSheet(f"color: {color};")
        if tooltip:
            self.setToolTip(tooltip)
        self.minus = QPushButton("−", objectName="step")
        self.plus = QPushButton("+", objectName="step")
        self.value = QLabel("0")
        self.value.setAlignment(Qt.AlignCenter)
        self.value.setMinimumWidth(30)
        self.extra = QLabel("")
        self.extra.setMinimumWidth(44)
        self.extra.setObjectName("muted")
        self.extra.setToolTip("+N: бонус от надетых предметов. ×2: удвоено Одиноким волком")
        lay.addWidget(ic)
        lay.addWidget(self.label, 1)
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
