"""Build data/game/*.json for the app from extracted stats (data/raw) and the game's localization.

Usage:  python tools/build_gamedata.py "D:\\SteamLibrary\\steamapps\\common\\Divinity Original Sin 2"

Run tools/extract_stats.py first. The output JSON is what the app reads; the game is not needed
at runtime.
"""
from __future__ import annotations

import json
import os
import re
import sys

import items_data
import desc_params
import stats_txt
from localization import Translator

ROOT = os.path.join(os.path.dirname(__file__), "..")
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "data", "game")

# Stats internal ability ids -> our ids (same ids used in rules/UI)
ABILITY_IDS = {
    "WarriorLore": "warfare", "RangerLore": "huntsman", "RogueLore": "scoundrel",
    "SingleHanded": "single_handed", "TwoHanded": "two_handed", "Ranged": "ranged",
    "DualWielding": "dual_wielding", "Leadership": "leadership", "Perseverance": "perseverance",
    "PainReflection": "retribution",
    "FireSpecialist": "pyrokinetic", "WaterSpecialist": "hydrosophist", "AirSpecialist": "aerotheurge",
    "EarthSpecialist": "geomancer", "Necromancy": "necromancer", "Summoning": "summoning",
    "Polymorph": "polymorph",
}
SKILL_SCHOOL = {
    "Fire": "pyrokinetic", "Water": "hydrosophist", "Air": "aerotheurge", "Earth": "geomancer",
    "Death": "necromancer", "Summoning": "summoning", "Polymorph": "polymorph",
    "Warrior": "warfare", "Ranger": "huntsman", "Rogue": "scoundrel", "Source": "source",
}
# Names that are not player-learnable even though they carry memorization requirements.
EXCLUDE = re.compile(
    r"Enemy|Quest|Dummy|NPC|Puppet|Arena|Test|Story|_GM|Boss|Statue|Cheat|Monster|Incarnate|Insect|"
    r"Troll|Slug|Plant|Suicide|Voidling|Totem|Undead|Skeleton|Animal|Crab|Ooze|Horrorsleep|"
    r"Molespitter|VoidwokenCharm|_[A-Z]{3}\d\d_", re.I)   # _DEV06_ etc.: skills of armor sets, not of the book
# Player skills whose ids happen to match EXCLUDE.
ALLOW = {"Summon_Incarnate", "Summon_TotemFromSurface", "Shout_NecromancerTotems"}

