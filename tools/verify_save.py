"""Compare the planner's import with what the game stored in a save, and with values read off the game screen.

The save keeps each party member's final armor and vitality (MaxArmorPatchCheck, MaxMagicArmorPatchCheck,
MaxVitalityPatchCheck). Values from the game UI (collected by hand or by Claude Desktop) go to
data/verify/<save>.json, shape: {"heroes": {"<name>": {"attributes": {...}, "items": {"<slot>": {...}}}}}.

Usage:  python tools/verify_save.py [save title, default QuickSave_5]
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dos2builder import lsf, save_import  # noqa: E402
from dos2builder.calc import Rules  # noqa: E402
from dos2builder.lspk import Pak  # noqa: E402

ATTR_RU = {"strength": "Сила", "finesse": "Ловкость", "intelligence": "Интеллект", "constitution": "Телосложение",
           "memory": "Память", "wits": "Восприятие"}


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
        print(f"== {b.name} (уровень {b.level})")
        for key, ours in (("phys_armor", g.phys_armor), ("magic_armor", g.magic_armor)):
            mark = "ok" if ours == t.get(key) else "РАЗНИЦА"
            bad += mark != "ok"
            print(f"   {key:12} приложение {ours:5}  игра {t.get(key)}  {mark}")
        game = ui.get(b.name, {})
        for a, ru in ATTR_RU.items():
            if a in game.get("attributes", {}):
                ours = rules.attribute(b, a)
                mark = "ok" if ours == game["attributes"][a] else "РАЗНИЦА"
                bad += mark != "ok"
                print(f"   {ru:12} приложение {ours:5}  игра {game['attributes'][a]}  {mark}")
        for slot, gi in game.get("items", {}).items():
            it = b.equipment.get(slot)
            if not it:
                print(f"   {slot}: в приложении пусто, в игре {gi.get('name')}")
                bad += 1
                continue
            for key in ("phys_armor", "magic_armor"):
                if key in gi and gi[key] != getattr(it, key):
                    print(f"   {slot} {it.name}: {key} приложение {getattr(it, key)}, игра {gi[key]}")
                    bad += 1
            for k, v in gi.get("bonuses", {}).items():
                if it.bonuses.get(k) != v:
                    print(f"   {slot} {it.name}: {k} приложение {it.bonuses.get(k)}, игра {v}")
                    bad += 1
    print(f"\nрасхождений: {bad}")


if __name__ == "__main__":
    main()
