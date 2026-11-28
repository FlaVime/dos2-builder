"""Read party members from DOS2 saves and print their point budgets, to check the planner's rules.

Usage:  python tools/inspect_saves.py [saves folder]
"""
from __future__ import annotations

import glob
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dos2builder import lsf  # noqa: E402
from dos2builder.lspk import Pak  # noqa: E402

DEFAULT = os.path.expanduser(r"~\Documents\Larian Studios\Divinity Original Sin 2 Definitive Edition\PlayerProfiles")

# Script Extender: stats::AbilityType
ABILITY = ["WarriorLore", "RangerLore", "RogueLore", "SingleHanded", "TwoHanded", "PainReflection", "Ranged", "Shield",
           "Reflexes", "PhysicalArmorMastery", "MagicArmorMastery", "VitalityMastery", "Sourcery", "FireSpecialist",
           "WaterSpecialist", "AirSpecialist", "EarthSpecialist", "Necromancy", "Summoning", "Polymorph",
           "Telekinesis", "Repair", "Sneaking", "Pickpocket", "Thievery", "Loremaster", "Crafting", "Barter", "Charm",
           "Intimidate", "Reason", "Persuasion", "Leadership", "Luck", "DualWielding", "Wand", "Perseverance",
           "Runecrafting", "Brewmaster", "Sulfurology"]
CIVIL = {"Telekinesis", "Sneaking", "Thievery", "Loremaster", "Barter", "Persuasion", "Luck"}
COMBAT = {"WarriorLore", "RangerLore", "RogueLore", "SingleHanded", "TwoHanded", "PainReflection", "Ranged",
          "FireSpecialist", "WaterSpecialist", "AirSpecialist", "EarthSpecialist", "Necromancy", "Summoning",
          "Polymorph", "Leadership", "DualWielding", "Perseverance"}
# Script Extender: stats::TalentType (index = bit number)
TALENT = {3: "Flanking", 4: "AttackOfOpportunity", 6: "Trade", 13: "Criticals", 14: "IncreasedArmor",
          27: "ExtraSkillPoints", 26: "ExtraStatPoints", 43: "Escapist", 47: "ResurrectToFullHealth", 51: "WhatARush",
          52: "FaroutDude", 53: "Leech", 54: "ElementalAffinity", 55: "FiveStarRestaurant", 57: "ElementalRanger",
          61: "LoneWolf", 62: "Zombie", 63: "Demon", 64: "IceKing", 67: "WalkItOff", 70: "Stench",
          73: "WarriorLoreNaturalHealth", 75: "RangerLoreArrowRecover", 76: "RangerLoreEvasionBonus",
          82: "NoAttackOfOpportunity", 86: "DualWieldingDodging", 87: "Human_Inventive", 88: "Human_Civil",
          89: "Elf_Lore", 90: "Elf_CorpseEating", 91: "Dwarf_Sturdy", 92: "Dwarf_Sneaking", 93: "Lizard_Resistance",
          94: "Lizard_Persuasion", 95: "Perfectionist", 96: "Executioner", 97: "ViolentMagic", 98: "QuickStep",
          103: "Memory", 104: "Quest_TradeSecrets", 105: "Quest_GhostTree", 106: "BeastMaster", 107: "LivingArmor",
          108: "Torturer", 109: "Ambidextrous", 110: "Unstable", 111: "ResurrectExtraHealth", 113: "Quest_Rooted",
          99: "Quest_SpidersKiss_Str", 100: "Quest_SpidersKiss_Int", 101: "Quest_SpidersKiss_Per",
          102: "Quest_SpidersKiss_Null"}
FREE_TALENTS = {"Zombie", "Human_Inventive", "Human_Civil", "Elf_Lore", "Elf_CorpseEating", "Dwarf_Sturdy",
                "Dwarf_Sneaking", "Lizard_Resistance", "Lizard_Persuasion"}