# English UI names to translate with the game's own localization.
ABILITY_EN = {
    "warfare": "Warfare", "huntsman": "Huntsman", "scoundrel": "Scoundrel",
    "single_handed": "Single-Handed", "two_handed": "Two-Handed", "ranged": "Ranged",
    "dual_wielding": "Dual Wielding", "leadership": "Leadership", "perseverance": "Perseverance",
    "retribution": "Retribution", "pyrokinetic": "Pyrokinetic", "hydrosophist": "Hydrosophist",
    "aerotheurge": "Aerotheurge", "geomancer": "Geomancer", "necromancer": "Necromancer",
    "summoning": "Summoning", "polymorph": "Polymorph",
}
ATTRIBUTE_EN = {
    "strength": "Strength", "finesse": "Finesse", "intelligence": "Intelligence",
    "constitution": "Constitution", "memory": "Memory", "wits": "Wits",
}
CIVIL_EN = {
    "bartering": "Bartering", "lucky_charm": "Lucky Charm", "persuasion": "Persuasion",
    "loremaster": "Loremaster", "telekinesis": "Telekinesis", "sneaking": "Sneaking",
    "thievery": "Thievery",
}
# Base-game talents (dos2.wiki/wiki/Talents, numbers checked against Data.txt where present).
# effects: machine-readable bonuses the calculator understands.
TALENTS = [
    ("lone_wolf", "Lone Wolf", {}, ["glass_cannon"], {"lone_wolf": 1},
     "Удваивает вложенные очки атрибутов и боевых способностей, кроме Превращения. Ещё даёт +2 ОД, "
     "+60% брони и +30% здоровья. С одним спутником работает слабее, с двумя и больше не работает."),
    ("glass_cannon", "Glass Cannon", {}, ["lone_wolf"], {},
     "Каждый ход начинается с полным запасом ОД. Взамен броня перестаёт защищать от эффектов."),
    ("executioner", "Executioner", {"warfare": 1}, ["the_pawn"], {},
     "+2 ОД после убийства (раз в ход)."),
    ("savage_sortilege", "Savage Sortilege", {}, [], {"spell_crit": 1},
     "Заклинания могут критовать с тем же шансом, что и оружие героя."),
    ("elemental_affinity", "Elemental Affinity", {}, [], {},
     "Заклинание стоит на 1 ОД меньше, если стоите на поверхности той же стихии."),
    ("far_out_man", "Far Out Man", {}, [], {}, "+2 м к дальности заклинаний и свитков."),
    ("torturer", "Torturer", {}, [], {},
     "Горение, отравление, кровотечение и похожие эффекты проходят сквозь броню и длятся на ход дольше."),
    ("picture_of_health", "Picture of Health", {}, [], {"vitality_per_warfare": 3},
     "+3% к здоровью за каждое очко Военного дела."),
    ("hothead", "Hothead", {}, [], {"crit_chance": 10},
     "+10% шанс крита и +10% точности при полном здоровье."),
    ("what_a_rush", "What A Rush", {}, [], {}, "+1 ОД макс. и восстановления при здоровье ниже 50%."),
    ("mnemonic", "Mnemonic", {}, [], {"memory": 3}, "+3 к Памяти."),
    ("all_skilled_up", "All Skilled Up", {}, [], {"combat_points": 1, "civil_points": 1},
     "+1 очко боевых и +1 очко гражданских способностей."),
    ("bigger_and_better", "Bigger and Better", {}, [], {"attribute_points": 2}, "+2 очка атрибутов."),
    ("elemental_ranger", "Elemental Ranger", {"huntsman": 1}, [], {},
     "Стрелы наносят доп. стихийный урон по поверхности под целью."),
    ("duck_duck_goose", "Duck Duck Goose", {"huntsman": 1}, [], {}, "Герой уходит от атак при отступлении."),
    ("opportunist", "Opportunist", {}, [], {}, "Бьёт врагов, которые проходят рядом."),
    ("parry_master", "Parry Master", {"dual_wielding": 1}, [], {}, "+10% уклонения с двумя оружиями."),
    ("ambidextrous", "Ambidextrous", {}, [], {}, "Гранаты и свитки на 1 ОД дешевле при свободной второй руке."),
    ("arrow_recovery", "Arrow Recovery", {}, [], {}, "33% шанс вернуть особую стрелу."),
    ("five_star_diner", "Five-Star Diner", {}, [], {}, "Еда и зелья действуют вдвое сильнее."),
    ("the_pawn", "The Pawn", {}, ["executioner"], {}, "1 бесплатное ОД на перемещение в начале хода."),
    ("unstable", "Unstable", {}, [], {}, "Погибая, герой взрывается и ранит всех рядом."),
    ("demon", "Demon", {"pyrokinetic": 1}, ["ice_king"], {}, "+15% к сопротивлению огню, −15% к воде."),
    ("ice_king", "Ice King", {"hydrosophist": 1}, ["demon"], {}, "+15% к сопротивлению воде, −15% к огню."),
    ("living_armour", "Living Armour", {}, [], {}, "35% лечения превращается в магическую броню."),
    ("escapist", "Escapist", {}, [], {}, "Можно сбежать из боя, даже когда враги стоят рядом."),
    ("comeback_kid", "Comeback Kid", {}, [], {}, "Раз за бой герой переживает смертельный удар."),
    ("guerrilla", "Guerrilla", {"sneaking": 1}, [], {"sneak_damage": 40}, "+40% урона из скрытности."),
    ("walk_it_off", "Walk It Off", {}, [], {}, "Все эффекты длятся на 1 ход меньше."),
    ("leech", "Leech", {}, [], {}, "Герой лечится, стоя в луже крови."),
    ("pet_pal", "Pet Pal", {}, [], {}, "Герой понимает животных и может с ними говорить."),
    ("stench", "Stench", {}, [], {}, "Все NPC относятся хуже на 25. Враги ближнего боя реже выбирают героя целью."),
    ("slingshot", "Slingshot", {}, [], {}, "+5 м к дальности гранат."),
]
DAMAGE_RU = {
    "Physical": "Физический", "Fire": "Огонь", "Water": "Вода", "Air": "Воздух", "Earth": "Земля",
    "Poison": "Яд", "Piercing": "Колющий (чистый)", "Shadow": "Тень", "Corrosive": "Едкий",
    "Magic": "Магический", "Chaos": "Хаос (случайная стихия)",
}


