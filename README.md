# DOS2 Builder

A build planner for Divinity: Original Sin 2 Definitive Edition. Spend points, pick skills and gear, and watch the damage numbers change. The interface is in Russian.

<img src="docs/screenshots/character.png" alt="Character tab" width="900">

| Talents | Skills | Equipment |
|:---:|:---:|:---:|
| <img src="docs/screenshots/talents.png" width="290"> | <img src="docs/screenshots/skills.png" width="290"> | <img src="docs/screenshots/equipment.png" width="290"> |

## Features

- Damage and point math taken from the game files and engine formulas.
- Tells you which attribute or ability gives the most for the next point.
- Imports your party from a save, or live from the game with the mod.
- Shares a hero as a six-digit code or a file.
- Opens over the game with `Ctrl+Shift+B`.

## Run

Windows, Python 3.11+, the game installed.

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
run.bat
```

The app takes icons and fonts from your game folder. Heroes are saved to `Documents\DOS2 Builder\heroes`.

## In-game mod

An optional Script Extender mod. It adds damage hints to the game's tooltips and keeps heroes in sync with the game. It only reads the game. Install it from «Мод для игры» in the app. Sources are in `mod/`.

## For the author

- Game data after a game patch: `tools\extract_stats.py` and `tools\build_gamedata.py`, both take the game folder.
- Exe: `build.bat`. `build_full.bat` also packs the game icons, so only give it to people who own the game.
- Update: bump `__version__`, commit, push, then `python tools/release.py notes.md`. It runs the tests, checks GitHub Actions and publishes a signed patch.

## License

Code: [MIT](LICENSE). Game data and art belong to Larian Studios. Unofficial tool, not made or endorsed by Larian.
