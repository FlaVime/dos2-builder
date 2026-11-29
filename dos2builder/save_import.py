"""Import party members from DOS2 Definitive Edition saves (.lsv) as planner heroes.

Equipment: base item stats + generated boosts (deltamods) + runes, from data/game/items.json.
Item names come from the game's name tables (indices saved with the item), armor from the level formula.
Enum orders come from Norbyte's Script Extender (stats::AbilityType,
stats::TalentType); the rules for recovering the level were checked against real saves.
"""
from __future__ import annotations

import glob
import os
from dataclasses import dataclass, field

import json
import math

from . import effects, lsf
from .gamedata import data_dir
from .lspk import Pak
from .model import Build, Item
from .paths import documents

SAVES_ROOT = os.path.join(documents(), "Larian Studios", "Divinity Original Sin 2 Definitive Edition", "PlayerProfiles")

ABILITY_ORDER = [
    "WarriorLore", "RangerLore", "RogueLore", "SingleHanded", "TwoHanded", "PainReflection", "Ranged", "Shield",
    "Reflexes", "PhysicalArmorMastery", "MagicArmorMastery", "VitalityMastery", "Sourcery", "FireSpecialist",
    "WaterSpecialist", "AirSpecialist", "EarthSpecialist", "Necromancy", "Summoning", "Polymorph", "Telekinesis",
    "Repair", "Sneaking", "Pickpocket", "Thievery", "Loremaster", "Crafting", "Barter", "Charm", "Intimidate",
    "Reason", "Persuasion", "Leadership", "Luck", "DualWielding", "Wand", "Perseverance"]
ABILITY_MAP = {
    "WarriorLore": "warfare", "RangerLore": "huntsman", "RogueLore": "scoundrel", "SingleHanded": "single_handed",
    "TwoHanded": "two_handed", "PainReflection": "retribution", "Ranged": "ranged", "FireSpecialist": "pyrokinetic",
    "WaterSpecialist": "hydrosophist", "AirSpecialist": "aerotheurge", "EarthSpecialist": "geomancer",
    "Necromancy": "necromancer", "Summoning": "summoning", "Polymorph": "polymorph", "Leadership": "leadership",
    "DualWielding": "dual_wielding", "Perseverance": "perseverance",
}
CIVIL_MAP = {"Telekinesis": "telekinesis", "Sneaking": "sneaking", "Thievery": "thievery",
             "Loremaster": "loremaster", "Barter": "bartering", "Persuasion": "persuasion", "Luck": "lucky_charm"}
# stats::TalentType value -> planner talent id. Bit i of the saved mask is TalentType i + 1.
TALENT_MAP = {
    4: "opportunist", 21: "comeback_kid", 26: "bigger_and_better", 27: "all_skilled_up", 42: "pet_pal",
    43: "escapist", 51: "what_a_rush", 52: "far_out_man", 53: "leech", 54: "elemental_affinity",
    55: "five_star_diner", 57: "elemental_ranger", 61: "lone_wolf", 63: "demon", 64: "ice_king",
    67: "walk_it_off", 70: "stench", 73: "picture_of_health", 75: "arrow_recovery", 82: "duck_duck_goose",
    86: "parry_master", 95: "hothead", 96: "executioner", 97: "savage_sortilege", 98: "the_pawn", 103: "mnemonic",
    107: "living_armour", 108: "torturer", 109: "ambidextrous", 110: "unstable",
}
# Spider's Kiss quest talents (stats::TalentType 99-102): engine-hardcoded attribute changes, checked
# against the game through the bridge mod (Str/Int/Null; Per = Wits is assumed).
SPIDERS_KISS = {99: {"strength": 2, "constitution": -2}, 100: {"intelligence": 2, "constitution": -2},
                101: {"wits": 2, "constitution": -2}, 102: {"constitution": -2}}
RACE_TALENTS = {87: "human", 88: "human", 89: "elf", 90: "elf", 91: "dwarf", 92: "dwarf", 93: "lizard",
                94: "lizard", 62: "undead"}


SLOT_MAP = {0: "helmet", 1: "chest", 2: "legs", 3: "main_hand", 4: "off_hand", 5: "ring1", 6: "belt",
            7: "boots", 8: "gloves", 9: "amulet", 10: "ring2"}
