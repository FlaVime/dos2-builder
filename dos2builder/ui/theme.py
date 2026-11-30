"""Divinity-like look: dark leather/stone browns, gold trims, parchment text, the game's Quadraat font."""
from __future__ import annotations

import os

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

from .icons import assets_dir

BG = "#0f0c09"
PANEL = "#1e1813"
PANEL_HI = "#2a221a"
BORDER = "#70552f"
BRONZE = "#c9a465"
GOLD = "#d6b26a"
GOLD_HI = "#ecd296"
TEXT = "#ddd1b7"
SOURCE = "#5ccfe6"   # the game's Source blue: unspent points, the active tab, keyboard focus
ACCENT = GOLD
OK = "#8fbf6a"
BAD = "#e0705f"
MUTED = "#8e8371"

SCHOOL_COLORS = {
    "warfare": "#d98c4f", "huntsman": "#9cc25f", "scoundrel": "#a99ad6", "pyrokinetic": "#ec6f45",
    "hydrosophist": "#5aaaf0", "aerotheurge": "#b49cf2", "geomancer": "#c29a58", "necromancer": "#d65a76",
    "summoning": "#e3b34a", "polymorph": "#5fd0c0", "source": "#62d0f0",
}

FONT_FAMILY = "Georgia"


def load_fonts() -> str:
    global FONT_FAMILY
    folder = os.path.join(assets_dir(), "fonts")
    family = None
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            if name.lower().endswith(".ttf"):
                fid = QFontDatabase.addApplicationFont(os.path.join(folder, name))
                fams = QFontDatabase.applicationFontFamilies(fid)
                if fams and not family:
                    family = fams[0]
    FONT_FAMILY = family or "Georgia"
    return FONT_FAMILY


_TICK = ""