def clean(s: str) -> str:
    return " ".join(s.strip().strip("|").split())


def parse_reqs(s: str) -> list[dict]:
    out = []
    for part in s.split(";"):
        part = part.strip()
        if not part:
            continue
        name, _, num = part.partition(" ")
        if name in ABILITY_IDS:
            out.append({"ability": ABILITY_IDS[name], "points": int(num or 1)})
    return out


def num(v: str | None, default=0):
    try:
        f = float(v)
        return int(f) if f.is_integer() else f
    except (TypeError, ValueError):
        return default


def build_skills(tr: Translator) -> list[dict]:
    raw = stats_txt.load(RAW, r"^Skill_.*\.txt$")
    params = desc_params.Resolver(RAW)
    skills = []
    missing_ru = []
    for sid, f in sorted(raw.items()):
        reqs = parse_reqs(f.get("MemorizationRequirements", ""))
        if (EXCLUDE.search(sid) and sid not in ALLOW) or num(f.get("Memory Cost"), 1) == 0:
            continue
        # skills with no school requirement (Bless, skills from books or quests) still take memory;
        # they are kept as "special" so imported heroes count memory right, the book hides them
        special = not reqs
        if special and (num(f.get("Memory Cost"), 0) < 1 or f.get("IsEnemySkill") == "Yes"):
            continue
        en = clean(f.get("DisplayNameRef", ""))
        if not en:
            continue
        ru = tr.by_key(f.get("DisplayName", "")) or tr.ru(en)
        if not ru:
            missing_ru.append(en)
        desc_en = clean(f.get("DescriptionRef", ""))
        desc_ru = tr.by_key(f.get("Description", "")) or tr.ru(desc_en) or desc_en
        skills.append({
            "id": sid,
            "name_en": en,
            "name_ru": ru or en,
            "desc_ru": desc_ru,
            "school": "special" if special else SKILL_SCHOOL.get(f.get("Ability", ""), reqs[0]["ability"]),
            "tier": f.get("Tier", "") if f.get("Tier") not in ("", "None") else "",
            "requirements": reqs,
            "memory": num(f.get("Memory Cost"), 1),
            "ap": num(f.get("ActionPoints")),
            "cooldown": num(f.get("Cooldown")),
            "source": num(f.get("Magic Cost")),
            "damage_type": f.get("DamageType", "") if f.get("DamageType") not in (None, "None") else "",
            "damage_multiplier": num(f.get("Damage Multiplier")),
            "uses_weapon": f.get("UseWeaponDamage") == "Yes",
            "damage_source": f.get("Damage", "") or "BaseLevelDamage",
            "damage_range": num(f.get("Damage Range")),
            "weapon_requirement": f.get("Requirement", "") if f.get("Requirement") not in (None, "None") else "",
            "icon": f.get("Icon", ""),
            "params": params.params(sid),   # values for [1], [2] ... in the description
        })
    if missing_ru:
        print(f"  no Russian name for {len(missing_ru)}: {missing_ru[:10]}")
    return skills


