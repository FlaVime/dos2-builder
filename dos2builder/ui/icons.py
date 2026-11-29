"""Icons extracted from the game by tools/extract_assets.py (data/assets). Missing files -> empty icon."""
from __future__ import annotations

import os
from functools import lru_cache

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap

from ..gamedata import data_dir

ABILITY_KEYS = {
    "warfare": "Ability_Warfare", "huntsman": "Ability_Huntsman", "scoundrel": "Ability_Scoundrel",
    "pyrokinetic": "Ability_Pyrokinetic", "hydrosophist": "Ability_Hydrosophist",
    "aerotheurge": "Ability_Aerotheurge", "geomancer": "Ability_Geomancer", "necromancer": "Ability_Necromancy",
    "summoning": "Ability_Summoning", "polymorph": "Ability_Polymorph", "single_handed": "Ability_SingleHanded",
    "two_handed": "Ability_TwoHanded", "ranged": "Ability_Ranged", "dual_wielding": "Ability_DualWielding",
    "leadership": "Ability_Leadership", "perseverance": "Ability_Perseverance", "retribution": "Ability_PainReflection",
    "bartering": "Ability_Bartering", "lucky_charm": "Ability_LuckyCharm", "persuasion": "Ability_Persuasion",
    "loremaster": "Ability_Loremaster", "telekinesis": "Ability_Telekinesis", "sneaking": "Ability_Sneaking",
    "thievery": "Ability_Thievery",
    "strength": "Attribute_Strength", "finesse": "Attribute_Finesse", "intelligence": "Attribute_Intelligence",
    "constitution": "Attribute_Constitution", "memory": "Attribute_Memory", "wits": "Attribute_Wits",
}
TALENT_EXCEPTIONS = {"duck_duck_goose": "Talent_AvoidOpportunists", "the_pawn": "Talent_The_Pawn",
                     "what_a_rush": "Talent_WhatARush"}
RACE_KEYS = {"human": "Tag_Human_inv", "elf": "Tag_Elf_inv", "dwarf": "Tag_Dwarf_inv", "lizard": "Tag_Lizard_inv",
             "undead": "Tag_Undead_inv"}


def assets_dir() -> str:
    from ..assets_setup import assets_dir as _d
    return _d()


DPR = 2.0   # draw small icons at twice the density so Windows scaling (125-200%) stays sharp


def asset_path(sub: str, name: str) -> str | None:
    """The exe carries lossless WebP (smaller), data/assets and the first-run extraction keep PNG."""
    base = os.path.join(assets_dir(), sub, name)
    for ext in (".webp", ".png"):
        if os.path.exists(base + ext):
            return base + ext
    return None


@lru_cache(maxsize=2048)
def pixmap(sub: str, name: str, size: int = 0) -> QPixmap:
    path = asset_path(sub, name)
    pm = QPixmap(path) if path else QPixmap()
    if size and not pm.isNull():
        pm = pm.scaled(int(size * DPR), int(size * DPR), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pm.setDevicePixelRatio(DPR)
    return pm


def stat(key: str, size: int = 28) -> QPixmap:
    return pixmap("ui", ABILITY_KEYS.get(key, ""), size)


def talent(tid: str, size: int = 0) -> QPixmap:
    key = TALENT_EXCEPTIONS.get(tid) or "Talent_" + "".join(p.capitalize() for p in tid.split("_"))
    return pixmap("ui", key, size)


def skill(icon_name: str, size: int = 0) -> QPixmap:
    return pixmap("skills", icon_name, size) if icon_name else QPixmap()


def item(kind: str, size: int = 0) -> QPixmap:
    return pixmap("items", kind, size)


def race(r: str, size: int = 0) -> QPixmap:
    return pixmap("ui", RACE_KEYS.get(r, ""), size)


def portrait(key: str, size: int = 0) -> QPixmap:
    if not key:
        return QPixmap()
    from ..assets_setup import portrait_file
    return pixmap("portraits", portrait_file(key)[:-4], size)


def hero(b, size: int = 0) -> QPixmap:
    """Game portrait if known, else the icon of the hero's strongest school, else the race glyph."""
    pm = portrait(getattr(b, "portrait", ""), size)
    if not pm.isNull():
        return pm
    from ..gamedata import SCHOOLS
    top = max(((v, k) for k, v in b.abilities.items() if k in SCHOOLS and v), default=None)
    return stat(top[1], size) if top else race(b.race, size)


def qicon(pm: QPixmap) -> QIcon:
    return QIcon(pm) if not pm.isNull() else QIcon()


def square_crop(pm: QPixmap):
    """Square part of the pixmap to draw into a square cell without stretching. Tall images (portraits,
    316x400) keep the face: centered horizontally, the square starts a little below the top."""
    from PySide6.QtCore import QRectF
    w, h = pm.width(), pm.height()
    if w == h or not w or not h:
        return QRectF(pm.rect())
    if h > w:
        y = min(h - w, h * 0.06)
        return QRectF(0, y, w, w)
    return QRectF((w - h) / 2, 0, h, h)


def framed(pm: QPixmap, size: int, dim: bool = False, active: bool = False) -> QPixmap:
    """Icon in a drawn bronze cell (crisp at any size, unlike the 64px game texture)."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QLinearGradient, QPen

    dpr = 2.0
    out = QPixmap(int(size * dpr), int(size * dpr))
    out.setDevicePixelRatio(dpr)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    r = QRectF(1, 1, size - 2, size - 2)
    g = QLinearGradient(0, 0, 0, size)
    g.setColorAt(0, QColor("#2a2119"))
    g.setColorAt(1, QColor("#120e0a"))
    p.setBrush(g)
    p.setPen(QPen(QColor("#d1aa5e" if active else "#6e5734"), 2 if active else 1.2))
    p.drawRoundedRect(r, 4, 4)
    if not pm.isNull():
        inner = int(size * 0.86)
        off = (size - inner) / 2
        if dim:
            p.setOpacity(0.3)
        p.drawPixmap(QRectF(off, off, inner, inner), pm, square_crop(pm))
    p.end()
    return out
