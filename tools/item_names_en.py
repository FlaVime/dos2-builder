"""English names for the items the app knows by their Russian name, so item pages can be opened on the
English-language wiki. Reads both localizations from the game and pairs texts that share a handle.

Usage: python tools/item_names_en.py "D:/SteamLibrary/steamapps/common/Divinity Original Sin 2/DefEd"
Writes data/game/item_names_en.json: {russian name: english name}.
"""
from __future__ import annotations

import json
import os
import sys

from localization import _read_xml

HERE = os.path.dirname(os.path.abspath(__file__))
GAME_DATA = os.path.join(HERE, "..", "data", "game")


def main() -> None:
    loc = os.path.join(sys.argv[1], "Data", "Localization")
    en = _read_xml(os.path.join(loc, "English.pak"), "Localization/English/english.xml")
    ru = _read_xml(os.path.join(loc, "Russian", "Russian.pak"), "Localization/Russian/russian.xml")
    items = json.load(open(os.path.join(GAME_DATA, "items.json"), encoding="utf-8"))
    wanted = set(items.get("template_names", {}).values())
    for levels in items.get("names", {}).values():
        for lv in levels:
            for ng in lv:
                wanted.update(ng.get("n", []))
    out = {}
    for handle, text in ru.items():
        if text in wanted and handle in en and text not in out:
            out[text] = en[handle].strip()
    path = os.path.join(GAME_DATA, "item_names_en.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=0, sort_keys=True)
    print(f"{len(out)} of {len(wanted)} item names paired")


if __name__ == "__main__":
    main()
