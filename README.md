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
- 📈 Where to put the next point. Pick a goal (average damage, crit hit, crit chance, health or initiative) and the character tab ranks every attribute and ability by what one more point gives, with all its other effects listed too.
- 📜 Skill book with every school, search, and a check of what your learned skills still need.
- 🛡️ Equipment with rarity, generated boosts and runes, plus a summary of all item bonuses.
- 💾 Import from saves. Pick a `.lsv` save and bring your party over with their stats, talents, skills and gear. Imported heroes follow your newer saves by themselves.
- 🗺️ Plan on top of the game. Points you add in the app stay as a plan (marked «план +N») while the game's numbers keep updating under it; spend them in game and the plan shrinks.
- 🔗 Share builds as a short text code for chat, or as a `.dos2hero` file.
- 🎮 In-game overlay. `Ctrl+Shift+B` shows or hides the window over the game, with "stay on top" and opacity. The game has to run in windowed or borderless mode.
- 🧩 In-game mod (DOS2 Builder Bridge). Hints right in the game's tooltips, and a live link that keeps your heroes in the app in sync with the game. See below.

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

## 🧩 The in-game mod

DOS2 Builder Bridge is a small Lua mod for [Norbyte's Script Extender](https://github.com/Norbyte/ositools). It only reads the game, it never changes it.

- **Tooltip hints.** Attributes, combat abilities and skills get a "DOS2 Builder" block: weapon damage now and after one more point, the real damage gain, and the best point to spend for this hero. The numbers come from the game's own `Game.Math` functions, so they match the character sheet (within 1).
- **Live link.** The mod writes the party to `Osiris Data/DOS2Builder/party.json`. In the app, "Загрузить из сохранения" → "Из игры (мод)" imports it, and linked heroes follow the game: level ups, points, talents, skills and gear. In co-op the host sends the party to every player.

**Install:** in the app, open **Мод для игры** and press **Установить мод**. It downloads the Script Extender from Norbyte's GitHub, copies the mod into `Documents\Larian Studios\...\Mods` and turns it on in your game profiles (the old `modsettings.lsx` is kept as `.dos2builder.bak`). The same window switches features on and off and removes the mod. In co-op every player needs the mod.

The mod sources are in `mod/`; `python tools/build_mod.py` packs them with LSLib (unpack LSLib's ExportTool into `tools/lslib`).

## 📦 Building the .exe

```bat
build.bat
```

This runs the tests, draws the app icon and packs everything into `dist\DOS2Builder.exe` with PyInstaller. `build_full.bat` also puts the game icons inside the exe. Only give that build to friends who own the game.

## 🔄 Updates

The exe is sent once. After that the app updates itself: it checks GitHub Releases at start, and the sidebar button «Обновить до X» downloads the new code and restarts. An update carries only the Python code, `data/game` and the mod `.pak` (a few hundred KB), never the game art, so the exe keeps its icons.

To publish one: bump `__version__` in `dos2builder/__init__.py`, commit, then run `python tools/release.py notes.md` with `GITHUB_TOKEN` set. If the new code needs a library or Qt module the exe does not have, bump `NEEDS_RUNTIME` too and build a new exe; older exes then tell the user to get it. A broken update is skipped and the app falls back to the code inside the exe.

## 🗂️ Project layout

```
dos2builder/      app: game rules, model, save reader, .pak/.lsf readers
dos2builder/ui/   PySide6 interface
mod/              the in-game mod (Script Extender Lua)
tools/            data extraction and build helpers
data/game/        stats, skills, talents and items as JSON
tests/            pytest suite for the rules
```

## 🙏 Credits

- [Larian Studios](https://larian.com/) for Divinity: Original Sin 2. This is an unofficial fan tool.
- [Norbyte](https://github.com/Norbyte) for LSLib and the Script Extender, which documented the file formats and damage formulas.

## License

The code is under the [MIT License](LICENSE). Game data, icons and art extracted from Divinity: Original Sin 2 belong to Larian Studios and are not covered by it.
