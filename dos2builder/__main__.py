import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QProgressDialog

from . import assets_setup
from .gamedata import data_dir


def ensure_assets(app: QApplication) -> None:
    """First start: take icons and the font from the player's own copy of the game."""
    if assets_setup.assets_ready():
        return
    game = assets_setup.find_game()
    if not game:
        QMessageBox.information(
            None, "DOS2 Builder",
            "Иконки и шрифт программа берёт из вашей копии игры, а игру найти не удалось.\n\n"
            "Укажите папку Divinity Original Sin 2. Если пропустить этот шаг, программа "
            "запустится без иконок.")
        folder = QFileDialog.getExistingDirectory(None, "Папка Divinity Original Sin 2")
        game = assets_setup.normalize_game_dir(folder) if folder else None
        if not game:
            return
    dlg = QProgressDialog("Беру иконки из игры", None, 0, 100)
    dlg.setWindowTitle("DOS2 Builder: первый запуск")
    dlg.setWindowModality(Qt.ApplicationModal)
    dlg.setMinimumDuration(0)
    dlg.setMinimumWidth(420)
    dlg.show()

    def progress(msg: str, pct: int):
        dlg.setLabelText(msg)
        dlg.setValue(pct)
        app.processEvents()
    try:
        assets_setup.extract(game, assets_setup.load_skills_json(data_dir()), progress=progress)
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(None, "DOS2 Builder", f"Не получилось взять иконки из игры:\n{e}\n\n"
                                                  "Программа запустится без них.")
    dlg.close()


def app_icon() -> QIcon:
    base = getattr(sys, "_MEIPASS", os.path.join(os.path.dirname(__file__), "..", "build"))
    for name in ("app.png", "app.ico"):
        path = os.path.join(base, name)
        if os.path.exists(path):
            return QIcon(path)
    return QIcon()


INSTANCE_KEY = "DOS2Builder-single-instance"


def main() -> int:
    if sys.platform == "win32":   # own taskbar identity, so Windows shows our icon and not Python's
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("DOS2Builder.App")
        except Exception:  # noqa: BLE001
            pass
    app = QApplication(sys.argv)
    app.setApplicationName("DOS2 Builder")
    app.setWindowIcon(app_icon())
    # one copy only: a second start brings the running window up (and the hotkey stays with it)
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    probe = QLocalSocket()
    probe.connectToServer(INSTANCE_KEY)
    if probe.waitForConnected(300):
        probe.write(b"show")
        probe.waitForBytesWritten(300)
        probe.disconnectFromServer()
        return 0
    QLocalServer.removeServer(INSTANCE_KEY)   # stale name left by a crashed run
    server = QLocalServer()
    server.listen(INSTANCE_KEY)
    ensure_assets(app)
    from .ui import theme
    from .ui.main_window import MainWindow
    theme.apply(app)
    w = MainWindow()
    # the window can be replaced by an update in place (ui/hotswap.py): always ask for the current one
    entry = sys.modules["__main__"]
    entry.DOS2B_WINDOW = w
    server.newConnection.connect(lambda: (server.nextPendingConnection(), entry.DOS2B_WINDOW.bring_up()))
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
