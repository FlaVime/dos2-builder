"""Memory slots drawn like the game's: jigsaw pieces in rows of ten. A skill that costs two or three slots is
one piece across that many cells (seams show the cells); free slots are empty pieces."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from ..gamedata import SCHOOLS
from . import icons, theme

COLS = 10
CELL = 27
GAP = 5          # room for the knobs between pieces
KNOB = 3.8       # knob radius


def pack(skills: list[dict], total: int) -> list[tuple[int, int, dict | None]]:
    """(row, col, skill or None for a free slot). Bigger skills go first so rows fill without holes;
    each skill stays in one row, as a piece cannot break."""
    order = {s: i for i, s in enumerate(SCHOOLS)}
    items = sorted(skills, key=lambda s: (-s["memory"], order.get(s["school"], 99), s["name_ru"]))
    rows: list[int] = []          # used cells per row
    out = []
    for sk in items:
        n = min(sk["memory"], COLS)
        r = next((i for i, used in enumerate(rows) if used + n <= COLS), None)
        if r is None:
            rows.append(0)
            r = len(rows) - 1
        out.append((r, rows[r], sk))
        rows[r] += n
    free = max(0, total - sum(s["memory"] for s in skills))
    r = 0
    while free:
        if r == len(rows):
            rows.append(0)
        while rows[r] < COLS and free:
            out.append((r, rows[r], None))
            rows[r] += 1
            free -= 1
        r += 1
    return out


def piece_path(x: float, y: float, n: int, first_col: bool, last_col: bool) -> QPainterPath:
    """Rounded piece n cells wide with a knob on the right and a socket on the left (none at the row edges)."""
    w = CELL * n + GAP * (n - 1)
    body = QPainterPath()
    body.addRoundedRect(QRectF(x, y, w, CELL), 5, 5)
    cy = y + CELL / 2
    if not last_col:
        knob = QPainterPath()
        knob.addEllipse(QPointF(x + w + KNOB * 0.55, cy), KNOB, KNOB)
        body = body.united(knob)
    if not first_col:
        sock = QPainterPath()
        sock.addEllipse(QPointF(x - GAP + KNOB * 0.55, cy), KNOB + 0.8, KNOB + 0.8)
        body = body.subtracted(sock)
    return body


class MemoryGrid(QWidget):
    removed = Signal(str)   # skill id clicked

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.cells: list[tuple[int, int, dict | None]] = []
        self.total = 0
        self.hits: list[tuple[QPainterPath, dict]] = []
        self._pix: dict[str, object] = {}

    def set_data(self, skills: list[dict], total: int):
        self.total = total
        self.cells = pack(skills, total)
        self._pix = {sk["id"]: icons.skill(sk["icon"], CELL) for _r, _c, sk in self.cells if sk}
        self.updateGeometry()
        self.setFixedHeight(self.sizeHint().height())
        self.update()

    def sizeHint(self):
        rows = max((r for r, _c, _s in self.cells), default=-1) + 1
        return QSize(COLS * (CELL + GAP), max(1, rows) * (CELL + GAP) + 2)

    def _xy(self, r: int, c: int) -> tuple[float, float]:
        return 2 + c * (CELL + GAP), 1 + r * (CELL + GAP)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        self.hits = []
        used = 0
        # slots beyond the hero's memory are red: count in reading order
        reading = sorted(self.cells, key=lambda t: (t[0], t[1]))
        over_ids = set()
        for _r, _c, sk in reading:
            if sk:
                used += sk["memory"]
                if used > self.total:
                    over_ids.add(sk["id"])
        for r, c, sk in self.cells:
            n = sk["memory"] if sk else 1
            x, y = self._xy(r, c)
            path = piece_path(x, y, n, c == 0, c + n >= COLS)
            if not sk:
                p.setBrush(QColor(20, 16, 12))
                p.setPen(QPen(QColor(110, 87, 52, 160), 1, Qt.DashLine))
                p.drawPath(path)
                continue
            color = QColor(theme.BAD if sk["id"] in over_ids else theme.SCHOOL_COLORS.get(sk["school"], theme.GOLD))
            fill = QColor(color)
            fill.setAlpha(40)
            p.setBrush(QColor(26, 20, 15))
            p.setPen(Qt.NoPen)
            p.drawPath(path)
            p.setBrush(fill)
            p.drawPath(path)
            # icon in the first cell, the school emblem faded in the others
            p.save()
            p.setClipPath(path)
            pm = self._pix.get(sk["id"])
            if pm is not None and not pm.isNull():
                p.drawPixmap(QRectF(x + 2, y + 2, CELL - 4, CELL - 4), pm, QRectF(pm.rect()))
            emblem = icons.stat(sk["school"], CELL)
            for i in range(1, n):
                cx = x + i * (CELL + GAP)
                if not emblem.isNull():
                    p.setOpacity(0.28)
                    p.drawPixmap(QRectF(cx + 6, y + 6, CELL - 12, CELL - 12), emblem, QRectF(emblem.rect()))
                    p.setOpacity(1.0)
                # seam between the cells of one piece: a small jigsaw line
                seam = QPainterPath()
                sx = cx - GAP / 2
                seam.moveTo(sx, y + 4)
                seam.lineTo(sx, y + CELL / 2 - KNOB)
                seam.arcTo(QRectF(sx - KNOB, y + CELL / 2 - KNOB, KNOB * 2, KNOB * 2), 90, -180)
                seam.lineTo(sx, y + CELL - 4)
                p.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 140), 1, Qt.DotLine))
                p.setBrush(Qt.NoBrush)
                p.drawPath(seam)
            p.restore()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(color, 1.6))
            p.drawPath(path)
            self.hits.append((path, sk))
        p.end()

    def _at(self, pos) -> dict | None:
        pt = QPointF(pos)
        return next((sk for path, sk in self.hits if path.contains(pt)), None)

    def mouseMoveEvent(self, e):
        sk = self._at(e.position())
        self.setCursor(Qt.PointingHandCursor if sk else Qt.ArrowCursor)
        if sk:
            cost = f" · ячеек памяти: {sk['memory']}" if sk["memory"] > 1 else ""
            QToolTip.showText(e.globalPosition().toPoint(), f"{sk['name_ru']}{cost}\nНажмите, чтобы убрать", self)
        else:
            free = self.total - sum(s["memory"] for _r, _c, s in self.cells if s)
            QToolTip.showText(e.globalPosition().toPoint(),
                              f"Свободная ячейка памяти ({free})" if free > 0 else "", self)

    def mousePressEvent(self, e):
        sk = self._at(e.position())
        if sk and e.button() == Qt.LeftButton:
            self.removed.emit(sk["id"])
