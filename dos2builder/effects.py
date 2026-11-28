"""Item effects as short Russian lines: statuses on hit or while worn, surfaces, damage reflection.

Source fields (stats of the item and its boosts):
  ExtraProperties  "BURNING,10,2"            10% chance to apply Burning for 2 turns
                   "Self:OnEquip:HASTE"      Haste while the item is worn
                   "CreateSurface,1,,Fire,100"  creates a fire surface, radius 1 m
                   "Ignite"                  a surface action (ignite, melt, freeze, ...)
  Reflection       "30::Fire:melee"          reflects 30% of melee damage taken, as fire damage
"""
from __future__ import annotations

SURFACE_ACTIONS = {
    "Ignite": "поджигает поверхность", "Melt": "растапливает лёд под целью", "Freeze": "замораживает поверхность",
    "Oilify": "превращает поверхность в масло", "Contaminate": "отравляет поверхность",
    "Electrify": "электризует поверхность",
}
SURFACES = {
    "Fire": "огонь", "FireCursed": "проклятый огонь", "Water": "вода", "WaterFrozen": "лёд", "Blood": "кровь",
    "Poison": "яд", "Oil": "масло", "WaterElectrified": "наэлектризованная вода", "Web": "паутина",
    "Lava": "лава", "Source": "Исток",
}
STATUS_RU = {"INFECTIOUS_DISEASED": "Заразная болезнь"}
DAMAGE_RU = {
    "Physical": "физический", "Crushing": "физический", "Piercing": "пронзающий", "Fire": "огонь", "Water": "вода",
    "Air": "воздух", "Earth": "земля", "Poison": "яд",
}


def turns(n: int) -> str:
    if n < 0:
        return "навсегда"
    word = "ход" if n % 10 == 1 and n % 100 != 11 else (
        "хода" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "ходов")
    return f"на {n} {word}"


def _int(s: str, default: int = 0) -> int:
    try:
        return int(float(s.strip()))
    except (ValueError, AttributeError):
        return default


def describe(extra: str, reflection: str, status_names: dict, weapon: bool) -> list[str]:
    def status(sid: str) -> str:
        return f"«{STATUS_RU.get(sid) or status_names.get(sid) or sid.replace('_', ' ').title()}»"

    out = []
    for part in filter(None, (x.strip() for x in (extra or "").split(";"))):
        if part.startswith("Self:OnEquip:"):
            out.append(f"Пока надето: {status(part.split(':')[-1])}")
        elif part.startswith("CreateSurface"):
            a = [x.strip() for x in part.split(",")]
            radius, surf, chance = (a[1] if len(a) > 1 else ""), (a[3] if len(a) > 3 else ""), _int(a[4] if len(a) > 4 else "100", 100)
            text = f"создаёт поверхность «{SURFACES.get(surf, surf)}»" + (f", радиус {radius} м" if radius else "")
            out.append(_chance(chance, text, weapon))
        elif part in SURFACE_ACTIONS:
            out.append(_chance(100, SURFACE_ACTIONS[part], weapon))
        elif "," in part:
            a = [x.strip() for x in part.split(",")]
            if a[0].startswith("_"):
                continue
            chance, n = _int(a[1], 100), _int(a[2], 1) if len(a) > 2 else 1
            out.append(_chance(chance, f"{status(a[0])} {turns(n)}", weapon))
        elif not part.startswith("_") and ":" not in part:
            out.append(_chance(100, status(part), weapon))
    for part in filter(None, (x.strip() for x in (reflection or "").split(";"))):
        a = part.split(":")
        pct = _int(a[0])
        if not pct:
            continue
        dtype = DAMAGE_RU.get(a[2]) if len(a) > 2 else None
        kind = " ближнего боя" if len(a) > 3 and a[3] == "melee" else ""
        out.append(f"Отражает {pct}% полученного урона{kind}" + (f" ({dtype})" if dtype else ""))
    return out


def _chance(chance: int, text: str, weapon: bool) -> str:
    when = "При ударе" if weapon else "Эффект"   # armor: the game does not say when, so stay neutral
    if chance >= 100:
        return f"{when}: {text}"
    return f"{when}: {chance}% шанс, {text}"