SLOT_KIND = {"helmet": "helmet", "chest": "chest", "legs": "legs", "ring1": "ring", "ring2": "ring", "belt": "belt",
             "boots": "boots", "gloves": "gloves", "amulet": "amulet"}
RARITY = {"Common": "common", "Uncommon": "uncommon", "Rare": "rare", "Epic": "epic", "Legendary": "legendary",
          "Divine": "divine", "Unique": "unique"}
WEAPON_KIND = {("Sword", False): "sword_1h", ("Sword", True): "sword_2h", ("Axe", False): "axe_1h",
               ("Axe", True): "axe_2h", ("Club", False): "mace_1h", ("Club", True): "mace_2h", ("Knife", False): "dagger",
               ("Spear", True): "spear", ("Staff", True): "staff", ("Bow", True): "bow", ("Crossbow", True): "crossbow",
               ("Wand", False): "wand"}
BONUS_FIELDS = {
    "StrengthBoost": "strength", "FinesseBoost": "finesse", "IntelligenceBoost": "intelligence",
    "ConstitutionBoost": "constitution", "MemoryBoost": "memory", "WitsBoost": "wits",
    **ABILITY_MAP, **CIVIL_MAP,
}

# secondary stats summed over the item and its boosts; resistances count on armor and shields only
SECONDARY_FIELDS = {
    "VitalityBoost": "vitality_pct", "Initiative": "initiative", "Movement": "movement", "DodgeBoost": "dodge",
    "AccuracyBoost": "accuracy",
}
RESIST_FIELDS = {
    "Fire": "resist_fire", "Water": "resist_water", "Air": "resist_air", "Earth": "resist_earth",
    "Poison": "resist_poison", "Physical": "resist_physical", "Piercing": "resist_piercing",
}

_items_db = None


def items_db() -> dict:
    global _items_db
    if _items_db is None:
        with open(os.path.join(data_dir(), "items.json"), encoding="utf-8") as f:
            _items_db = json.load(f)
    return _items_db


def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def item_name(stats_id: str, base: dict, name_ref: dict | None) -> str:
    """name_ref: LevelGroupIndex, NameGroupIndex, NameIndex, NameCool from the saved item's Stats node.
    Uniques missing from the name tables take their template's name."""
    db = items_db()
    fixed = db.get("template_names", {}).get(stats_id)
    if fixed:
        return fixed
    group = base.get("ItemGroup", "")
    levels = db.get("names", {}).get(group) if group != "EMPTY" else None
    if not levels:
        return ""
    if name_ref is None:   # not generated: only items with a single fixed name (uniques) are certain
        if len(levels) == 1 and len(levels[0]) == 1 and len(levels[0][0]["n"]) == 1:
            return levels[0][0]["n"][0]
        return ""
    try:
        group = levels[name_ref.get("LevelGroupIndex", 0)][name_ref.get("NameGroupIndex", 0)]
    except IndexError:
        return ""
    i = name_ref.get("NameIndex", 0)
    names = group["c"] if name_ref.get("NameCool") and group["c"] else group["n"]
    return names[i] if 0 <= i < len(names) else ""


ATTRIBUTE_FIELDS = {"StrengthBoost": "strength", "FinesseBoost": "finesse", "IntelligenceBoost": "intelligence",
                    "ConstitutionBoost": "constitution", "MemoryBoost": "memory", "WitsBoost": "wits"}
ATTRIBUTE_KEYS = list(ATTRIBUTE_FIELDS.values())


def weapon_damage(rules, base: dict, boosts: list[dict], level: int) -> dict[str, tuple[int, int]]:
    """Damage per type, as the tooltip shows it (Game.Math ComputeBaseWeaponDamage).

    The base range is the level's weapon damage +-(Damage Range / 2)%; the weapon's own damage type takes
    DamageFromBase% of it, each elemental boost adds its DamageFromBase% of that as its own type, and the
    summed DamageBoost% multiplies every type (rounded up). Checked against a save: a level 16 crossbow
    with a water boost and +12% shows 72-77 physical and 11-12 water.
    """
    level_dmg = rules.level_damage(level) / (1 + level * float(rules.c["ExpectedDamageBoostFromWeaponAbilityPerLevel"]))
    half = _num(base.get("Damage Range")) / 200
    lo, hi = round(level_dmg * (1 - half)), round(level_dmg * (1 + half))
    base_frac = _num(base.get("DamageFromBase", 100)) / 100
    raw: dict[str, list[float]] = {}

    def add(dtype: str, a: float, b: float):
        a, b = max(a, 1.0), max(b, 1.0)
        b = max(b, a + 1)
        cur = raw.setdefault(dtype, [0.0, 0.0])
        cur[0] += a
        cur[1] += b

    add(base.get("Damage Type", "Physical"), base_frac * lo, base_frac * hi)
    for b in boosts:
        frac = _num(b.get("DamageFromBase")) / 100
        if frac and b.get("Damage Type", "None") != "None":
            add(b["Damage Type"], base_frac * frac * lo, base_frac * frac * hi)
    boost = 1 + sum(_num(b.get("DamageBoost")) for b in [base] + boosts) / 100
    return {t: (math.ceil(a * boost), math.ceil(b * boost)) for t, (a, b) in raw.items()}


