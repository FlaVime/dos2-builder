"""Item tables for importing equipment from saves: base items, boost entries, deltamods, runes.

Written to data/game/items.json by tools/build_gamedata.py.
"""
from __future__ import annotations

import os
import re

import stats_txt

# fields worth keeping (bonuses the planner understands + what weapon damage needs)
KEEP = {
    "StrengthBoost", "FinesseBoost", "IntelligenceBoost", "ConstitutionBoost", "MemoryBoost", "WitsBoost",
    "WarriorLore", "RangerLore", "RogueLore", "SingleHanded", "TwoHanded", "PainReflection", "Ranged",
    "FireSpecialist", "WaterSpecialist", "AirSpecialist", "EarthSpecialist", "Necromancy", "Summoning", "Polymorph",
    "Leadership", "Perseverance", "DualWielding", "Telekinesis", "Sneaking", "Thievery", "Loremaster", "Barter",
    "Persuasion", "Luck", "CriticalChance", "CriticalDamage", "DamageBoost", "DamageFromBase", "Damage Range",
    "Damage Type", "WeaponType", "IsTwoHanded", "Boosts", "Armor Defense Value", "Magic Armor Value", "Slot",
    "ArmorBoost", "MagicArmorBoost",
}
DELTAMOD = re.compile(r'^new deltamod "([^"]+)"')
BOOST = re.compile(r'^new boost "([^"]+)",(\d+)')


def _clean(fields: dict) -> dict:
    return {k: v for k, v in fields.items() if k in KEEP and v not in ("", "0", "None", "No")}


def deltamods(raw_dir: str) -> dict[str, list]:
    out: dict[str, list] = {}
    with open(os.path.join(raw_dir, "load_order.txt"), encoding="utf-8") as f:
        order = [line.strip() for line in f if line.strip()]
    for pak in order:
        public = os.path.join(raw_dir, pak, "Public")
        if not os.path.isdir(public):
            continue
        for mod in os.listdir(public):
            if not mod.startswith(stats_txt.BASE_MODS):
                continue
            path = os.path.join(public, mod, "Stats", "Generated", "DeltaModifier.txt")
            if not os.path.exists(path):
                continue
            cur = None
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    m = DELTAMOD.match(line)
                    if m:
                        cur = out.setdefault(m.group(1), [])
                        cur.clear()
                        continue
                    m = BOOST.match(line)
                    if m and cur is not None:
                        cur.append([m.group(1), int(m.group(2))])
    return out


def build(raw_dir: str) -> dict:
    items = stats_txt.load(raw_dir, r"^(Weapon|Armor|Shield)\.txt$")
    objects = stats_txt.load(raw_dir, r"^Object\.txt$")
    entries = {k: _clean(v) for k, v in items.items()}
    entries = {k: v for k, v in entries.items() if v}
    runes = {k: {s: v[s] for s in ("RuneEffectWeapon", "RuneEffectUpperbody", "RuneEffectAmulet") if v.get(s)}
             for k, v in objects.items() if v.get("RuneEffectWeapon")}
    return {"entries": entries, "deltamods": deltamods(raw_dir), "runes": runes}
