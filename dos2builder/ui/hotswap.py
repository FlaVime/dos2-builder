"""Switch the running app to freshly installed code without closing it.

The new code is imported next to the old one (the old window keeps its own modules alive), a new main
window opens in the old one's place with the same hero, tab and position, then the old window closes.
If anything goes wrong the old modules come back and the caller falls back to a restart.

Works only in the exe: run_app.py's _PatchFinder decides where dos2builder.* is imported from.
"""
from __future__ import annotations

import sys
import traceback

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication

PKG = "dos2builder"


def available() -> bool:
    return hasattr(sys.modules.get("__main__"), "_PatchFinder")


def swap(old_window, folder: str, version: str, on_fail) -> None:
    """Replace old_window by a MainWindow built from the code in folder. on_fail(error) if it can't."""
    entry = sys.modules["__main__"]
    state = {"hero": old_window.build.id if old_window.build else None,
             "tab": old_window.tabs.currentIndex(), "geometry": old_window.saveGeometry(),
             "maximized": old_window.isMaximized()}
    old_window._save_now()
    # the global hotkey belongs to one window: let the old one go first (its thread unregisters async)
    old_window.hotkey.stop()
    old_window._game_timer.stop()

    def build_new():
        saved_modules = {n: m for n, m in sys.modules.items() if n == PKG or n.startswith(PKG + ".")}
        saved_path = list(sys.meta_path)
        try:
            for n in saved_modules:
                del sys.modules[n]
            sys.meta_path[:] = [f for f in sys.meta_path if type(f).__name__ != "_PatchFinder"]
            sys.meta_path.insert(0, entry._PatchFinder(folder))
            from dos2builder.ui import theme
            from dos2builder.ui.main_window import MainWindow
            theme.apply(QApplication.instance())
            QApplication.instance().removeEventFilter(old_window)
            new = MainWindow()
            new.setWindowState(Qt.WindowNoState)   # undo _fit_to_content: keep the old window's place
            new.restoreGeometry(state["geometry"])
            if state["hero"]:
                new.select(state["hero"])
            new.tabs.setCurrentIndex(state["tab"])
            new.showMaximized() if state["maximized"] else new.show()
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            for n in [n for n in sys.modules if n == PKG or n.startswith(PKG + ".")]:
                del sys.modules[n]
            sys.modules.update(saved_modules)
            sys.meta_path[:] = saved_path
            QApplication.instance().installEventFilter(old_window)
            old_window._game_timer.start()
            on_fail(f"{type(e).__name__}: {e}")
            return
        entry.DOS2B_WINDOW = new           # the single-instance "show" goes to the new window
        old_window.close()
        old_window.deleteLater()
        if hasattr(new, "announce_updated"):
            new.announce_updated(version)
        else:
            new.notify(f"Обновлено до {version}")
    QTimer.singleShot(300, build_new)