def build_item(rules, slot: str, stats_id: str, level: int, rarity: str, boost_names: list[str],
               runes: list[str], name_ref: dict | None = None) -> Item | None:
    db = items_db()
    base = db["entries"].get(stats_id)
    if base is None:
        return None
    boosts = []
    for name in boost_names:
        for entry, count in db["deltamods"].get(name, [[name, 1]]):
            if entry in db["entries"]:
                boosts += [db["entries"][entry]] * count
    for extra in base.get("Boosts", "").split(";"):
        if extra.strip() in db["entries"]:
            boosts.append(db["entries"][extra.strip()])
    rune_field = "RuneEffectWeapon" if slot in ("main_hand", "off_hand") and "WeaponType" in base else         ("RuneEffectAmulet" if slot in ("amulet", "ring1", "ring2", "belt") else "RuneEffectUpperbody")
    rolled = len(boosts)
    for r in runes:
        e = db["runes"].get(r, {}).get(rune_field)
        if e in db["entries"]:
            boosts.append(db["entries"][e])

    # Each attribute boost gets +floor(level * AttributeBoostGrowth / 10): +1 from level 14 (checked against
    # 40 in-game tooltips: +1 Constitution shows +1 on level 13 items, +2 on level 14-16; uniques too). Runes do not.
    extra = math.floor(level * float(rules.c.get("AttributeBoostGrowth", 0.75)) / 10)
    bonuses: dict[str, int] = {}
    for src in [base] + boosts:
        for field, key in BONUS_FIELDS.items():
            v = int(_num(src.get(field)))
            if v:
                bonuses[key] = bonuses.get(key, 0) + v
    for src in [base] + boosts[:rolled]:
        for field, key in ATTRIBUTE_FIELDS.items():
            if int(_num(src.get(field))) > 0:
                bonuses[key] += extra

    it = Item(kind="", level=level, rarity=RARITY.get(rarity, "common"))
    if "WeaponType" in base:
        two = base.get("IsTwoHanded") == "Yes"
        it.kind = WEAPON_KIND.get((base["WeaponType"], two)) or WEAPON_KIND.get((base["WeaponType"], not two), "sword_1h")
        it.damage_type = base.get("Damage Type", "Physical")
        parts = weapon_damage(rules, base, boosts, level)
        it.min, it.max = parts.pop(it.damage_type, (1, 2))
        it.extra_damage = {k: list(v) for k, v in parts.items()}
        it.crit_chance = int(sum(_num(b.get("CriticalChance")) for b in [base] + boosts))
        crit_dmg = sum(_num(b.get("CriticalDamage")) for b in boosts)
        if crit_dmg:
            bonuses["crit_multiplier"] = int(crit_dmg)
    elif base.get("Slot") == "Shield" or stats_id.startswith("WPN_Shield") or slot == "off_hand":
        it.kind = "shield"
    else:
        it.kind = SLOT_KIND.get(slot, "helmet")
        crit = int(sum(_num(b.get("CriticalChance")) for b in [base] + boosts))
        if crit:
            bonuses["crit_chance"] = crit
    fields = SECONDARY_FIELDS | ({} if it.is_weapon else RESIST_FIELDS)
    for src in [base] + boosts:
        for field, key in fields.items():
            v = int(_num(src.get(field)))
            if v:
                bonuses[key] = bonuses.get(key, 0) + v
    for src in [base] + boosts:
        for sk in filter(None, (x.strip() for x in src.get("Skills", "").split(";"))):
            if sk not in it.skills:
                it.skills.append(sk)
    names = db.get("status_names", {})
    for src in [base] + boosts:
        for line in effects.describe(src.get("ExtraProperties", ""), src.get("Reflection", ""), names, it.is_weapon):
            if line not in it.effects:
                it.effects.append(line)
    if not it.is_weapon:
        parts = [base] + boosts
        it.phys_armor = rules.item_armor(level, [(b.get("Slot", ""), _num(b.get("Armor Defense Value"))) for b in parts],
                                         sum(_num(b.get("ArmorBoost")) for b in parts))
        it.magic_armor = rules.item_armor(level, [(b.get("Slot", ""), _num(b.get("Magic Armor Value"))) for b in parts],
                                          sum(_num(b.get("MagicArmorBoost")) for b in parts))
    it.name = item_name(stats_id, base, name_ref)
    it.bonuses = bonuses
    return it


