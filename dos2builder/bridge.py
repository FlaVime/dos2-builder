"""Heroes from the running game, via the DOS2 Builder Bridge mod (mod/, tools/build_mod.py).

The mod (Script Extender Lua, read-only) writes the party to
<Documents>/Larian Studios/Divinity Original Sin 2 Definitive Edition/Osiris Data/DOS2Builder/party.json
every couple of seconds and on level up / equip. Values come straight from the game, so there is no
level guessing as with saves. Items are rebuilt with the same code as the save import.
"""
from __future__ import annotations

import json
import os
from types import SimpleNamespace

from . import save_import as si
from .model import Build
from .paths import documents

PARTY_PATH = os.path.join(documents(), "Larian Studios", "Divinity Original Sin 2 Definitive Edition",
                          "Osiris Data", "DOS2Builder", "party.json")

# Script Extender stats::TalentType names -> planner talent ids (same talents as save_import.TALENT_MAP)
TALENT_NAMES = {
    "AttackOfOpportunity": "opportunist", "ResistDead": "comeback_kid", "ExtraStatPoints": "bigger_and_better",
    "ExtraSkillPoints": "all_skilled_up", "AnimalEmpathy": "pet_pal", "Escapist": "escapist",
    "WhatARush": "what_a_rush", "FaroutDude": "far_out_man", "Leech": "leech",
    "ElementalAffinity": "elemental_affinity", "FiveStarRestaurant": "five_star_diner",
    "ElementalRanger": "elemental_ranger", "LoneWolf": "lone_wolf", "Demon": "demon", "IceKing": "ice_king",
    "WalkItOff": "walk_it_off", "Stench": "stench", "WarriorLoreNaturalHealth": "picture_of_health",
    "RangerLoreArrowRecover": "arrow_recovery", "NoAttackOfOpportunity": "duck_duck_goose",
    "DualWieldingDodging": "parry_master", "Perfectionist": "hothead", "Executioner": "executioner",
    "ViolentMagic": "savage_sortilege", "QuickStep": "the_pawn", "Memory": "mnemonic",
    "LivingArmor": "living_armour", "Torturer": "torturer", "Ambidextrous": "ambidextrous",
    "Unstable": "unstable",
}
RACE_TALENT_NAMES = {"Human_Inventive": "human", "Human_Civil": "human", "Elf_Lore": "elf",
                     "Elf_CorpseEating": "elf", "Dwarf_Sturdy": "dwarf", "Dwarf_Sneaking": "dwarf",
                     "Lizard_Resistance": "lizard", "Lizard_Persuasion": "lizard", "Zombie": "undead"}
# talents that are not picked by the player (race, quests, Source)
SPIDERS_KISS = {"Quest_SpidersKiss_" + k: v for k, v in
                {"Str": si.SPIDERS_KISS[99], "Int": si.SPIDERS_KISS[100], "Per": si.SPIDERS_KISS[101],
                 "Null": si.SPIDERS_KISS[102]}.items()}
NOT_PICKED = set(RACE_TALENT_NAMES) | {"Quest_SpidersKiss_Str", "Quest_SpidersKiss_Int", "Quest_SpidersKiss_Per",
                                       "Quest_SpidersKiss_Null", "Quest_TradeSecrets", "Quest_GhostTree",
                                       "Quest_Rooted", "Sourcerer"}

SLOTS = {"Helmet": "helmet", "Breast": "chest", "Leggings": "legs", "Weapon": "main_hand",
         "Shield": "off_hand", "Ring": "ring1", "Ring2": "ring2", "Belt": "belt", "Boots": "boots",
         "Gloves": "gloves", "Amulet": "amulet"}
ATTRS = ["strength", "finesse", "intelligence", "constitution", "memory", "wits"]
GAME_ATTRS = ["Strength", "Finesse", "Intelligence", "Constitution", "Memory", "Wits"]
ABILITY_ORDER = si.ABILITY_ORDER + ["Runecrafting", "Brewmaster", "Sulfurology"]


def available(path: str = PARTY_PATH) -> bool:
    return os.path.exists(path)


def mtime(path: str = PARTY_PATH) -> float:
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def _item(rules, slot: str, d: dict):
    # named dynamic stats of an item are its runes (the rune's stats id, e.g. LOOT_Rune_Masterwork_Large)
    rune_db = si.items_db()["runes"]
    boosts = list(d.get("boosts") or [])
    named = d.get("namedBoosts") or []
    runes = [b for b in named if b in rune_db]
    boosts += [b for b in named if b not in rune_db and b not in boosts]
    name_ref = d.get("nameRef") if d.get("generated") else None
    if name_ref and not any(name_ref.values()):
        name_ref = None
    it = si.build_item(rules, slot, d.get("statsId") or "", int(d.get("level") or 1),
                       d.get("rarity") or d.get("genRarity") or "Common", boosts, runes, name_ref)
    # the game's own name is English; keep the planner's Russian one unless it has none
    if it and d.get("name") and (not it.name or it.name == d.get("statsId")):
        it.name = d["name"]
    return it


