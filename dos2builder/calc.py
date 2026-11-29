"""Game rules for Definitive Edition: point budgets, memory, requirements, damage.

Numbers come from the game's Data.txt (constants.json). Damage follows the engine logic as
re-implemented in Norbyte's Script Extender (ScriptExtender/LuaScripts/Libs/Game.Math.lua):
weapon damage, spell base damage by level, school boosts, crits, high ground.
Point budgets and memory are engine-internal and come from dos2.wiki (listed in UNVERIFIED).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .gamedata import ATTRIBUTES, CIVIL, COMBAT_ABILITIES, SCHOOLS, GameData, load
from .model import UNARMED, WEAPONS, Build

UNVERIFIED = {
    "crit_chance": "Шанс крита: +1% за очко Восприятия выше 10, +1% за очко Дальнего боя",
    "talent_18": "Очко таланта на 18 уровне (1, 3, 8 и 13 проверены по сохранениям)",
}
# Checked against real saves (tools/inspect_saves.py, levels 3-16): attribute, combat and civil points per
# level, Polymorph bonus, talent levels 1/3/8/13, Bigger and Better, All Skilled Up, memory slots.

# damage type -> combat ability that boosts it (+5% per point)
DAMAGE_ABILITY = {
    "Physical": "warfare", "Fire": "pyrokinetic", "Water": "hydrosophist", "Air": "aerotheurge",
    "Earth": "geomancer", "Poison": "geomancer",
}

# stats Slot -> Data.txt constant with that slot's share of a full set's armor
ARMOR_SLOT_SHARE = {
    "Helmet": "ArmorHeadPercentage", "Breast": "ArmorUpperBodyPercentage", "Leggings": "ArmorLowerBodyPercentage",
    "Gloves": "ArmorHandsPercentage", "Boots": "ArmorFeetPercentage", "Belt": "ArmorBeltPercentage",
    "Amulet": "ArmorAmuletPercentage", "Ring": "ArmorRingPercentage", "Shield": "ArmorShieldPercentage",
}


class Rules:
    def __init__(self, gd: GameData | None = None):
        self.gd = gd or load()
        c = self.gd.constants
        self.attr_base = int(c.get("AttributeBaseValue", 10))
        self.attr_growth = int(c.get("AttributeLevelGrowth", 2))
        self.attr_cap = int(c.get("AttributeSoftCap", 40))
        self.combat_start = int(c.get("NumStartingCombatAbilityPoints", 2))
        self.combat_growth = int(c.get("CombatAbilityLevelGrowth", 1))
        self.combat_cap = int(c.get("CombatAbilityCap", 10))
        # Data.txt says 2, but real saves show 1 civil point at level 1 (gains at 2, 6, 10, 14)
        self.civil_start = 1
        self.civil_growth = int(c.get("CivilAbilityLevelGrowth", 4))
        self.civil_offset = int(c.get("CivilPointOffset", 2))
        self.civil_cap = int(c.get("CivilAbilityCap", 5))
        self.talent_every = int(c.get("TalentPointPerLevels", 5))
        self.talent_offset = int(c.get("TalentPointOffset", 2))
        self.mem_base = int(c.get("CharacterBaseMemoryCapacity", 3))
        self.mem_growth = float(c.get("CharacterBaseMemoryCapacityGrowth", 0.5))
        self.dmg_per_attr = float(c.get("DamageBoostFromAttribute", 0.05))
        self.dmg_per_ability = float(c.get("CombatAbilityDamageBonus", 5)) / 100
        self.crit_per_wits = float(c.get("CriticalBonusFromWits", 1))
        self.crit_mult_per_point = float(c.get("SkillAbilityCritMultiplierPerPoint", 5))
        self.high_ground = float(c.get("HighGroundBaseDamageBonus", 0.2))
        self.huntsman_hg = float(c.get("SkillAbilityHighGroundBonusPerPoint", 5)) / 100
        self.human_crit = float(c.get("TalentHumanCriticalChance", 5))
        self.human_crit_mult = float(c.get("TalentHumanCriticalMultiplier", 10))
        self.max_level = 25
        self.c = c
        self.weapon_crit_damage = 150.0   # Weapon.txt: CriticalDamage of every base weapon
        self.offhand_penalty = float(c.get("DualWieldingDamagePenalty", 0.5))

    # ---- budgets -------------------------------------------------------------------------
    def attribute_points(self, level: int, b: Build | None = None) -> int:
        pts = 3 + self.attr_growth * (level - 1)
        if b:
            pts += sum(self.gd.talent_by_id[t]["effects"].get("attribute_points", 0) for t in b.talents
                       if t in self.gd.talent_by_id)
            pts += b.abilities.get("polymorph", 0)  # Polymorph: +1 free attribute point per point
        return pts

    def combat_points(self, level: int, b: Build | None = None) -> int:
        return self.combat_start + self.combat_growth * (level - 1) + self._talent_bonus(b, "combat_points")

    def civil_points(self, level: int, b: Build | None = None) -> int:
        gained = sum(1 for lv in range(2, level + 1) if (lv + self.civil_offset) % self.civil_growth == 0)
        return self.civil_start + gained + self._talent_bonus(b, "civil_points")

    def talent_points(self, level: int) -> int:
        return 1 + sum(1 for lv in range(2, level + 1) if (lv + self.talent_offset) % self.talent_every == 0)

    def talent_levels(self) -> list[int]:
        return [1] + [lv for lv in range(2, self.max_level + 1) if (lv + self.talent_offset) % self.talent_every == 0]

    def _talent_bonus(self, b: Build | None, key: str) -> int:
        if not b:
            return 0
        return sum(self.gd.talent_by_id[t]["effects"].get(key, 0) for t in b.talents if t in self.gd.talent_by_id)

    # ---- effective values ----------------------------------------------------------------
    def attribute(self, b: Build, a: str) -> int:
        inv = b.attributes.get(a, 0)
        if "lone_wolf" in b.talents:
            inv = min(inv * 2, self.attr_cap - self.attr_base)
        return (self.attr_base + inv + b.gear().attributes.get(a, 0) + self._talent_attr(b, a)
                + b.extra_attributes.get(a, 0))

    def _talent_attr(self, b: Build, a: str) -> int:
        if a == "memory":
            return self._talent_bonus(b, "memory")
        return 0

    def ability(self, b: Build, a: str) -> int:
        inv = b.abilities.get(a, 0)
        if "lone_wolf" in b.talents and a != "polymorph":
            inv = min(inv * 2, self.combat_cap)
        return inv + b.gear().abilities.get(a, 0)

    def civil(self, b: Build, a: str) -> int:
        return b.civil.get(a, 0) + b.gear().civil.get(a, 0)

    def talent_status(self, b: Build, tid: str) -> tuple[bool, str]:
        """(can take, reason if not)."""
        td = self.gd.talent_by_id[tid]
        for a, pts in td["requires"].items():
            have = self.ability(b, a) if a in COMBAT_ABILITIES else self.civil(b, a)
            if have < pts:
                return False, f"нужно {self.gd.name(a)} {pts}"
        for other in td["incompatible"]:
            if other in b.talents:
                return False, f"несовместим с «{self.gd.name(other)}»"
        return True, ""

    def memory_slots(self, b: Build, level: int | None = None, memory: int | None = None) -> int:
        level = level or b.level
        mem = self.attribute(b, "memory") if memory is None else memory
        return self.mem_base + math.ceil(self.mem_growth * level) + (mem - self.attr_base)

    def memory_used(self, b: Build) -> int:
        return sum(self.gd.skill_by_id[s]["memory"] for s in b.skills if s in self.gd.skill_by_id)

    # ---- skills --------------------------------------------------------------------------
    def missing_for_skill(self, b: Build, skill: dict) -> dict[str, int]:
        """{ability: points still missing} — empty if the skill can be memorized."""
        out = {}
        for r in skill["requirements"]:
            have = self.ability(b, r["ability"])
            if have < r["points"]:
                out[r["ability"]] = r["points"] - have
        return out

    def plan_for_skills(self, b: Build, skill_ids: list[str]) -> SkillPlan:
        """Reverse mode: what the chosen skills need, and the earliest level to have them all."""
        need: dict[str, int] = {}
        for sid in skill_ids:
            s = self.gd.skill_by_id.get(sid)
            if not s:
                continue
            for r in s["requirements"]:
                need[r["ability"]] = max(need.get(r["ability"], 0), r["points"])
        memory = sum(self.gd.skill_by_id[s]["memory"] for s in skill_ids if s in self.gd.skill_by_id)
        source = max((self.gd.skill_by_id[s]["source"] for s in skill_ids if s in self.gd.skill_by_id), default=0)

        lone = "lone_wolf" in b.talents
        gear = b.gear()
        # combat points needed: schools at the required level (or what is already invested),
        # plus everything invested outside the required schools
        def invested_needed(a: str, target: int) -> int:
            pts = max(0, target - gear.abilities.get(a, 0))
            if lone and a != "polymorph":
                pts = math.ceil(pts / 2)
            return max(pts, b.abilities.get(a, 0))

        combat_needed = sum(invested_needed(a, t) for a, t in need.items())
        combat_needed += sum(v for a, v in b.abilities.items() if a not in need)

        earliest = None
        for lv in range(1, self.max_level + 1):
            if self.combat_points(lv, b) < combat_needed:
                continue
            # memory: may need extra attribute points in Memory
            extra_mem = max(0, memory - self.memory_slots(b, lv))
            inv_attr = sum(b.attributes.values())
            per_point = 2 if lone else 1
            if extra_mem and inv_attr + math.ceil(extra_mem / per_point) > self.attribute_points(lv, b):
                continue
            earliest = lv
            break
        return SkillPlan(need, memory, source, combat_needed, earliest)

    # ---- damage (engine logic, see module docstring) ------------------------------------
    @staticmethod
    def _round(x: float) -> int:
        return int(math.floor(abs(x) + 0.5)) * (1 if x >= 0 else -1)

    def vitality_by_level(self, level: int) -> float:
        c = self.c
        exp = float(c["VitalityExponentialGrowth"])
        growth = exp ** (level - 1)
        for lv_key, gr_key in (("FirstVitalityLeapLevel", "FirstVitalityLeapGrowth"),
                               ("SecondVitalityLeapLevel", "SecondVitalityLeapGrowth"),
                               ("ThirdVitalityLeapLevel", "ThirdVitalityLeapGrowth"),
                               ("FourthVitalityLeapLevel", "FourthVitalityLeapGrowth")):
            if level >= int(c[lv_key]):
                growth = growth * float(c[gr_key]) / exp
        vit = level * float(c["VitalityLinearGrowth"]) + float(c["VitalityStartingAmount"]) * growth
        return math.floor(self._round(vit) / 5.0) * 5.0

    def armor_scaling(self, level: int) -> float:
        """Armor of a full set at this level, before the slot's share (engine formula, see Norbyte's notes):
        vitality * (1 + level * ExpectedConGrowth * VitalityBoostFromAttribute) * ArmorToVitalityRatio."""
        c = self.c
        con = level * float(c["ExpectedConGrowthForArmorCalculation"]) * float(c["VitalityBoostFromAttribute"])
        return self.vitality_by_level(level) * (1 + con) * float(c["ArmorToVitalityRatio"])

    def item_armor(self, level: int, parts: list[tuple[str, float]], boost_pct: float = 0) -> int:
        """parts: (stats Slot, Armor Defense Value or Magic Armor Value) of the item and of each boost/rune.
        Each part takes its own slot's share of a full set; boosts have no Slot, which the engine reads as
        slot 0 (helmet, 15%). Each part is rounded up, then multiplied by ArmorBoost% and rounded down on its
        own: this matches all 70 armor numbers read off in-game tooltips (flooring the sum instead was 1 off
        on a chest with a Masterwork rune) and the totals the game reports through the bridge mod."""
        scale = self.armor_scaling(level)
        mult = 1 + boost_pct / 100
        return sum(math.floor(math.ceil(scale * float(self.c.get(ARMOR_SLOT_SHARE.get(slot or "Helmet", ""), 0) or 0)
                                        * v / 100) * mult)
                   for slot, v in parts if v)

    def level_damage(self, level: int) -> float:
        c = self.c
        return self.vitality_by_level(level) / ((level - 1) * float(c["VitalityToDamageRatioGrowth"])
                                                + float(c["VitalityToDamageRatio"]))

    def type_boost(self, b: Build, dtype: str) -> float:
        ab = DAMAGE_ABILITY.get(dtype)
        return self.ability(b, ab) * self.dmg_per_ability if ab else 0.0

    def weapon_ability(self, b: Build) -> str | None:
        w = b.main_weapon()
        if not w:
            return None
        handling = WEAPONS[w.kind][2]
        off = b.equipment.get("off_hand")
        if off and off.is_weapon and (WEAPONS[off.kind][2] in ("ranged", "wand")) == (handling in ("ranged", "wand")):
            return "dual_wielding"
        if handling == "ranged":
            return "ranged"
        if handling == "2h":
            return "two_handed"
        return "single_handed"

    def _weapon_hit(self, b: Build, item, ability: str | None) -> tuple[float, float, float, list]:
        """(min, max, avg) of one weapon after attribute, weapon ability, item boost and school boost."""
        _n, attr, _h, _d = WEAPONS[item.kind]
        g = b.gear()
        attr_part = (self.attribute(b, attr) - self.attr_base) * self.dmg_per_attr
        ab_part = self.ability(b, ability) * self.dmg_per_ability if ability else 0.0
        boost = g.damage_pct / 100 + ab_part + attr_part
        lo = hi = 0.0
        # each damage type of the weapon (its own + elemental boosts) gets its own school bonus
        for dtype, (dmin, dmax) in [(item.damage_type, (item.min, item.max))] + list(item.extra_damage.items()):
            school = self.type_boost(b, dtype)
            lo += (dmin + math.ceil(dmin * max(-1.0, boost))) * (1 + school)
            hi += (dmax + math.ceil(dmax * boost)) * (1 + school)
        parts = [(self.gd.name(attr), attr_part)]
        if ability:
            parts.append((self.gd.name(ability), ab_part))
        if g.damage_pct:
            parts.append(("Предметы", g.damage_pct / 100))
        return lo, hi, (lo + hi) / 2, parts

    def damage(self, b: Build) -> DamageResult:
        g = b.gear()
        w = b.main_weapon()
        off = b.equipment.get("off_hand")
        skill = self.gd.skill_by_id.get(b.attack) if b.attack else None
        uses_weapon = skill is None or skill["uses_weapon"]
        notes: list[str] = []
        ability = self.weapon_ability(b)
        label = skill["name_ru"] if skill else "Обычная атака"
        add_parts: list[tuple[str, float]] = []
        school_part: tuple[str, float] | None = None

        if uses_weapon:
            if w:
                lo, hi, _avg, add_parts = self._weapon_hit(b, w, ability)
                dtype = w.damage_type
                base_lo, base_hi = w.min, w.max
            else:
                lo, hi, dtype, base_lo, base_hi = 1, 2, "Physical", 1, 2
                notes.append("Оружие не надето, считаю удар кулаком.")
            if ability == "dual_wielding" and off and off.is_weapon:
                olo, ohi, _a, _p = self._weapon_hit(b, off, ability)
                lo += olo * self.offhand_penalty
                hi += ohi * self.offhand_penalty
                notes.append("Второе оружие добавляет половину своего урона.")
            mult = (skill["damage_multiplier"] / 100) if skill else 1.0
            lo, hi = lo * mult, hi * mult
            sb = self.type_boost(b, dtype)
            if sb:
                school_part = (self.gd.name(DAMAGE_ABILITY[dtype]), sb)
            if skill and skill["damage_type"] and skill["damage_type"] != dtype:
                dtype = skill["damage_type"]
            hit_type = "weapon"
        else:
            dtype = skill["damage_type"] or "Physical"
            mult = skill["damage_multiplier"] / 100
            base_src = skill.get("damage_source", "BaseLevelDamage")
            ab = {"warfare": "strength", "polymorph": "strength", "huntsman": "finesse",
                  "scoundrel": "finesse"}.get(skill["school"], "intelligence")
            if base_src in ("BaseLevelDamage", "AverageLevelDamge"):
                base = max(0, self._round(self.level_damage(b.level)))
                attr_part = (self.attribute(b, ab) - self.attr_base) * self.dmg_per_attr
                add_parts = [(self.gd.name(ab), attr_part)]
                spread = skill.get("damage_range", 0) / 200
                sb = self.type_boost(b, dtype)
                if sb:
                    school_part = (self.gd.name(DAMAGE_ABILITY[dtype]), sb)

                def final(x):
                    v = max(self._round(x * (1 + attr_part) * mult), 1)
                    v = math.ceil(v * (1 + g.damage_pct / 100))
                    return v + self._round(v * sb)
                lo, hi = final(base * (1 - spread)), final(base * (1 + spread))
                base_lo, base_hi = base * (1 - spread), base * (1 + spread)
                if g.damage_pct:
                    add_parts.append(("Предметы", g.damage_pct / 100))
            else:
                lo = hi = base_lo = base_hi = 0
                notes.append("Урон этого навыка зависит от брони героя или щита, его здесь не посчитать.")
            hit_type = "magic"

        hit = (lo + hi) / 2
        hg = 0.0
        if b.high_ground:
            hg = self.high_ground + self.ability(b, "huntsman") * self.huntsman_hg

        # crits (engine: ShouldApplyCriticalHit / GetCriticalHitMultiplier)
        chance, crit_mult = 0.0, 0.0
        can_crit = bool(w) and (hit_type == "weapon" or "savage_sortilege" in b.talents)
        if can_crit:
            chance = (self.attribute(b, "wits") - self.attr_base) * self.crit_per_wits
            chance += g.crit_chance + (w.crit_chance if w else 0)
            if ability == "ranged":
                chance += self.ability(b, "ranged")
            if "hothead" in b.talents:
                chance += 10
            if b.race == "human":
                chance += self.human_crit
            crit_mult = self.weapon_crit_damage + self.ability(b, "scoundrel") * self.crit_mult_per_point
            if ability == "two_handed":
                crit_mult += self.ability(b, "two_handed") * 5
            if b.race == "human":
                crit_mult += self.human_crit_mult
            crit_mult += g.crit_multiplier
            chance = max(0.0, min(100.0, chance))
            if b.backstab and hit_type == "weapon" and w and w.kind == "dagger":
                chance = 100.0
        elif hit_type == "magic":
            notes.append("Заклинания критуют только с талантом «Первозданная магия» и с оружием в руке.")

        normal = hit * (1 + hg)
        crit_hit = hit * (1 + hg + crit_mult / 100 - 1) if crit_mult else normal
        p = chance / 100
        expected = normal * (1 - p) + crit_hit * p
        add_total = sum(v for _n, v in add_parts)
        return DamageResult(label=label, damage_type=dtype, uses_weapon=uses_weapon, base_lo=base_lo,
                            base_hi=base_hi, skill_mult=mult, add_parts=add_parts, add_total=add_total,
                            school_part=school_part, high_ground=hg, lo=lo * (1 + hg), hi=hi * (1 + hg),
                            hit=normal, crit_hit=crit_hit, crit_chance=chance, crit_multiplier=crit_mult,
                            expected=expected, notes=notes)

    def high_ground_allowed(self, b: Build) -> bool:
        """The engine applies the height bonus to every hit; kept for the UI tooltip logic."""
        return True

    def max_hp(self, b: Build) -> float:
        """Max vitality: level vitality x (1 + 7% per Constitution above base) x item vitality %.
        Matches the game for heroes without vitality talents (Fane, QuickSave_5: 636)."""
        con = self.attribute(b, "constitution") - self.attr_base
        boost = float(self.c.get("VitalityBoostFromAttribute", 0.07))
        return self.vitality_by_level(b.level) * max(0.0, 1 + con * boost) * (1 + b.gear().vitality_pct / 100)

    def initiative(self, b: Build) -> int:
        """Wits plus item initiative (matches all four heroes of QuickSave_5)."""
        return self.attribute(b, "wits") * int(self.c.get("InitiativeBonusFromWits", 1)) + b.gear().initiative

    def _stats(self, b: Build) -> dict[str, float]:
        d = self.damage(b)
        return {"damage": d.expected, "crit_hit": d.crit_hit if d.crit_multiplier else 0.0,
                "crit_chance": d.crit_chance if d.crit_multiplier else 0.0, "hp": self.max_hp(b),
                "initiative": float(self.initiative(b)), "memory": float(self.memory_slots(b))}

    @staticmethod
    def _effects(before: dict, after: dict) -> dict[str, float]:
        """What one point changes: damage and crit hit in %, the rest in units."""
        out = {}
        for k in ("damage", "crit_hit"):
            if before[k] > 0 and after[k] > before[k] * (1 + 1e-9):
                out[k] = (after[k] / before[k] - 1) * 100
        for k in ("crit_chance", "hp", "initiative", "memory"):
            if after[k] - before[k] > 1e-9:
                out[k] = after[k] - before[k]
        return out

    def next_point_hints(self, b: Build, goal: str = "damage") -> list[Hint]:
        """+1 to each attribute / combat ability: everything it changes, ranked by the chosen goal."""
        base = self._stats(b)
        hints = []

        def add(t: Build, key: str, kind: str):
            eff = self._effects(base, self._stats(t))
            if eff:
                hints.append(Hint(key, kind, eff.get(goal, 0.0), effects_text(eff), eff))
        for a in ATTRIBUTES:
            if self.attr_base + b.attributes.get(a, 0) >= self.attr_cap:
                continue
            t = b.copy()
            t.attributes[a] = t.attributes.get(a, 0) + 1
            add(t, a, "attribute")
        for a in COMBAT_ABILITIES:
            if b.abilities.get(a, 0) >= self.combat_cap:
                continue
            t = b.copy()
            t.abilities[a] = t.abilities.get(a, 0) + 1
            add(t, a, "ability")
        hints.sort(key=lambda h: -h.gain_pct)
        return hints

    # ---- validation ----------------------------------------------------------------------
    def summary(self, b: Build) -> Summary:
        s = Summary(
            attr_total=self.attribute_points(b.level, b), attr_used=sum(b.attributes.values()),
            combat_total=self.combat_points(b.level, b), combat_used=sum(b.abilities.values()),
            civil_total=self.civil_points(b.level, b), civil_used=sum(b.civil.values()),
            talent_total=self.talent_points(b.level), talent_used=len(b.talents),
            memory_total=self.memory_slots(b), memory_used=self.memory_used(b),
        )
        if s.attr_used > s.attr_total:
            s.problems.append(f"Атрибуты: потрачено {s.attr_used} из {s.attr_total}")
        if s.combat_used > s.combat_total:
            s.problems.append(f"Боевые способности: потрачено {s.combat_used} из {s.combat_total}")
        if s.civil_used > s.civil_total:
            s.problems.append(f"Гражданские способности: потрачено {s.civil_used} из {s.civil_total}")
        if s.talent_used > s.talent_total:
            s.problems.append(f"Таланты: выбрано {s.talent_used} из {s.talent_total}")
        if s.memory_used > s.memory_total:
            s.problems.append(f"Память: навыкам нужно {s.memory_used} ячеек, есть {s.memory_total}")
        for a in ATTRIBUTES:
            if self.attr_base + b.attributes.get(a, 0) > self.attr_cap:
                s.problems.append(f"{self.gd.name(a)}: больше {self.attr_cap}")
        for a in COMBAT_ABILITIES:
            if b.abilities.get(a, 0) > self.combat_cap:
                s.problems.append(f"{self.gd.name(a)}: больше {self.combat_cap} вложенных очков")
        for a in CIVIL:
            if b.civil.get(a, 0) > self.civil_cap:
                s.problems.append(f"{self.gd.name(a)}: больше {self.civil_cap}")
        for t in b.talents:
            td = self.gd.talent_by_id.get(t)
            if not td:
                continue
            for a, pts in td["requires"].items():
                have = self.ability(b, a) if a in COMBAT_ABILITIES else self.civil(b, a)
                if have < pts:
                    s.problems.append(f"Талант «{td['ru']}» требует {self.gd.name(a)} {pts}")
            for other in td["incompatible"]:
                if other in b.talents and t < other:
                    s.problems.append(f"«{td['ru']}» несовместим с «{self.gd.name(other)}»")
        for sid in b.skills:
            sk = self.gd.skill_by_id.get(sid)
            if sk and self.missing_for_skill(b, sk):
                miss = ", ".join(f"{self.gd.name(a)} +{n}" for a, n in self.missing_for_skill(b, sk).items())
                s.problems.append(f"Навык «{sk['name_ru']}»: не хватает {miss}")
        return s


@dataclass
class SkillPlan:
    need: dict[str, int]
    memory: int
    source: int
    combat_points: int
    earliest_level: int | None


@dataclass
class DamageResult:
    label: str
    damage_type: str
    uses_weapon: bool
    base_lo: float            # weapon damage or spell base damage before bonuses
    base_hi: float
    skill_mult: float         # skill's Damage Multiplier (1.0 for a basic attack)
    add_parts: list           # [(name, fraction)] bonuses that add up (attribute, weapon ability, items)
    add_total: float
    school_part: tuple | None  # (name, fraction): school boost, applied on top
    high_ground: float
    lo: float                 # final range of a normal hit
    hi: float
    hit: float                # average normal hit
    crit_hit: float
    crit_chance: float
    crit_multiplier: float    # percent, 0 if the hit cannot crit
    expected: float           # average including crits
    notes: list


@dataclass
class Hint:
    key: str
    kind: str
    gain_pct: float           # gain in the chosen goal: % for damage / crit hit, units for the rest
    extra: str                # every effect of the point as one line
    effects: dict = field(default_factory=dict)


# what the hint panel can optimize; the value is the menu label
GOALS = {"damage": "Средний урон", "crit_hit": "Удар крита", "crit_chance": "Шанс крита",
         "hp": "Здоровье", "initiative": "Инициатива"}


def effect_text(key: str, v: float) -> str:
    return {"damage": f"+{v:.1f}% урона", "crit_hit": f"+{v:.1f}% к удару крита",
            "crit_chance": f"+{v:.0f}% шанса крита", "hp": f"+{v:.0f} здоровья",
            "initiative": f"+{v:.0f} инициативы", "memory": f"+{v:.0f} ячейка памяти"}[key]


def effects_text(eff: dict) -> str:
    return ", ".join(effect_text(k, eff[k]) for k in ("damage", "crit_hit", "crit_chance", "hp", "initiative", "memory")
                     if k in eff)


@dataclass
class Summary:
    attr_total: int
    attr_used: int
    combat_total: int
    combat_used: int
    civil_total: int
    civil_used: int
    talent_total: int
    talent_used: int
    memory_total: int
    memory_used: int
    problems: list[str] = field(default_factory=list)


__all__ = ["Rules", "UNVERIFIED", "SCHOOLS"]
