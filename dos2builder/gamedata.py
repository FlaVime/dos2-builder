"""Loads the JSON produced by tools/build_gamedata.py."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from functools import lru_cache


def data_dir() -> str:
    # next to the code first: sources, or an installed update (updater.py); then the copy in the exe
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "game")
    if os.path.isdir(here):
        return here
    return os.path.join(getattr(sys, "_MEIPASS", ""), "data", "game")


def _load(name: str):
    with open(os.path.join(data_dir(), name), encoding="utf-8") as f:
        return json.load(f)


ATTRIBUTES = ["strength", "finesse", "intelligence", "constitution", "memory", "wits"]
SCHOOLS = ["warfare", "huntsman", "scoundrel", "pyrokinetic", "hydrosophist", "aerotheurge",
           "geomancer", "necromancer", "summoning", "polymorph"]
WEAPON_ABILITIES = ["single_handed", "two_handed", "ranged", "dual_wielding"]
DEFENCE_ABILITIES = ["leadership", "perseverance", "retribution"]
COMBAT_ABILITIES = WEAPON_ABILITIES + DEFENCE_ABILITIES + SCHOOLS
CIVIL = ["bartering", "lucky_charm", "persuasion", "loremaster", "telekinesis", "sneaking", "thievery"]


@dataclass
class GameData:
    skills: list[dict]
    talents: list[dict]
    names: dict
    constants: dict
    skill_by_id: dict = field(default_factory=dict)
    talent_by_id: dict = field(default_factory=dict)

    def __post_init__(self):
        self.skill_by_id = {s["id"]: s for s in self.skills}
        self.talent_by_id = {t["id"]: t for t in self.talents}

    def name(self, key: str) -> str:
        for group in ("attributes", "abilities", "civil"):
            if key in self.names[group]:
                return self.names[group][key]["ru"]
        if key in self.talent_by_id:
            return self.talent_by_id[key]["ru"]
        if key == "source":
            return "Магия Истока"
        if key == "special":
            return "Особые"
        return key

    def damage_name(self, dtype: str) -> str:
        return self.names["damage_types"].get(dtype, {}).get("ru", dtype)

    def skill_name(self, sid: str) -> str:
        """Any skill, including ones only items grant (names kept in items.json)."""
        if sid in self.skill_by_id:
            return self.skill_by_id[sid]["name_ru"]
        return _item_skill_names().get(sid, sid)


@lru_cache(maxsize=1)
def _item_skill_names() -> dict:
    try:
        return _load("items.json").get("skill_names", {})
    except OSError:
        return {}


@lru_cache(maxsize=1)
def load() -> GameData:
    return GameData(_load("skills.json"), _load("talents.json"), _load("names.json"), _load("constants.json"))
