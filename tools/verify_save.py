"""Compare the planner's import with the game: armor the game stored in the save, and values read off the
game screen (data/verify/<save>.json, collected by hand or by Claude Desktop, see TASK_for_claude_desktop.md).

Usage:  python tools/verify_save.py [save title, default QuickSave_5]
"""
from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dos2builder import lsf, save_import  # noqa: E402
from dos2builder.calc import Rules  # noqa: E402
from dos2builder.lspk import Pak  # noqa: E402
from dos2builder.model import SPECIAL_STATS  # noqa: E402

SPECIAL_RU = {
    "Сопротивление огню": "resist_fire", "Сопротивление воде": "resist_water", "Сопротивление воздуху": "resist_air",
    "Сопротивление земле": "resist_earth", "Сопротивление яду": "resist_poison",
    "Физическое сопротивление": "resist_physical", "Инициатива": "initiative", "Движение": "movement",
    "Уклонение": "dodge", "Точность": "accuracy",
}
BONUS = re.compile(r"^([+-]\d+(?:\.\d+)?)(%?)\s+(.+)$")


def stored_totals(path: str) -> dict[str, dict]:
    pak = Pak(path)
    nodes = lsf.read(pak.read([e for e in pak.entries if e.name.lower() == "globals.lsf"][0]))
    out = {}
    for c in nodes:
        if c.name != "Character" or not c.child("PlayerData"):
            continue
        st, pu = c.child("Stats"), c.child("PlayerUpgrade")
        if not st or not pu or not st.attrs.get("InParty") or not pu.attrs.get("IsCustom"):
            continue
        name = c.child("PlayerData").child("PlayerCustomData").attrs.get("Name")
        out[name] = {"phys_armor": c.attrs.get("MaxArmorPatchCheck"), "magic_armor": c.attrs.get("MaxMagicArmorPatchCheck"),
                     "vitality": c.attrs.get("MaxVitalityPatchCheck")}
    return out


def parse_lines(gd, lines: list[str]) -> dict[str, float]:
    """'+2 Ловкость' -> {'finesse': 2}; '+0.5 Движение' -> {'movement': 50}. Unknown lines are skipped."""
    by_name = {}
    for group in ("attributes", "abilities", "civil"):
        for key, v in gd.names[group].items():
            by_name[v["ru"].lower()] = key
    out = {}
    for line in lines:
        m = BONUS.match(line.strip())
        if not m:
            continue
        num, _pct, name = float(m.group(1)), m.group(2), m.group(3).strip()
        key = SPECIAL_RU.get(name) or by_name.get(name.lower())
        if key == "movement":
            num *= 100
        if key:
            out[key] = out.get(key, 0) + num
    return out


def main() -> None:
    title = sys.argv[1] if len(sys.argv) > 1 else "QuickSave_5"
    save = next((s for s in save_import.list_saves() if s.title == title), None)
    if not save:
        sys.exit(f"save {title} not found")
    rules = Rules()
    truth = stored_totals(save.path)
    ui_path = os.path.join(os.path.dirname(__file__), "..", "data", "verify", f"{title}.json")
    ui = json.load(open(ui_path, encoding="utf-8")).get("heroes", {}) if os.path.exists(ui_path) else {}
    bad = 0
    for h in save_import.read_party(save.path, set(rules.gd.skill_by_id), rules):
        b = h.build
        g = b.gear()
        t = truth.get(b.name, {})
        game = ui.get(b.name, {})
        print(f"== {b.name} (уровень {b.level})")
        for key, ours in (("phys_armor", g.phys_armor), ("magic_armor", g.magic_armor)):
            if ours != t.get(key):
                bad += 1
                print(f"   итог {key}: приложение {ours}, игра {t.get(key)}")
        for a, v in game.get("attributes", {}).items():
            ours = rules.attribute(b, a)
            if v is not None and ours != v:
                bad += 1
                print(f"   атрибут {a}: приложение {ours}, игра {v}")
        for slot, gi in game.get("items", {}).items():
            it = b.equipment.get(slot)
            if not it:
                bad += 1
                print(f"   {slot}: в приложении пусто, в игре {gi.get('name')}")
                continue
            head = f"   {slot} {gi.get('name')} (ур. {gi.get('level')}, {gi.get('rarity')})"
            diffs = []
            for key in ("phys_armor", "magic_armor"):
                gv = gi.get(key) or 0
                if gv != getattr(it, key):
                    diffs.append(f"{key} {getattr(it, key)} -> {gv}")
            if gi.get("name") and it.name != gi["name"]:
                diffs.append(f"имя «{it.name}» -> «{gi['name']}»")
            game_b = parse_lines(rules.gd, gi.get("lines", []))
            ours_b = {k: v for k, v in it.bonuses.items()
                      if k not in ("crit_chance", "crit_multiplier", "damage_pct", "vitality_pct")}
            for k in sorted(set(game_b) | set(ours_b)):
                if round(game_b.get(k, 0)) != ours_b.get(k, 0):
                    diffs.append(f"{k} {ours_b.get(k, 0)} -> {game_b.get(k, 0):g}")
            if it.is_weapon and gi.get("damage"):
                ours_d = sorted([f"{it.min}-{it.max}"] + [f"{lo}-{hi}" for lo, hi in it.extra_damage.values()])
                game_d = sorted(re.match(r"(\d+-\d+)", d).group(1) for d in gi["damage"] if re.match(r"\d+-\d+", d))
                if ours_d != game_d:
                    diffs.append(f"урон {ours_d} -> {game_d}")
            if diffs:
                bad += len(diffs)
                print(head + ": " + "; ".join(diffs))
    print(f"\nрасхождений: {bad}")


if __name__ == "__main__":
    main()
