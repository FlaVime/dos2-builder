"""In-game use: a global hotkey that shows/hides the window, 'stay on top' and window opacity.

The hotkey works while the game has focus. Over the game it needs the game in windowed or
borderless mode: Windows does not draw other windows over exclusive fullscreen.
"""
from __future__ import annotations

import sys
import threading

from PySide6.QtCore import QObject, QSettings, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from . import theme

HOTKEY_TEXT = "Ctrl+Shift+B"
_MOD_CONTROL, _MOD_SHIFT, _MOD_NOREPEAT = 0x2, 0x4, 0x4000
_VK_B = 0x42
_WM_HOTKEY, _WM_QUIT = 0x0312, 0x0012


class GlobalHotkey(QObject):
    """RegisterHotKey on a small thread with its own message loop; `pressed` arrives in the UI thread."""

    pressed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ok = False
        self._tid = 0
        if sys.platform != "win32":
            return
        ready = threading.Event()
        threading.Thread(target=self._loop, args=(ready,), daemon=True).start()
        ready.wait(2)

    def _loop(self, ready: threading.Event):
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        self._tid = kernel32.GetCurrentThreadId()
        self.ok = bool(user32.RegisterHotKey(None, 1, _MOD_CONTROL | _MOD_SHIFT | _MOD_NOREPEAT, _VK_B))
        ready.set()
        if not self.ok:
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == _WM_HOTKEY:
                self.pressed.emit()
        user32.UnregisterHotKey(None, 1)

    def stop(self):
        if self.ok and self._tid:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self._tid, _WM_QUIT, 0, 0)


def set_topmost(hwnd: int, on: bool) -> None:
    import ctypes
    HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
    SWP_NOMOVE, SWP_NOSIZE, SWP_NOACTIVATE = 0x2, 0x1, 0x10
    ctypes.windll.user32.SetWindowPos(hwnd, HWND_TOPMOST if on else HWND_NOTOPMOST, 0, 0, 0, 0,
                                      SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)


def force_foreground(hwnd: int) -> None:
    """Windows lets a background app take the focus only from the foreground thread: attach to it briefly."""
    import ctypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    fg = user32.GetForegroundWindow()
    if fg == hwnd:
        return
    fg_thread = user32.GetWindowThreadProcessId(fg, None)
    me = kernel32.GetCurrentThreadId()
    attached = fg_thread and fg_thread != me and user32.AttachThreadInput(me, fg_thread, True)
    try:
        user32.ShowWindow(hwnd, 9)   # SW_RESTORE
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(me, fg_thread, False)


class OverlayBar(QWidget):
    """Sidebar block: 'over the game' toggle and an opacity slider."""

    def __init__(self, window, hotkey_ok: bool, parent=None):
        super().__init__(parent)
        self.win = window
        self.settings = QSettings("DOS2 Builder", "DOS2 Builder")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(4)
        from .emblems import Switch
        top = QHBoxLayout()
        top.setContentsMargins(2, 0, 2, 0)
        cap = QLabel("Поверх игры")
        cap.setToolTip("Окно будет поверх остальных, в том числе поверх игры.\n"
                       "Игра должна быть в оконном режиме или «окно без рамки».")
        self.pin = Switch()
        self.pin.setToolTip(cap.toolTip())
        self.pin.toggled.connect(self._pin)
        top.addWidget(cap)
        top.addStretch()
        top.addWidget(self.pin)
        lay.addLayout(top)

        self.op_row = QWidget()
        orow = QHBoxLayout(self.op_row)
        orow.setContentsMargins(2, 0, 2, 0)
        cap = QLabel("Прозрачность")
        cap.setObjectName("muted")
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(40, 100)
        self.slider.setToolTip("Насколько окно видно, пока вы в игре. Когда окно в работе, оно непрозрачное.")
        self.slider.valueChanged.connect(self._opacity)
        orow.addWidget(cap)
        orow.addWidget(self.slider, 1)
        lay.addWidget(self.op_row)

        mini = QHBoxLayout()
        mini.setContentsMargins(2, 0, 2, 0)
        cap = QLabel("Мини-панель")
        cap.setToolTip("Узкая полоска поверх игры: свободные очки, лучшее вложение, урон.\n"
                       "Перетаскивается мышью, двойной клик открывает программу.")
        self.mini = Switch()
        self.mini.setToolTip(cap.toolTip())
        self.mini.toggled.connect(self._mini)
        mini.addWidget(cap)
        mini.addStretch()
        mini.addWidget(self.mini)
        lay.addLayout(mini)

        hint = QLabel(f"{HOTKEY_TEXT}: показать окно" if hotkey_ok else f"{HOTKEY_TEXT} занята")
        hint.setToolTip("Показать или спрятать окно из игры" if hotkey_ok else
                        "Эту клавишу уже заняла другая программа (или вторая копия этой)")
        hint.setObjectName("muted")
        hint.setStyleSheet("padding-left: 2px; font-size: 10pt;")
        lay.addWidget(hint)

        on = self.settings.value("on_top", False, type=bool)
        self.slider.setValue(self.settings.value("opacity", 100, type=int))
        self.pin.setChecked(on)
        self._pin(on)
        self.mini.setChecked(self.settings.value("hud_on", False, type=bool))

    def _mini(self, on: bool):
        self.win.hud.set_on(on)

    def showEvent(self, e):   # the hero is known only once the window is up
        super().showEvent(e)
        if self.mini.isChecked() and not self.win.hud.isVisible():
            self.win.hud.set_on(True)

    def _pin(self, on: bool):
        self.settings.setValue("on_top", on)
        self.op_row.setVisible(on)
        self.win.set_overlay_opacity(self.slider.value() / 100)
        self.win.set_on_top(on)

    def _opacity(self, v: int):
        self.settings.setValue("opacity", v)
        self.win.set_overlay_opacity(v / 100)
