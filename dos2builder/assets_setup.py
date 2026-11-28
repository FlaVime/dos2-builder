"""Game icons and font are not shipped with the app: they are cut out of the player's own copy of the game.

Dev checkout: data/assets (filled by tools/extract_assets.py).
Packaged .exe: %LOCALAPPDATA%/DOS2 Builder/assets, filled on first start.
"""
from __future__ import annotations

import io
import json
import os
import re
import sys
import winreg

from .lspk import Pak

GAME_FOLDER = "Divinity Original Sin 2"
ATLASES = ["talentsAndAbilities", "Ability_Skill_Status_Icons", "Icons_DOS2_Skills", "Icons_DOS2_Items",
           "Items_Icons"]
ITEM_ICONS = {
    "helmet": "Item_EQ_Armor_Chainmail_Helmet_A", "chest": "Item_EQ_Armor_Chainmail_UpperBody_B",
    "gloves": None, "legs": "Item_EQ_Armor_Chainmail_Lowerbody_A", "boots": "Item_ARM_Cloth_A_Boots",
    "amulet": "Item_LOOT_Amulet_B_Gold", "ring": "Item_LOOT_Ring_A_Silver_Blue", "belt": "Item_ARM_Leather_Belt_A",
    "sword_1h": "Item_WPN_Common_Sword_1H_A1", "axe_1h": "Item_WPN_Common_Axe_1H_A", "mace_1h": None,
    "dagger": "Item_WPN_Common_Dagger_1H_A", "wand": "Item_WPN_Common_Wand_1H_A",
    "sword_2h": None, "axe_2h": None, "mace_2h": None, "spear": "Item_WPN_Common_Spear_2H_A",
    "staff": "Item_WPN_Common_Staff_2H_A", "bow": None, "crossbow": "Item_WPN_Common_Crossbow_2H_A",
    "shield": "Item_WPN_Common_Shield_1H_A",
}
ITEM_PATTERNS = {
    "gloves": r"_Arms_|Glove|Hands|Gauntlet", "mace_1h": r"Mace_1H|Club_1H|Hammer_1H", "sword_2h": r"Sword_2H",
    "axe_2h": r"Axe_2H", "mace_2h": r"Mace_2H|Hammer_2H|Club_2H", "bow": r"WPN_.*_Bow_2H|WPN_Bow",
}


ENHANCE = True   # tools/ai_upscale.py switches this off to get untouched game crops


def enhance(img):
    """Game icons are 64-100 px. Upscale small ones 3x once with Lanczos + light sharpening:
    much crisper than letting the UI stretch them on the fly (and on 125-150% Windows scaling)."""
    from PIL import Image, ImageFilter
    if not ENHANCE or max(img.size) >= 128:
        return img
    big = img.resize((img.width * 3, img.height * 3), Image.LANCZOS)
    return big.filter(ImageFilter.UnsharpMask(radius=1.6, percent=70, threshold=2))


def enhance_folder(folder: str) -> int:
    from PIL import Image
    n = 0
    for name in os.listdir(folder):
        if name.endswith(".png"):
            path = os.path.join(folder, name)
            img = Image.open(path)
            if max(img.size) < 128:
                enhance(img.convert("RGBA")).save(path)
                n += 1
    return n


def assets_dir() -> str:
    if getattr(sys, "frozen", False):
        bundled = os.path.join(getattr(sys, "_MEIPASS", ""), "assets")
        if os.path.isdir(os.path.join(bundled, "skills")):
            return bundled
        return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "DOS2 Builder", "assets")
    return os.path.join(os.path.dirname(__file__), "..", "data", "assets")


def assets_ready() -> bool:
    d = assets_dir()
    return all(os.path.isdir(os.path.join(d, x)) for x in ("skills", "fonts", "portraits"))


def _is_game(path: str) -> bool:
    return os.path.isfile(os.path.join(path, "DefEd", "Data", "Icons.pak"))


def find_game() -> str | None:
    """Look in every Steam library, then in common GOG places."""
    candidates = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            steam = winreg.QueryValueEx(k, "SteamPath")[0]
        libs = [steam]
        vdf = os.path.join(steam, "steamapps", "libraryfolders.vdf")
        if os.path.exists(vdf):
            with open(vdf, encoding="utf-8", errors="replace") as f:
                libs += re.findall(r'"path"\s+"([^"]+)"', f.read())
        candidates += [os.path.join(lib.replace("\\\\", "\\"), "steamapps", "common", GAME_FOLDER) for lib in libs]
    except OSError:
        pass
    for drive in "CDEFG":
        candidates += [rf"{drive}:\GOG Games\Divinity Original Sin 2 Definitive Edition",
                       rf"{drive}:\Program Files (x86)\GOG Galaxy\Games\Divinity Original Sin 2 Definitive Edition"]
    return next((c for c in candidates if _is_game(c)), None)


def normalize_game_dir(path: str) -> str | None:
    """Accept the game folder or any folder inside it (DefEd, Data)."""
    p = os.path.abspath(path)
    for _ in range(4):
        if _is_game(p):
            return p
        p = os.path.dirname(p)
    return None


