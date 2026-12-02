"""Start the real app window with no game, no icons and an empty profile, click through it, and quit.

    python tests/smoke_app.py <root>

<root> is the folder that holds dos2builder/ and data/game/: the repo, or an unpacked update patch.
Prints "SMOKE OK" and exits 0, or prints what broke and exits 1. Run by tests/test_smoke.py in a child
process, so a crash or a hang can't take pytest down. The caller points LOCALAPPDATA, APPDATA and
USERPROFILE at a temporary folder; heroes go to <that folder>/Documents.
"""
import os
import sys
import traceback

root = os.path.abspath(sys.argv[1])
sys.path.insert(0, root)
os.environ["QT_QPA_PLATFORM"] = "offscreen"

errors: list[str] = []
sys.excepthook = lambda t, v, tb: errors.append("".join(traceback.format_exception(t, v, tb)))


def finish(code: int) -> None:
    # windows are never closed, so no closeEvent writes to the real QSettings
    sys.stdout.flush()
    sys.exit(code)


try:
    import dos2builder
    from dos2builder import assets_setup, paths

    here = os.path.abspath(dos2builder.__file__)
    if not here.startswith(root + os.sep):
        print(f"dos2builder came from {here}, not from {root}")
        finish(1)

    home = os.environ["USERPROFILE"]
    paths._docs = os.path.join(home, "Documents")
    os.makedirs(paths._docs, exist_ok=True)
    assets_setup.assets_dir = lambda: os.path.join(home, "no-assets")   # as on a PC where icons are missing

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from dos2builder import share
    from dos2builder.ui import theme
    from dos2builder.ui.main_window import MainWindow, NewHeroDialog

    app = QApplication(sys.argv)
    theme.apply(app)
    w = MainWindow()
    sys.modules["__main__"].DOS2B_WINDOW = w   # ui/hotswap.py looks for the window here
    w.show()
    app.processEvents()

    hero = NewHeroDialog(w).result_build()
    hero.name = "Smoke"
    w._add_hero(hero, "created")
    for i in range(w.tabs.count()):
        w.tabs.setCurrentIndex(i)
        app.processEvents()

    friend = w._shared_build(share.message(hero))
    if friend is None:
        errors.append("a hero code made by the app did not open in the app")
    else:
        w._add_shared(friend)
    from dos2builder.ui.advisor_dialog import AdvisorDialog
    AdvisorDialog(w.rules, hero, w).show()   # opens without the network; asking is tested in test_advisor
    app.processEvents()
    if len(w.heroes) != 2:
        errors.append(f"expected 2 heroes, the window has {len(w.heroes)}")

    QTimer.singleShot(1500, app.quit)   # let timers and animations run for a moment (updates start at 4 s)
    app.exec()
except Exception:  # noqa: BLE001
    errors.append(traceback.format_exc())

if errors:
    print("\n".join(errors))
    finish(1)
print("SMOKE OK")
finish(0)