@dataclass
class SaveInfo:
    path: str
    title: str
    mtime: float


@dataclass
class ImportedHero:
    build: Build
    unknown_talents: list = field(default_factory=list)
    skipped_skills: int = 0


def list_saves(root: str = SAVES_ROOT) -> list[SaveInfo]:
    out = []
    for p in glob.glob(os.path.join(root, "*", "Savegames", "Story", "*", "*.lsv")):
        out.append(SaveInfo(p, os.path.basename(os.path.dirname(p)), os.path.getmtime(p)))
    out.sort(key=lambda s: -s.mtime)
    return out


# Origin heroes keep their English names on the game's server side (the bridge mod) and in saves made with
# the game in English; the game's Russian localization
# (Localization/Russian.pak, same content ids as English.pak) calls them this.
ORIGIN_NAMES_RU = {"Lohse": "Лоусе", "The Red Prince": "Красный Принц", "Fane": "Фейн", "Sebille": "Себилла",
                   "Ifan ben-Mezd": "Ифан бен Мезд", "Beast": "Зверь"}


def ru_name(name: str) -> str:
    return ORIGIN_NAMES_RU.get((name or "").strip(), name)


RACE_FIELD = {"human": "human", "elf": "elf", "dwarf": "dwarf", "lizard": "lizard"}


_portrait_index: dict | None = None


def portrait_index() -> dict[str, str]:
    """atlas key -> file name, written by assets_setup.extract_portraits."""
    global _portrait_index
    if _portrait_index is None:
        from .assets_setup import assets_dir
        path = os.path.join(assets_dir(), "portraits", "index.json")
        try:
            with open(path, encoding="utf-8") as f:
                _portrait_index = json.load(f)
        except OSError:
            _portrait_index = {}
    return _portrait_index


def _portrait_key(cd) -> str:
    """Origin portrait, the portrait picked in character creation, class+race, then race+gender."""
    idx = portrait_index()
    a = cd.attrs if cd else {}
    race = (a.get("Race") or "Human").split("_")[-1]
    icon = a.get("Icon") or ""
    gender = "Female" if "Female" in icon or "_F_" in icon else "Male"
    for k in (f"PlayerPortrait_{a.get('OriginName', '')}", icon):
        if k in idx:
            return k
    if a.get("ClassType"):
        tag = f"Class_{a['ClassType']}_Start"
        for k in idx:
            if tag in k and f"Icon_{race}_{gender}" in k:
                return k
    for k in idx:
        if k.startswith(f"PlayerPortrait_{race}_{gender}"):
            return k
    return ""


