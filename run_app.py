"""Entry point for PyInstaller (and `python run_app.py`).

This file is frozen into the exe and is never updated, so keep it small and careful. In the exe it loads
the app code from the newest installed patch (%LOCALAPPDATA%/DOS2 Builder/beta/<version>, see
dos2builder/updater.py) when that is newer than the code inside the exe, and falls back to the
built-in code if the patch fails to import or crashed on its previous start.
"""
import importlib.abc
import importlib.machinery
import json
import os
import re
import sys

RUNTIME = 1   # what this exe contains (Python, Qt modules, libraries); patches name the runtime they need

PKG = "dos2builder"


def _ver(text):
    return tuple(int(n) for n in re.findall(r"\d+", text or "")[:3]) or (0,)


class _PatchFinder(importlib.abc.MetaPathFinder):
    """Imports dos2builder.* from the patch folder ahead of the copy frozen into the exe."""

    def __init__(self, root):
        self.root = root

    def find_spec(self, name, path=None, target=None):
        if name == PKG:
            return importlib.machinery.PathFinder.find_spec(name, [self.root])
        if name.startswith(PKG + "."):
            return importlib.machinery.PathFinder.find_spec(name, path)
        return None


def _app_root():
    return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "DOS2 Builder", "beta")


def _bundled_version():
    try:
        with open(os.path.join(sys._MEIPASS, "version.txt"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "0"


def _mark_bad(root, version):
    path = os.path.join(root, "bad.json")
    try:
        with open(path, encoding="utf-8") as f:
            bad = json.load(f)
    except (OSError, ValueError):
        bad = []
    if version not in bad:
        bad.append(version)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(bad, f)
    except OSError:
        pass


def _pick_patch():
    """(folder, version) of the patch to run, or None for the code inside the exe."""
    root = _app_root()
    try:
        with open(os.path.join(root, "current.json"), encoding="utf-8") as f:
            cur = json.load(f)
        version, need = str(cur["version"]), int(cur.get("runtime", 1))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    folder = os.path.join(root, version)
    if need > RUNTIME or _ver(version) <= _ver(_bundled_version()):
        return None
    if not os.path.isfile(os.path.join(folder, PKG, "__main__.py")):
        return None
    try:
        with open(os.path.join(root, "bad.json"), encoding="utf-8") as f:
            if version in json.load(f):
                return None
    except (OSError, ValueError):
        pass
    booting = os.path.join(root, "booting")
    try:
        with open(booting, encoding="utf-8") as f:
            crashed = f.read().strip() == version
    except OSError:
        crashed = False
    if crashed:   # the last start of this patch never reached the main window
        _mark_bad(root, version)
        os.remove(booting)
        return None
    with open(booting, "w", encoding="utf-8") as f:
        f.write(version)
    return folder, version


def _load_main():
    if not getattr(sys, "frozen", False):
        from dos2builder.__main__ import main
        return main
    os.environ["DOS2B_RUNTIME"] = str(RUNTIME)
    patch = None
    try:
        patch = _pick_patch()
    except OSError:
        pass
    if patch:
        finder = _PatchFinder(patch[0])
        sys.meta_path.insert(0, finder)
        try:
            from dos2builder.__main__ import main
            return main
        except Exception:  # noqa: BLE001  the patch is broken: forget it and run the code in the exe
            sys.meta_path.remove(finder)
            for name in [n for n in sys.modules if n == PKG or n.startswith(PKG + ".")]:
                del sys.modules[name]
            _mark_bad(_app_root(), patch[1])
            try:
                os.remove(os.path.join(_app_root(), "booting"))
            except OSError:
                pass
    from dos2builder.__main__ import main
    return main


if __name__ == "__main__":
    sys.exit(_load_main()())