def item_skill_names(tr: Translator, entries: dict) -> dict[str, str]:
    """Skills granted by items (the Skills field of items and boosts) -> Russian name."""
    raw = stats_txt.load(RAW, r"^Skill_.*\.txt$")
    out = {}
    for e in entries.values():
        for sid in filter(None, (x.strip() for x in e.get("Skills", "").split(";"))):
            f = raw.get(sid)
            if f and sid not in out:
                en = clean(f.get("DisplayNameRef", ""))
                out[sid] = tr.by_key(f.get("DisplayName", "")) or tr.ru(en) or en or sid
    return dict(sorted(out.items()))


# engine statuses without a stats entry: their English in-game name
STATUS_EN = {
    "MUTED": "Silenced", "FEAR": "Terrified", "BLIND": "Blinded", "WEB": "Webbed", "KNOCKED_DOWN": "Knocked Down",
    "INFECTIOUS_DISEASED": "Infectious Disease", "DISEASED": "Diseased", "STUNNED": "Stunned", "Stun": "Stunned",
    "SLEEPING": "Sleeping", "PETRIFIED": "Petrified", "FROZEN": "Frozen", "CHILLED": "Chilled",
    "Electrify": "Shocked",
}


def item_status_names(tr: Translator, entries: dict) -> dict[str, str]:
    """Statuses that item effects apply (ExtraProperties) -> Russian name."""
    import re as _re
    raw = stats_txt.load(RAW, r"^Status_.*\.txt$")
    ids = set()
    for e in entries.values():
        for part in filter(None, (x.strip() for x in e.get("ExtraProperties", "").split(";"))):
            if part.startswith("CreateSurface"):
                continue
            ids.add(part.split(":")[-1].split(",")[0].strip())
    out, missing = {}, []
    for sid in sorted(ids):
        f = raw.get(sid, {})
        en = clean(f.get("DisplayNameRef", "")) or STATUS_EN.get(sid) or _re.sub(r"_+", " ", sid).title()
        ru = (tr.by_key(f.get("DisplayName", "")) if f.get("DisplayName") else None) or tr.ru(en)
        if not ru:
            missing.append(sid)
        out[sid] = ru or en
    if missing:
        print(f"  no Russian status name for {len(missing)}: {missing[:12]}")
    return out


# where the most common translation of the English word is not the one the game's UI uses
RU_FIX = {"retribution": "Возмездие"}


def names(tr: Translator, table: dict[str, str]) -> dict[str, dict]:
    return {k: {"en": en, "ru": RU_FIX.get(k) or tr.ru(en) or en} for k, en in table.items()}


def main() -> None:
    game = sys.argv[1]
    os.makedirs(OUT, exist_ok=True)
    print("loading localization ...")
    tr = Translator(game)
    print(f"  english {tr.en_count} strings, russian {tr.ru_count}, stat keys {tr.key_count}")

    skills = build_skills(tr)
    items = items_data.build(RAW, lambda en: tr.ru(en) or en.strip("|"), game, tr.by_handle)
    items["skill_names"] = item_skill_names(tr, items["entries"])
    items["status_names"] = item_status_names(tr, items["entries"])
    consts = stats_txt.load_constants(RAW)
    files = {
        "skills.json": skills,
        "talents.json": [
            {"id": tid, "en": en, "ru": tr.ru(en) or en, "requires": req, "incompatible": inc,
             "effects": eff, "desc_ru": desc}
            for tid, en, req, inc, eff, desc in TALENTS
        ],
        "constants.json": {k: num(v, v) for k, v in sorted(consts.items())},
        "items.json": items,
        "names.json": {
            "abilities": names(tr, ABILITY_EN),
            "attributes": names(tr, ATTRIBUTE_EN),
            "civil": names(tr, CIVIL_EN),
            "damage_types": {k: {"en": k, "ru": v} for k, v in DAMAGE_RU.items()},
        },
    }
    for name, data in files.items():
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=None if name == "items.json" else 1,
                      separators=(",", ":") if name == "items.json" else None)
        print(f"  wrote data/game/{name}")
    print(f"{len(skills)} skills")


if __name__ == "__main__":
    main()
