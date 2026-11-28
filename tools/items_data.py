"""Item tables for importing equipment from saves: base items, boost entries, deltamods, runes.

Written to data/game/items.json by tools/build_gamedata.py.
"""
from __future__ import annotations

import os
import re
import sys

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
    # secondary stats: resistances (armor only), initiative, movement (cm), dodge, accuracy, vitality %
    "Fire", "Water", "Air", "Earth", "Poison", "Physical", "Piercing", "Initiative", "Movement", "DodgeBoost",
    "AccuracyBoost", "VitalityBoost", "Skills",
    # effects: statuses on hit / while worn, surfaces, damage reflection
    "ExtraProperties", "Reflection",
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


def _lines(raw_dir: str, file_name: str):
    for path in stats_txt.stats_files(raw_dir, re.compile("^" + re.escape(file_name) + "$")):
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                yield line.strip()


def item_names(raw_dir: str, groups: set[str], translate=None) -> dict[str, list]:
    """Generated item names: ItemGroup -> level groups -> name groups -> {"n": names, "c": cool names}.

    A saved item stores LevelGroupIndex, NameGroupIndex, NameIndex and NameCool; they index these lists.
    Later files replace a whole item group / name group.
    """
    visuals: dict[str, list] = {}
    cur = None
    for line in _lines(raw_dir, "ItemProgressionVisuals.txt"):
        m = re.match(r'new itemgroup "([^"]*)"', line)
        if m:
            cur = visuals[m.group(1)] = []
            continue
        if cur is None:
            continue
        if line.startswith("add levelgroup"):
            cur.append([])
        elif cur and (m := re.match(r'add namegroup "([^"]*)"', line)):
            cur[-1].append(m.group(1))

    name_groups: dict[str, dict] = {}
    cur = None
    for line in _lines(raw_dir, "ItemProgressionNames.txt"):
        m = re.match(r'new namegroup "([^"]*)"', line)
        if m:
            cur = name_groups[m.group(1)] = {"n": [], "c": []}
            continue
        m = re.match(r'add (name|namecool) "([^"]*)"', line)
        if m and cur is not None:
            cur["n" if m.group(1) == "name" else "c"].append(m.group(2))

    tr = translate or (lambda s: s)
    out = {}
    for g in sorted(groups):
        if g not in visuals:
            continue
        out[g] = [[{k: [tr(s) for s in v] for k, v in name_groups.get(ng, {"n": [], "c": []}).items()}
                   for ng in level] for level in visuals[g]]
    return out


TEMPLATE_PAKS = re.compile(r"^(Shared|SharedDOS|Origins|Patch\d+)\.pak$", re.I)


def template_names(game_dir: str, stats_ids: set[str]) -> dict[str, str]:
    """Stats id -> English DisplayName from the game's item templates (RootTemplates and level items).

    Some unique items have no entry in the name tables; the game shows their template's name instead.
    """
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from dos2builder import lsf
    from dos2builder.lspk import Pak

    data = os.path.join(game_dir, "DefEd", "Data")
    paks = sorted((n for n in os.listdir(data) if TEMPLATE_PAKS.match(n)),
                  key=lambda n: (0, n) if not n.lower().startswith("patch") else (1, int(re.sub(r"\D", "", n) or 0)))
    out: dict[str, str] = {}
    for name in paks:
        pak = Pak(os.path.join(data, name))
        for e in pak.find(lambda n: n.endswith("_merged.lsf") and ("/Items/" in n or "/RootTemplates/" in n)
                          and not n.startswith(("Mods/GameMaster", "Mods/DOS2_Arena", "Public/DOS2_Arena"))):
            try:
                nodes = lsf.read(pak.read(e))
            except Exception:  # noqa: BLE001 - one odd file must not stop the build
                continue
            for n in nodes:
                sid = n.attrs.get("Stats")
                if n.name == "GameObjects" and sid in stats_ids and n.attrs.get("DisplayName"):
                    out[sid] = n.attrs["DisplayName"]
    return out


def build(raw_dir: str, translate=None, game_dir: str | None = None, by_handle=None) -> dict:
    """translate: English text -> display text (the game's localization), for item names.
    game_dir: the installed game, to read names of uniques that the name tables leave empty."""
    items = stats_txt.load(raw_dir, r"^(Weapon|Armor|Shield)\.txt$")
    objects = stats_txt.load(raw_dir, r"^Object\.txt$")
    entries = {k: _clean(v) for k, v in items.items()}
    for k, v in items.items():
        if v.get("ItemGroup") and k in entries:
            entries[k]["ItemGroup"] = v["ItemGroup"]
    entries = {k: v for k, v in entries.items() if v}
    runes = {k: {s: v[s] for s in ("RuneEffectWeapon", "RuneEffectUpperbody", "RuneEffectAmulet") if v.get(s)}
             for k, v in objects.items() if v.get("RuneEffectWeapon")}
    groups = {v["ItemGroup"] for v in entries.values() if v.get("ItemGroup")}
    names = item_names(raw_dir, groups, translate)
    out = {"entries": entries, "deltamods": deltamods(raw_dir), "runes": runes, "names": names}
    if game_dir:
        tr = translate or (lambda s: s)
        uniques = {k: v.get("ItemGroup") for k, v in items.items() if v.get("Unique") == "1"}
        nameless = {k for k, g in uniques.items() if g in (None, "", "EMPTY") or g not in names}
        found = template_names(game_dir, set(uniques))
        tnames = {}
        for k, en in sorted(found.items()):
            # the template's own localization handle gives exactly the in-game name
            name = (by_handle(getattr(en, "handle", "")) if by_handle else None) or tr(str(en))
            table = [s for lv in names.get(uniques[k] or "", []) for ng in lv for s in ng["n"]]
            # the name table wins unless it is missing or left untranslated while the template is not
            if k in nameless or (table and _cyrillic(name) and name not in table):
                tnames[k] = name
        out["template_names"] = tnames
    return out


def _cyrillic(s: str) -> bool:
    return any("Ѐ" <= ch <= "ӿ" for ch in s)