def _atlas_uvs(shared: Pak, name: str) -> dict:
    hits = [e for e in shared.entries if e.name.endswith(f"GUI/{name}.lsx")]
    text = shared.read(hits[0]).decode("utf-8", "replace")
    out = {}
    for node in re.findall(r'<node id="IconUV">(.*?)</node>', text, re.S):
        attrs = dict(re.findall(r'id="(\w+)" value="([^"]*)"', node))
        out[attrs["MapKey"]] = tuple(float(attrs[k]) for k in ("U1", "V1", "U2", "V2"))
    return out


def extract(game_dir: str, skills: list[dict], out: str | None = None, progress=None) -> None:
    from PIL import Image

    out = out or assets_dir()
    say = progress or (lambda _msg, _pct: None)
    data = os.path.join(game_dir, "DefEd", "Data")
    say("Открываю архивы игры", 2)
    shared, icons_pak, game_pak = (Pak(os.path.join(data, n)) for n in ("Shared.pak", "Icons.pak", "Game.pak"))

    atlases = {}
    for i, name in enumerate(ATLASES):
        say(f"Читаю атлас иконок {i + 1} из {len(ATLASES)}", 5 + i * 15)
        e = [x for x in icons_pak.entries if x.name.endswith(f"/{name}.dds")][0]
        atlases[name] = (Image.open(io.BytesIO(icons_pak.read(e))).convert("RGBA"), _atlas_uvs(shared, name))

    def cut(key):
        for img, uvs in atlases.values():
            if key in uvs:
                u1, v1, u2, v2 = uvs[key]
                w, h = img.size
                return img.crop((round(u1 * w), round(v1 * h), round(u2 * w), round(v2 * h)))
        return None

    def save(img, sub, name):
        d = os.path.join(out, sub)
        os.makedirs(d, exist_ok=True)
        img.save(os.path.join(d, f"{name}.png"))

    say("Вырезаю иконки навыков", 82)
    for s in skills:
        img = cut(s["icon"]) if s.get("icon") else None
        if img:
            save(enhance(img), "skills", s["icon"])
    _img, uvs = atlases["talentsAndAbilities"]
    for key in uvs:
        if key.startswith(("Ability_", "Attribute_", "Talent_", "Tag_")):
            save(cut(key), "ui", key)
    say("Вырезаю иконки предметов", 90)
    all_keys = [k for _i, u in atlases.values() for k in u]
    for slot, key in ITEM_ICONS.items():
        if not key or key not in all_keys:
            pat = re.compile(ITEM_PATTERNS.get(slot, "^$"), re.I)
            key = next((k for k in all_keys if pat.search(k) and not k.endswith("_VAR")), None)
        if key:
            save(enhance(cut(key)), "items", slot)

    extract_portraits(game_dir, out, say)
    say("Копирую шрифт игры", 99)
    fonts = os.path.join(out, "fonts")
    os.makedirs(fonts, exist_ok=True)
    for e in game_pak.entries:
        if e.name.lower().endswith(".ttf") and "quadraat" in e.name.lower():
            with open(os.path.join(fonts, os.path.basename(e.name)), "wb") as f:
                f.write(game_pak.read(e))
    say("Готово", 100)


PORTRAIT_ATLASES = [
    ("Icons.pak", "Shared.pak", "Portraits_DOS2_MainPL_Icons", None),
    ("Icons.pak", "Shared.pak", "Portraits_MainPL_CP_Icons", None),
    ("Icons.pak", "Shared.pak", "DEBonusPortraits", None),
    ("Origins.pak", "Origins.pak", "Generated_1301db3d-1f54-4e98-9be5-5094030916e4_Icons", r"_Start|ARX_RedPrince"),
]


def portrait_file(key: str) -> str:
    import hashlib
    return hashlib.md5(key.encode("utf-8")).hexdigest()[:16] + ".png"


def extract_portraits(game_dir: str, out: str | None = None, progress=None) -> int:
    """Hero portraits used by the game UI (origin heroes, presets, custom faces)."""
    from PIL import Image

    out = os.path.join(out or assets_dir(), "portraits")
    os.makedirs(out, exist_ok=True)
    data = os.path.join(game_dir, "DefEd", "Data")
    n = 0
    index: dict[str, str] = {}
    for tex_pak, lsx_pak, name, only in PORTRAIT_ATLASES:
        if progress:
            progress(f"Портреты: {name[:30]}", 97)
        tp, lp = Pak(os.path.join(data, tex_pak)), Pak(os.path.join(data, lsx_pak))
        tex = [e for e in tp.entries if e.name.endswith(f"/{name}.dds")]
        if not tex:
            continue
        img = Image.open(io.BytesIO(tp.read(tex[0]))).convert("RGBA")
        w, h = img.size
        for key, (u1, v1, u2, v2) in _atlas_uvs(lp, name).items():
            if only and not re.search(only, key):
                continue
            enhance(img.crop((round(u1 * w), round(v1 * h), round(u2 * w), round(v2 * h)))).save(
                os.path.join(out, portrait_file(key)))
            index[key] = portrait_file(key)
            n += 1
    with open(os.path.join(out, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False)
    return n


def load_skills_json(data_dir: str) -> list[dict]:
    with open(os.path.join(data_dir, "skills.json"), encoding="utf-8") as f:
        return json.load(f)