def party(path: str) -> list[dict]:
    pak = Pak(path)
    nodes = lsf.read(pak.read([e for e in pak.entries if e.name == "globals.lsf"][0]))
    out = []
    for c in nodes:
        if c.name != "Character" or not c.child("PlayerData"):
            continue
        st, pu = c.child("Stats"), c.child("PlayerUpgrade")
        if not st.attrs.get("InParty") or not pu.attrs.get("IsCustom"):
            continue
        attrs = [a.attrs["Object"] for a in pu.all("Attributes")]
        abil = dict(zip(ABILITY, (a.attrs["Object"] for a in pu.all("Abilities"))))
        bits = [t.attrs["Object"] for t in pu.all("Talents")]
        # bit i of the mask is TalentType i + 1 (TalentType 0 is None)
        talents = [TALENT.get(i + 1, f"#{i + 1}") for i in range(32 * len(bits)) if bits[i // 32] >> (i % 32) & 1]
        cd = c.child("PlayerData").child("PlayerCustomData")
        memorized = [sk.attrs["MapKey"] for sk in c.child("SkillManager").all("Skills")
                     if sk.attrs.get("IsActivated") and sk.attrs.get("IsLearned") and not sk.attrs.get("ZeroMemory")]
        out.append({
            "name": cd.attrs.get("Name") if cd else "?", "xp": st.attrs.get("Experience", 0), "attrs": attrs,
            "abil": {k: v for k, v in abil.items() if v}, "talents": talents,
            "memorized": memorized,
            "free": (pu.attrs.get("AttributePoints", 0), pu.attrs.get("CombatAbilityPoints", 0),
                     pu.attrs.get("CivilAbilityPoints", 0), pu.attrs.get("TalentPoints", 0)),
        })
    return out


def skill_memory() -> dict[str, int]:
    sys.path.insert(0, os.path.dirname(__file__))
    import stats_txt
    raw = stats_txt.load(os.path.join(os.path.dirname(__file__), "..", "data", "raw"), r"^Skill_.*\.txt$")
    out = {}
    for k, f in raw.items():
        try:
            out[k] = int(float(f.get("Memory Cost", 0) or 0))
        except ValueError:
            out[k] = 0
    return out


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    files = sorted(glob.glob(os.path.join(root, "**", "*.lsv"), recursive=True), key=os.path.getmtime)
    mem_cost = skill_memory()
    seen = set()
    rows = []
    for f in files:
        try:
            members = party(f)
        except Exception as e:  # noqa: BLE001
            print("skip", os.path.basename(f), e)
            continue
        for m in members:
            poly = m["abil"].get("Polymorph", 0)
            chosen = [t for t in m["talents"] if t not in FREE_TALENTS]
            bb = 2 if "ExtraStatPoints" in chosen else 0
            asu = 1 if "ExtraSkillPoints" in chosen else 0
            attr_budget = sum(a - 10 for a in m["attrs"]) + m["free"][0] - poly - bb
            level = (attr_budget - 3) // 2 + 1
            combat = sum(v for k, v in m["abil"].items() if k in COMBAT) + m["free"][1] - asu
            civil = sum(v for k, v in m["abil"].items() if k in CIVIL) + m["free"][2] - asu
            used = sum(mem_cost.get(s, 0) for s in m["memorized"])
            mem_attr = m["attrs"][4] + (3 if "Memory" in chosen else 0)
            slots = 3 + -(-level // 2) + (mem_attr - 10)
            key = (m["name"], level, combat, civil, len(chosen), used)
            if key in seen:
                continue
            seen.add(key)
            rows.append((m["xp"], m["name"] or "?", level, attr_budget, combat, civil, len(chosen) + m["free"][3],
                         used, slots, ",".join(chosen)))
    rows.sort()
    print(f"{'xp':>8} {'hero':14} lvl attr combat civil talents mem_used/formula  talents")
    for xp, n, lv, at, cb, cv, tl, used, slots, names in rows:
        flag = "" if used <= slots else "  <-- memory over formula"
        print(f"{xp:>8} {n:14} {lv:>3} {at:>4} {cb:>6} {cv:>5} {tl:>7} {used:>8}/{slots:<7}{flag}  {names}")


if __name__ == "__main__":
    main()
