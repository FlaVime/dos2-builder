"""Extract icons and the UI font from the installed game into data/assets/ (not committed).

Usage:  python tools/extract_assets.py ["D:\\SteamLibrary\\steamapps\\common\\Divinity Original Sin 2"]

Without an argument the game is looked up in the Steam libraries.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dos2builder import assets_setup  # noqa: E402
from dos2builder.gamedata import data_dir  # noqa: E402


def main() -> None:
    game = sys.argv[1] if len(sys.argv) > 1 else assets_setup.find_game()
    if not game:
        sys.exit("Game not found, pass its folder as an argument")
    skills = assets_setup.load_skills_json(data_dir())
    assets_setup.extract(game, skills, progress=lambda msg, pct: print(f"{pct:3d}% {msg}"))
    print("->", os.path.normpath(assets_setup.assets_dir()))


if __name__ == "__main__":
    main()