def _tick() -> str:
    """A gold tick for checked boxes, drawn once per run (patches carry code only, no pictures).
    A @2x copy beside it keeps it sharp on scaled screens."""
    global _TICK
    if _TICK:
        return _TICK
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QPainter, QPainterPath, QPen, QPixmap
    folder = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "DOS2 Builder", "ui")
    os.makedirs(folder, exist_ok=True)
    for scale, name in ((1, "tick.png"), (2, "tick@2x.png")):
        pm = QPixmap(13 * scale, 13 * scale)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(scale, scale)
        path = QPainterPath(QPointF(2.2, 6.8))
        path.lineTo(5.3, 9.9)
        path.lineTo(10.8, 3.2)
        p.setPen(QPen(QColor(0, 0, 0, 150), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path.translated(0.4, 0.6))
        p.setPen(QPen(QColor(GOLD_HI), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        p.end()
        pm.save(os.path.join(folder, name))
    _TICK = os.path.join(folder, "tick.png").replace("\\", "/")
    return _TICK


def qss() -> str:
    bevel = "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3d3022, stop:0.08 #34291d, stop:1 #1c150f)"
    return f"""
QWidget {{ color: {TEXT}; font-family: "{FONT_FAMILY}"; font-size: 12pt; }}
QMainWindow, QDialog {{ background: #0f0b08; }}
QGroupBox {{ background: transparent; border: none; margin-top: 12px; padding: 22px 8px 8px 8px; }}
QGroupBox::title {{ color: transparent; }}
QPushButton {{ background: {bevel}; border: 1px solid #0a0705; border-top-color: #8c6d40; border-bottom-color: #050302;
              border-left-color: #5a4426; border-right-color: #3a2b18; border-radius: 2px; padding: 5px 14px;
              color: {GOLD_HI}; }}
QPushButton:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #54412b, stop:1 #261d14);
                    border-top-color: {GOLD_HI}; color: #fff4d8; }}
QPushButton:pressed {{ background: #18120c; border-top-color: #050302; border-bottom-color: #8c6d40; padding-top: 6px;
                      padding-bottom: 4px; }}
QPushButton:focus {{ outline: none; border-color: {SOURCE}; }}
QPushButton:disabled {{ color: #5a4f3d; background: #17120d; border-color: #2a2117; }}
QPushButton#step {{ min-width: 22px; max-width: 22px; min-height: 22px; max-height: 22px; padding: 0; font-weight: 700;
                    font-size: 12pt; border-radius: 11px; }}
QPushButton#primary {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #7a5a2a, stop:0.1 #64491f,
                      stop:1 #33240f); border-top-color: {GOLD_HI}; border-left-color: #a07a3e; color: #fff2cf; }}
QPushButton#primary:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #957035, stop:1 #3e2c12); }}
QLineEdit, QSpinBox, QComboBox, QTextEdit, QPlainTextEdit {{ background: #0c0907; border: 1px solid #3c2e1c;
              border-top-color: #050302; border-radius: 1px; padding: 3px 6px; selection-background-color: #6b5126; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QTextEdit:focus, QPlainTextEdit:focus {{ border-color: {BORDER};
              border-bottom-color: {GOLD}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox QAbstractItemView {{ background: #16110c; border: 1px solid {BORDER}; selection-background-color: #4a3a20; }}
QMenu {{ background: #16110c; border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 12px; border: 1px solid transparent; }}
QMenu::item:selected {{ background: #3a2c1a; border-color: #6b522e; color: #fff3d6; }}
QMenu::separator {{ height: 1px; background: #3c2e1c; margin: 4px 6px; }}
QTabBar::tab {{ background: #1c1712; color: {MUTED}; padding: 8px 22px; border: 1px solid {BORDER};
               border-bottom: none; margin-right: 3px; font-size: 12pt; }}
QTabBar::tab:selected {{ background: #2c2318; color: {GOLD_HI}; border-color: {GOLD}; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; top: -1px; background: rgba(20,16,12,0.6); }}
QLabel#big {{ font-size: 20pt; font-weight: 700; color: {GOLD_HI}; }}
QLabel#title {{ font-size: 16pt; font-weight: 700; color: {GOLD_HI}; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#bad {{ color: {BAD}; }}
QTextBrowser#plain, QScrollArea#plain {{ background: transparent; border: none; }}
QTreeWidget, QListWidget, QTextBrowser, QScrollArea {{ background: rgba(12,9,7,0.75); border: 1px solid #3c2e1c; }}
QTreeWidget::item {{ padding: 3px; }}
QTreeWidget::item:selected, QListWidget::item:selected {{ background: #4a3a20; color: #fff3d6; }}
QHeaderView::section {{ background: #221a12; color: {GOLD}; border: none; border-right: 1px solid {BORDER}; padding: 4px; }}
QFrame#card {{ background: rgba(28,22,16,0.9); border: 1px solid #3a2d1c; border-radius: 2px; }}
QFrame#card:hover {{ border-color: {BORDER}; }}
QFrame#card[active="true"] {{ border: 1px solid {GOLD}; background: #2e2417; }}
QFrame#card[locked="true"] {{ background: #130f0b; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7a5d34, stop:1 #4a3820);
                              min-height: 30px; border-radius: 3px; }}
QScrollBar::handle:vertical:hover {{ background: {BORDER}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #5a4426; min-width: 30px; border-radius: 3px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; width: 0;
                                                                                      background: none; }}
QCheckBox {{ spacing: 7px; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {BORDER}; border-top-color: #050302;
                       background: #0c0907; }}
QCheckBox::indicator:hover {{ border-color: {GOLD}; }}
QCheckBox::indicator:checked {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4a3820, stop:1 #241a10);
                               border-color: {GOLD}; image: url({_tick()}); }}
QCheckBox::indicator:checked:disabled {{ border-color: {BORDER}; }}
QSlider::groove:horizontal {{ height: 4px; background: #2a2016; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {GOLD}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; margin: -6px 0; border-radius: 7px; background: {GOLD_HI};
    border: 1px solid #5a4526; }}
QToolTip {{ background: #15100c; color: {TEXT}; border: 1px solid {BORDER}; border-top-color: {GOLD}; padding: 6px; }}
QStatusBar {{ color: {MUTED}; background: transparent; }}
QStatusBar::item {{ border: none; }}
"""


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")
    load_fonts()
    p = QPalette()
    for role, color in ((QPalette.Window, BG), (QPalette.WindowText, TEXT), (QPalette.Base, "#120e0a"),
                        (QPalette.AlternateBase, "#1a1510"), (QPalette.Text, TEXT), (QPalette.Button, PANEL_HI),
                        (QPalette.ButtonText, GOLD_HI), (QPalette.Highlight, "#6b5126"),
                        (QPalette.HighlightedText, "#ffffff"), (QPalette.ToolTipBase, "#241c14"),
                        (QPalette.ToolTipText, TEXT), (QPalette.PlaceholderText, MUTED)):
        p.setColor(role, QColor(color))
    p.setColor(QPalette.Disabled, QPalette.Text, QColor("#5e533f"))
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#5e533f"))
    app.setPalette(p)
    app.setFont(QFont(FONT_FAMILY, 12))
    app.setStyleSheet(qss())