def hero_from_json(h: dict, skill_ids: set[str], rules=None) -> si.ImportedHero:
    b = Build()
    b.name = h.get("name") or "Герой"
    b.level = int((h.get("derived") or {}).get("Level") or 1)
    up = h.get("upgrade") or {}

    attrs = up.get("Attributes") or []
    for key, v in zip(ATTRS, attrs):
        b.attributes[key] = max(0, int(v) - 10)
    for name, v in zip(ABILITY_ORDER, up.get("Abilities") or []):
        if name in si.ABILITY_MAP:
            b.abilities[si.ABILITY_MAP[name]] = int(v)
        elif name in si.CIVIL_MAP:
            b.civil[si.CIVIL_MAP[name]] = int(v)

    talents = h.get("talents") or []
    base = h.get("baseAttributes") or {}
    if base and attrs:
        # the game's base value = points spent + permanent boosts (books, curses) + Spider's Kiss
        extra = {k: int(base.get(g, v)) - int(v) for k, g, v in zip(ATTRS, GAME_ATTRS, attrs)}
        # ...and talent bonuses, which the planner adds on its own (Mnemonic: +3 Memory)
        if "Memory" in talents:
            extra["memory"] = extra.get("memory", 0) - 3
    else:
        extra = {}
        for t in talents:
            for k, v in SPIDERS_KISS.get(t, {}).items():
                extra[k] = extra.get(k, 0) + v
    b.extra_attributes = {k: v for k, v in extra.items() if v}
    race = (h.get("race") or "").lower()
    if race.startswith("undead"):
        b.race = "undead"
    elif race in si.RACE_FIELD:
        b.race = si.RACE_FIELD[race]
    else:
        for t in talents:
            if t in RACE_TALENT_NAMES:
                b.race = RACE_TALENT_NAMES[t]
    b.talents = list(dict.fromkeys(TALENT_NAMES[t] for t in talents if t in TALENT_NAMES))
    unknown = [t for t in talents if t not in TALENT_NAMES and t not in NOT_PICKED]

    cd = SimpleNamespace(attrs={"Race": h.get("race") or "", "Icon": h.get("icon") or "",
                                "OriginName": h.get("origin") or ""})
    b.portrait = si._portrait_key(cd)

    skipped = 0
    for s in h.get("skills") or []:
        if s.get("activated") and s.get("learned") and not s.get("zeroMemory"):
            if s.get("id") in skill_ids:
                b.skills.append(s["id"])
            else:
                skipped += 1

    if rules is not None:
        for game_slot, d in (h.get("equipment") or {}).items():
            slot = SLOTS.get(game_slot)
            if slot and isinstance(d, dict):
                it = _item(rules, slot, d)
                if it:
                    b.equipment[slot] = it
    b.notes = "Загружен из игры (мод DOS2 Builder Bridge)"
    b.game_link = h.get("guid") or ""
    return si.ImportedHero(b, unknown, skipped)


# What the game decides; everything else (name, notes, attack settings) stays the player's.
GAME_FIELDS = ("race", "level", "attributes", "abilities", "civil", "extra_attributes", "talents", "skills",
               "equipment", "portrait")


def _change_note(old: Build, new: Build) -> str:
    parts = []
    if new.level != old.level:
        parts.append(f"уровень {new.level}")
    if (new.attributes, new.abilities, new.civil, new.talents) != (old.attributes, old.abilities, old.civil,
                                                                    old.talents) and new.level == old.level:
        parts.append("очки")
    gear = sum(1 for s in set(new.equipment) | set(old.equipment) if new.equipment.get(s) != old.equipment.get(s))
    if gear:
        parts.append(f"вещи: {gear}")
    if new.skills != old.skills:
        parts.append("навыки")
    return ", ".join(parts) or "обновлено"


def sync(heroes: list[Build], game: list[si.ImportedHero]) -> list[tuple[Build, str]]:
    """Copy the game's state into the linked heroes. Returns (hero, what changed) for each changed one."""
    by_guid = {g.build.game_link: g.build for g in game if g.build.game_link}
    changed = []
    for hero in heroes:
        src = by_guid.get(hero.game_link) if hero.game_link else None
        if src is None:
            continue
        if all(getattr(hero, f) == getattr(src, f) for f in GAME_FIELDS):
            continue
        note = _change_note(hero, src)
        for f in GAME_FIELDS:
            setattr(hero, f, getattr(src, f))
        changed.append((hero, note))
    return changed


def link_by_name(hero: Build, game: list[si.ImportedHero]) -> bool:
    """Link a hero (e.g. imported from a save) to the game character with the same name."""
    for g in game:
        if g.build.name == hero.name and g.build.game_link:
            hero.game_link = g.build.game_link
            return True
    return False


def read_party(path: str = PARTY_PATH, skill_ids: set[str] | None = None, rules=None) -> list[si.ImportedHero]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return [hero_from_json(h, skill_ids or set(), rules) for h in data.get("heroes") or []]


def game_totals(path: str = PARTY_PATH) -> dict[str, dict]:
    """name -> the game's own numbers (attributes with gear, armor, vitality...), for checking our math."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    out = {}
    for h in data.get("heroes") or []:
        out[h.get("name")] = {**{k.lower(): v for k, v in (h.get("attributes") or {}).items()},
                              **(h.get("derived") or {})}
    return out