def _level(budget_attr: int) -> int:
    # attribute points: 3 at level 1, +2 per level (checked against saves)
    return max(1, min(25, (budget_attr - 3) // 2 + 1))


def read_party(path: str, skill_ids: set[str], rules=None) -> list[ImportedHero]:
    pak = Pak(path)
    nodes = lsf.read(pak.read([e for e in pak.entries if e.name.lower() == "globals.lsf"][0]))
    heroes = []
    n = 0
    by_inventory: dict[int, list] = {}
    for node in nodes:
        if node.name == "Item" and node.attrs.get("Slot", 0) <= 10 and node.attrs.get("Parent"):
            by_inventory.setdefault(node.attrs["Parent"], []).append(node)
    for c in nodes:
        if c.name != "Character" or not c.child("PlayerData"):
            continue
        st, pu = c.child("Stats"), c.child("PlayerUpgrade")
        if not st or not pu or not st.attrs.get("InParty") or not pu.attrs.get("IsCustom"):
            continue
        n += 1
        attrs = [a.attrs.get("Object", 10) for a in pu.all("Attributes")][:6]
        abil = dict(zip(ABILITY_ORDER, (a.attrs.get("Object", 0) for a in pu.all("Abilities"))))
        bits = [t.attrs.get("Object", 0) for t in pu.all("Talents")]
        types = [i + 1 for i in range(32 * len(bits)) if bits[i // 32] >> (i % 32) & 1]

        b = Build()
        cd = c.child("PlayerData").child("PlayerCustomData")
        b.name = ru_name((cd.attrs.get("Name") if cd else "") or f"Герой {n}")
        for t in types:
            if t in RACE_TALENTS:
                b.race = RACE_TALENTS[t]
        race_field = (cd.attrs.get("Race") or "") if cd else ""
        if race_field.startswith("Undead"):
            b.race = "undead"
        elif race_field.lower() in RACE_FIELD:
            b.race = RACE_FIELD[race_field.lower()]
        b.portrait = _portrait_key(cd)
        talents = [TALENT_MAP[t] for t in types if t in TALENT_MAP]
        b.talents = list(dict.fromkeys(talents))
        unknown = [t for t in types if t not in TALENT_MAP and t not in RACE_TALENTS and not (99 <= t <= 105)
                   and t != 113]

        keys = ["strength", "finesse", "intelligence", "constitution", "memory", "wits"]
        for k, v in zip(keys, attrs):
            b.attributes[k] = max(0, v - 10)
        # permanent boosts of the character (books, quest rewards, curses: Lohse has Constitution -2)
        perm = st.child("PermanentBoost")
        perm_attrs = {k: int(perm.attrs.get(k.capitalize(), 0) or 0) for k in keys} if perm else {}
        for t in types:
            for k, v in SPIDERS_KISS.get(t, {}).items():
                perm_attrs[k] = perm_attrs.get(k, 0) + v
        b.extra_attributes = {k: v for k, v in perm_attrs.items() if v}
        for name, v in abil.items():
            if name in ABILITY_MAP:
                b.abilities[ABILITY_MAP[name]] = v
            elif name in CIVIL_MAP:
                b.civil[CIVIL_MAP[name]] = v

        free_attr = pu.attrs.get("AttributePoints", 0)
        budget = sum(b.attributes.values()) + free_attr - b.abilities.get("polymorph", 0)
        budget -= 2 if "bigger_and_better" in b.talents else 0
        b.level = _level(budget)

        skipped = 0
        sm = c.child("SkillManager")
        for sk in (sm.all("Skills") if sm else []):
            sid = sk.attrs.get("MapKey", "")
            if sk.attrs.get("IsActivated") and sk.attrs.get("IsLearned") and not sk.attrs.get("ZeroMemory"):
                if sid in skill_ids:
                    b.skills.append(sid)
                else:
                    skipped += 1
        if rules is not None:
            for node in by_inventory.get(c.attrs.get("Inventory"), []):
                slot = SLOT_MAP.get(node.attrs.get("Slot", 0))  # a missing Slot is 0 (helmet): LSF drops zero values
                stn = node.child("Stats")
                if not slot or not stn:
                    continue
                gen = node.child("Generation")
                ig = gen.child("ItemGeneration") if gen else None
                boosts = [bn.attrs.get("Object", "") for bn in (ig.all("Boost") if ig else [])]
                runes = [r.attrs.get("RuneStatsID") for r in stn.all("RuneSlot") if r.attrs.get("RuneStatsID")]
                name_ref = ({k: int(stn.attrs.get(k, 0) or 0)
                             for k in ("LevelGroupIndex", "NameGroupIndex", "NameIndex", "NameCool")}
                            if node.attrs.get("IsGenerated") else None)
                it = build_item(rules, slot, node.attrs.get("Stats", ""), int(stn.attrs.get("Level", 1) or 1),
                                stn.attrs.get("ItemType", "Common"), boosts, runes, name_ref)
                if it:
                    b.equipment[slot] = it
        b.notes = f"Загружен из сохранения {os.path.basename(os.path.dirname(path))}"
        heroes.append(ImportedHero(b, unknown, skipped))
    return heroes
