<div align="center">

# ⚔️ DOS2 Builder

A desktop build planner for **Divinity: Original Sin 2 Definitive Edition**.
Plan a hero's attributes, abilities, talents, skills and gear, and see the damage numbers change as you click.

![Python](https://img.shields.io/badge/python-3.11+-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/UI-PySide6-41CD52?logo=qt&logoColor=white)
![Windows](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)

<img src="docs/screenshots/character.png" alt="Character tab" width="900">

</div>

## ✨ Features

- 🧮 Real game math. Point budgets, memory slots, skill requirements and damage come from the game's own `Data.txt` and the engine formulas re-implemented in Norbyte's Script Extender.
- 📈 Where to put the next point. The character tab ranks each attribute and ability by how much damage one more point would add.
- 📜 Skill book with every school, search, and a check of what your learned skills still need.
- 🛡️ Equipment with rarity, generated boosts and runes, plus a summary of all item bonuses.
- 💾 Import from saves. Pick a `.lsv` save and bring your party over with their stats, talents, skills and gear.
- 🔗 Share builds as a short text code for chat, or as a `.dos2hero` file.
- 🎮 In-game overlay. `Ctrl+Shift+B` shows or hides the window over the game, with "stay on top" and opacity. The game has to run in windowed or borderless mode.

## 📸 Screenshots

| Skills | Equipment |
|:---:|:---:|
| <img src="docs/screenshots/skills.png" width="440"> | <img src="docs/screenshots/equipment.png" width="440"> |

| Talents |
|:---:|
| <img src="docs/screenshots/talents.png" width="440"> |

> The interface is in Russian for now, and game text comes from the game's Russian localization.

## 🚀 Getting started

You need Windows, Python 3.11+ and your own copy of DOS2 Definitive Edition.

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
run.bat
```

On first start the app finds the game folder and takes the icons and the font from your install (or asks you where the game is). The game's art never ships with the repo.

Heroes are saved automatically to `Documents\DOS2 Builder\heroes`.

## 🛠️ Rebuilding game data

`data/game/*.json` is already in the repo. After a game patch you can rebuild it:

```bat
python tools\extract_stats.py "D:\SteamLibrary\steamapps\common\Divinity Original Sin 2"
python tools\build_gamedata.py "D:\SteamLibrary\steamapps\common\Divinity Original Sin 2"
```

The tools only read from `.pak` archives and never write to the game folder.

## 📦 Building the .exe

```bat
build.bat
```

This runs the tests, draws the app icon and packs everything into `dist\DOS2Builder.exe` with PyInstaller. `build_full.bat` also puts the game icons inside the exe. Only give that build to friends who own the game.

## 🗂️ Project layout

```
dos2builder/      app: game rules, model, save reader, .pak/.lsf readers
dos2builder/ui/   PySide6 interface
tools/            data extraction and build helpers
data/game/        stats, skills, talents and items as JSON
tests/            pytest suite for the rules
```

## 🙏 Credits

- [Larian Studios](https://larian.com/) for Divinity: Original Sin 2. This is an unofficial fan tool.
- [Norbyte](https://github.com/Norbyte) for LSLib and the Script Extender, which documented the file formats and damage formulas.
