"""Resolve a skill's StatsDescriptionParams: the values the game puts in place of [1], [2] ... in descriptions.

Each parameter becomes one of:
  {"k": "damage", "skill": id}   damage, computed for the hero at runtime
  {"k": "text", "v": "4 м"}      a fixed value read from the stats

Kinds seen in the game data: own fields (Damage, TargetRadius, AreaRadius, ExplodeRadius, Range, Angle,
Lifetime, ForkLevels ...), Potion:<name>:<field>, StatusData:<name>:<field>, Skill:<name>:<field> and
Weapon:<name>:Damage.
"""
from __future__ import annotations

import stats_txt

METERS = ("Radius", "Range", "Distance")
# values the engine scales with the hero's level before showing them: named in words, not as raw numbers
SCALED = {"Armor": "физическую броню", "MagicArmor": "магическую броню", "HealAmount": "часть здоровья",
          "Damage": "урон"}


def _num(v: str) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v or ""
    return str(int(f)) if f == int(f) else f"{f:g}".replace(".", ",")


def _field(name: str, value) -> dict:
    if value in (None, "", "None"):
        return {"k": "text", "v": "?"}
    v = _num(value)
    if any(name.endswith(m) for m in METERS):
        return {"k": "text", "v": f"{v} м"}
    if name == "Angle":
        return {"k": "text", "v": f"{v}°"}
    return {"k": "text", "v": v}


class Resolver:
    def __init__(self, raw_dir: str):
        self.skills = stats_txt.load(raw_dir, r"^Skill_.*\.txt$")
        self.potions = stats_txt.load(raw_dir, r"^Potion\.txt$")
        self.statuses = stats_txt.load(raw_dir, r"^Status_.*\.txt$")

    def params(self, sid: str) -> list[dict]:
        fields = self.skills.get(sid, {})
        out = []
        for part in (p.strip() for p in fields.get("StatsDescriptionParams", "").split(";")):
            if not part:
                continue
            bits = part.split(":")
            if len(bits) == 1:
                out.append({"k": "damage", "skill": sid} if part == "Damage" else _field(part, fields.get(part)))
                continue
            kind, ref, field = bits[0], bits[1], bits[2] if len(bits) > 2 else ""
            if kind == "Skill" and field == "Damage":
                out.append({"k": "damage", "skill": ref})
            elif kind == "Weapon":
                out.append({"k": "text", "v": "урон оружия"})
            elif kind in ("Potion", "StatusData") and field in SCALED:
                out.append({"k": "text", "v": SCALED[field], "scaled": True})
            else:
                table = {"Potion": self.potions, "StatusData": self.statuses, "Skill": self.skills}.get(kind, {})
                out.append(_field(field, table.get(ref, {}).get(field)))
        return out
