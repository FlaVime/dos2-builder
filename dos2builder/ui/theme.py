"""Divinity-like look: dark leather/stone browns, gold trims, parchment text, the game's Quadraat font."""
from __future__ import annotations

import os

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

from .icons import assets_dir

BG = "#0f0c09"
PANEL = "#1e1813"
PANEL_HI = "#2a221a"
BORDER = "#6e5734"
GOLD = "#d1aa5e"
GOLD_HI = "#ecc97f"
TEXT = "#e8dcc2"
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


def qss() -> str:
    return f"""
QWidget {{ color: {TEXT}; font-family: "{FONT_FAMILY}"; font-size: 11pt; }}
QMainWindow, QDialog {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1b1611, stop:1 #100d0a); }}
QGroupBox {{ background: rgba(31,25,20,0.92); border: 1px solid {BORDER}; border-radius: 3px;
            margin-top: 16px; padding: 10px 6px 6px 6px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; color: {GOLD}; font-size: 12pt;
                   font-weight: 700; }}
QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3a2e20, stop:1 #241c14);
              border: 1px solid {BORDER}; border-radius: 3px; padding: 5px 12px; color: {GOLD_HI}; }}
QPushButton:hover {{ border-color: {GOLD}; color: #fff3d6; }}
QPushButton:pressed {{ background: #1a140e; }}
QPushButton:disabled {{ color: #5e533f; border-color: #3a3022; }}
QPushButton#step {{ min-width: 24px; max-width: 24px; min-height: 22px; padding: 0; font-weight: 700;
                    font-size: 12pt; }}
QPushButton#primary {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #6b5126, stop:1 #3d2d14);
                      border-color: {GOLD}; }}
QLineEdit, QSpinBox, QComboBox, QTextEdit, QPlainTextEdit {{ background: #120e0a; border: 1px solid {BORDER};
              border-radius: 2px; padding: 3px 5px; selection-background-color: #6b5126; }}
QComboBox QAbstractItemView {{ background: #1a1510; border: 1px solid {BORDER}; selection-background-color: #4a3a20; }}
QTabBar::tab {{ background: #1c1712; color: {MUTED}; padding: 8px 22px; border: 1px solid {BORDER};
               border-bottom: none; margin-right: 3px; font-size: 12pt; }}
QTabBar::tab:selected {{ background: #2c2318; color: {GOLD_HI}; border-color: {GOLD}; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; top: -1px; background: rgba(20,16,12,0.6); }}
QLabel#big {{ font-size: 20pt; font-weight: 700; color: {GOLD_HI}; }}
QLabel#title {{ font-size: 16pt; font-weight: 700; color: {GOLD_HI}; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#bad {{ color: {BAD}; }}
QTreeWidget, QListWidget, QTextBrowser, QScrollArea {{ background: rgba(18,14,10,0.85); border: 1px solid {BORDER}; }}
QTreeWidget::item {{ padding: 3px; }}
QTreeWidget::item:selected, QListWidget::item:selected {{ background: #4a3a20; color: #fff3d6; }}
QHeaderView::section {{ background: #241c14; color: {GOLD}; border: none; border-right: 1px solid {BORDER};
                       padding: 4px; }}
QListWidget#heroes {{ background: transparent; border: none; }}
QListWidget#heroes::item {{ border: 1px solid #3a2f20; margin: 3px 2px; padding: 6px; background: #1d1813; }}
QListWidget#heroes::item:selected {{ border: 1px solid {GOLD}; background: #3a2d1a; }}
QFrame#card {{ background: #1d1813; border: 1px solid #3a2f20; border-radius: 3px; }}
QFrame#card:hover {{ border-color: {BORDER}; }}
QFrame#card[active="true"] {{ border: 1px solid {GOLD}; background: #33281a; }}
QFrame#card[locked="true"] {{ background: #16120e; }}
QScrollBar:vertical {{ background: #120e0a; width: 12px; }}
QScrollBar::handle:vertical {{ background: #4a3a20; min-height: 30px; border-radius: 3px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {BORDER}; background: #120e0a; }}
QCheckBox::indicator:checked {{ background: {GOLD}; }}
QSlider::groove:horizontal {{ height: 4px; background: #3a2f20; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {GOLD}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; margin: -6px 0; border-radius: 7px; background: {GOLD_HI};
    border: 1px solid #5a4526; }}
QToolTip {{ background: #241c14; color: {TEXT}; border: 1px solid {GOLD}; padding: 5px; }}
QStatusBar {{ color: {MUTED}; }}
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
    app.setFont(QFont(FONT_FAMILY, 11))
    app.setStyleSheet(qss())
