"""Install, update and remove the in-game part: Norbyte's Script Extender and the DOS2 Builder Bridge mod.

One button in the app does everything for a friend:
  * finds the game (Steam libraries, GOG) and checks it is not running;
  * downloads the Script Extender updater (DXGI.dll) from github.com/Norbyte/ositools if it is missing;
  * copies our mod .pak into Documents/Larian Studios/.../Mods;
  * writes the extender's settings (achievements, debug console) and the mod's own settings;
  * turns the mod on in every game profile (modsettings.lsx, backed up first).
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

from . import assets_setup
from .paths import documents

MOD_UUID = "6f3b1c2e-8d4a-4b7e-9a51-2c7d0e9f4b18"
MOD_NAME = "DOS2 Builder Bridge"
MOD_FOLDER = f"DOS2Builder_{MOD_UUID}"
MOD_VERSION = 268435456  # 1.0.0.0, as in meta.lsx
PAK_NAME = "DOS2Builder_Bridge.pak"

GAME_DOCS = os.path.join(documents(), "Larian Studios", "Divinity Original Sin 2 Definitive Edition")
MODS_DIR = os.path.join(GAME_DOCS, "Mods")
PROFILES_DIR = os.path.join(GAME_DOCS, "PlayerProfiles")
MOD_DATA_DIR = os.path.join(GAME_DOCS, "Osiris Data", "DOS2Builder")
SETTINGS_PATH = os.path.join(MOD_DATA_DIR, "settings.json")

UPDATER_URL = "https://github.com/Norbyte/ositools/releases/download/updater_v5/ScriptExtender-Updater-v5.zip"
UPDATER_DLL_SHA256 = "a7602ea8a5b3e8a0c7e1d14179b0e32fd7dfc50da440440d0b2bed8e7f1e176b"

# What the mod does; the app's "Мод для игры" window edits these (the mod reads them on load).
DEFAULT_SETTINGS = {
    "hints_attributes": True,   # attribute tooltips: damage now / with +1, real gain
    "hints_abilities": True,    # combat ability tooltips
    "hints_skills": True,       # skill tooltips: gain of +1 Intelligence / school
    "hints_best": True,         # "best point for damage" line
    "hints_items": True,        # item tooltips: against the worn item (damage, armor, bonuses)
    "apply_from_app": True,     # «Вложить в игре»: the app's plan is spent in the game (the host can refuse)
    "bridge_export": True,      # party.json for the builder (live link)
    "hints_report": False,      # hints_report.txt for checking (developer)
}
EXTENDER_DEFAULTS = {"achievements": True, "debug": False}


class InstallError(Exception):
    pass


# ---------- where things are ---------------------------------------------------------------------
def bundled_pak() -> str:
    """The mod .pak shipped with the app (an installed update, the exe), or the one tools/build_mod.py built."""
    patched = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mod", PAK_NAME)
    if getattr(sys, "frozen", False) and os.path.isfile(patched):
        return patched
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "mod", PAK_NAME)
    return os.path.join(os.path.dirname(__file__), "..", "dist", PAK_NAME)


def game_bin(game: str) -> str:
    return os.path.join(game, "DefEd", "bin")


def game_running() -> bool:
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq EoCApp.exe", "/NH"], capture_output=True,
                             text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except OSError:
        return False
    return "eocapp.exe" in out.lower()


def _md5(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


def profiles() -> list[str]:
    if not os.path.isdir(PROFILES_DIR):
        return []
    return sorted(p for p in os.listdir(PROFILES_DIR) if os.path.isdir(os.path.join(PROFILES_DIR, p)))


# ---------- status -------------------------------------------------------------------------------
def status(game: str | None = None) -> dict:
    game = game or assets_setup.find_game()
    st = {"game": game, "extender": False, "mod": "missing", "profiles": {}, "running": game_running()}
    if game:
        st["extender"] = os.path.isfile(os.path.join(game_bin(game), "DXGI.dll"))
    installed = os.path.join(MODS_DIR, PAK_NAME)
    if os.path.isfile(installed):
        src = bundled_pak()
        st["mod"] = "current" if not os.path.isfile(src) or _md5(src) == _md5(installed) else "outdated"
    for p in profiles():
        st["profiles"][p] = mod_enabled(os.path.join(PROFILES_DIR, p, "modsettings.lsx"))
    return st


# ---------- profile mod list (modsettings.lsx) ---------------------------------------------------
def _node(parent, node_id: str):
    for n in parent.iter("node"):
        if n.get("id") == node_id:
            return n
    return None


def _children(node):
    ch = node.find("children")
    if ch is None:
        ch = ET.SubElement(node, "children")
    return ch


def _attr(node, attr_id: str) -> str | None:
    for a in node.findall("attribute"):
        if a.get("id") == attr_id:
            return a.get("value")
    return None


def mod_enabled(path: str) -> bool:
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return False
    mods = _node(root, "Mods")
    return bool(mods is not None and any(_attr(n, "UUID") == MOD_UUID for n in mods.iter("node")))


def _write_xml(tree, path: str) -> None:
    ET.indent(tree, space="    ")
    body = ET.tostring(tree.getroot(), encoding="unicode")
    with open(path, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8" ?>\n' + body + "\n")


def set_mod_enabled(path: str, on: bool) -> bool:
    """Add our mod to (or remove it from) a profile's mod list, as the game's own Mods menu does.
    The file is backed up once as modsettings.lsx.dos2builder.bak. Returns True when it changed."""
    if not os.path.isfile(path):
        return False
    tree = ET.parse(path)
    root = tree.getroot()
    order, mods = _node(root, "ModOrder"), _node(root, "Mods")
    if order is None or mods is None:
        return False
    if mod_enabled(path) == on:
        return False
    backup = path + ".dos2builder.bak"
    if not os.path.exists(backup):
        shutil.copyfile(path, backup)
    if on:
        m = ET.SubElement(_children(order), "node", id="Module")
        ET.SubElement(m, "attribute", id="UUID", value=MOD_UUID, type="22")
        d = ET.SubElement(_children(mods), "node", id="ModuleShortDesc")
        for aid, val, typ in (("Folder", MOD_FOLDER, "30"), ("MD5", "", "23"), ("Name", MOD_NAME, "22"),
                              ("UUID", MOD_UUID, "22"), ("Version", str(MOD_VERSION), "4")):
            ET.SubElement(d, "attribute", id=aid, value=val, type=typ)
    else:
        for parent in (order, mods):
            ch = parent.find("children")
            if ch is None:
                continue
            for n in list(ch):
                if _attr(n, "UUID") == MOD_UUID:
                    ch.remove(n)
    _write_xml(tree, path)
    return True


# ---------- settings -----------------------------------------------------------------------------
def load_settings() -> dict:
    out = dict(DEFAULT_SETTINGS) | EXTENDER_DEFAULTS
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            out.update(json.load(f))
    except (OSError, ValueError):
        pass
    return out


def save_settings(settings: dict, game: str | None = None) -> None:
    os.makedirs(MOD_DATA_DIR, exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)
    game = game or assets_setup.find_game()
    if game and os.path.isdir(game_bin(game)):
        write_extender_settings(game, settings.get("achievements", True), settings.get("debug", False))


# ---------- self-test of the in-game mod (the mod's server runs it on a loaded game, see BootstrapServer.lua) ----
SELFTEST_PATH = os.path.join(MOD_DATA_DIR, "selftest.txt")


def selftest_start() -> str:
    """Ask the mod to test itself on the next loaded game; returns the run id."""
    import uuid
    run = uuid.uuid4().hex[:8]
    s = load_settings()
    s["selftest"] = run
    save_settings(s)
    return run


def selftest_pending() -> str:
    return str(load_settings().get("selftest") or "")


def selftest_result() -> str | None:
    """The report of the pending run, once the mod wrote it; the request is then cleared."""
    run = selftest_pending()
    if not run:
        return None
    try:
        with open(SELFTEST_PATH, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return None
    if run not in text:
        return None
    s = load_settings()
    s.pop("selftest", None)
    save_settings(s)
    return text


EXTENDER_SETTINGS = "OsirisExtenderSettings.json"  # the name the extender DLL reads (checked in v60)
OLD_SETTINGS = "ScriptExtenderSettings.json"        # written by an earlier version of this app; unused


def write_extender_settings(game: str, achievements: bool, debug: bool) -> None:
    """OsirisExtenderSettings.json next to the game exe; keeps keys we do not manage.
    Logging stays on (files in Documents/.../Extender Logs): with it the extender reports
    "Modded achievements enabled." and errors can be read without asking the player."""
    path = os.path.join(game_bin(game), EXTENDER_SETTINGS)
    data = {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        pass
    data["EnableAchievements"] = bool(achievements)
    data["CreateConsole"] = bool(debug)
    data["EnableLogging"] = True
    data["LogCompile"] = bool(debug)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)
    old = os.path.join(game_bin(game), OLD_SETTINGS)
    if os.path.isfile(old):
        os.remove(old)


# ---------- install / remove ---------------------------------------------------------------------
def _download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "DOS2Builder"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def download_extender(game: str, log=print) -> None:
    # A pinned release with a known DXGI.dll: the game loads this DLL, so a changed file is never installed.
    # Moving to a newer Norbyte updater = new URL + hash here, shipped as an app update.
    log(f"Скачиваю Script Extender: {UPDATER_URL.rsplit('/', 1)[-1]}")
    data = _download(UPDATER_URL)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        name = next((n for n in z.namelist() if n.lower().endswith("dxgi.dll")), None)
        if not name:
            raise InstallError("В архиве Script Extender нет DXGI.dll")
        dll = z.read(name)
    if hashlib.sha256(dll).hexdigest() != UPDATER_DLL_SHA256:
        raise InstallError("Скачанный Script Extender не совпадает с проверенной версией, не ставлю. "
                           "Возможно, автор выпустил новую: дождитесь обновления приложения.")
    with open(os.path.join(game_bin(game), "DXGI.dll"), "wb") as f:
        f.write(dll)


def install(game: str | None = None, log=print) -> None:
    game = game or assets_setup.find_game()
    if not game:
        raise InstallError("Не нашёл игру. Укажите папку игры в настройках ресурсов.")
    if game_running():
        raise InstallError("Закройте игру: пока она запущена, файлы мода заняты.")
    src = bundled_pak()
    if not os.path.isfile(src):
        raise InstallError(f"Нет файла мода {src}. Соберите его: python tools/build_mod.py")
    if not os.path.isfile(os.path.join(game_bin(game), "DXGI.dll")):
        try:
            download_extender(game, log)
        except OSError as e:
            raise InstallError(f"Не удалось скачать Script Extender: {e}") from e
    else:
        log("Script Extender уже установлен")
    os.makedirs(MODS_DIR, exist_ok=True)
    shutil.copyfile(src, os.path.join(MODS_DIR, PAK_NAME))
    log("Мод скопирован в папку Mods")
    save_settings(load_settings(), game)
    log("Настройки записаны")
    on = [p for p in profiles() if set_mod_enabled(os.path.join(PROFILES_DIR, p, "modsettings.lsx"), True)]
    log("Мод включён в профилях: " + (", ".join(on) if on else "уже был включён"))


def pak_state() -> str:
    """"outdated" when the installed mod .pak differs from the one this app version ships, else "none"
    (not installed, nothing shipped, or the same file)."""
    installed = os.path.join(MODS_DIR, PAK_NAME)
    src = bundled_pak()
    if not os.path.isfile(installed) or not os.path.isfile(src):
        return "none"
    return "none" if _md5(src) == _md5(installed) else "outdated"


def refresh_pak() -> str:
    """Put the mod .pak this app version ships in place of the installed one (the player agreed).
    Returns "none" (nothing to do), "updated", or "wait" (game running, the file is busy)."""
    try:
        if pak_state() != "outdated":
            return "none"
        if game_running():
            return "wait"
        shutil.copyfile(bundled_pak(), os.path.join(MODS_DIR, PAK_NAME))
    except OSError:
        return "wait"
    return "updated"


def uninstall(game: str | None = None, remove_extender: bool = False, log=print) -> None:
    game = game or assets_setup.find_game()
    if game_running():
        raise InstallError("Закройте игру: пока она запущена, файлы мода заняты.")
    for p in profiles():
        if set_mod_enabled(os.path.join(PROFILES_DIR, p, "modsettings.lsx"), False):
            log(f"Мод выключен в профиле {p}")
    pak = os.path.join(MODS_DIR, PAK_NAME)
    if os.path.isfile(pak):
        os.remove(pak)
        log("Файл мода удалён")
    if remove_extender and game:
        dll = os.path.join(game_bin(game), "DXGI.dll")
        if os.path.isfile(dll):
            os.remove(dll)
            log("Script Extender удалён")
