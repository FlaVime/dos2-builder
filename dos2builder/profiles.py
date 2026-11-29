"""Hero profiles: one JSON file per hero in Documents/DOS2 Builder/heroes, saved automatically."""
from __future__ import annotations

import os

from .model import Build
from .paths import documents


def default_dir() -> str:
    return os.path.join(documents(), "DOS2 Builder", "heroes")


class ProfileStore:
    def __init__(self, folder: str | None = None):
        self.folder = folder or default_dir()
        os.makedirs(self.folder, exist_ok=True)

    def _path(self, hero_id: str) -> str:
        return os.path.join(self.folder, f"{hero_id}.json")

    def load_all(self) -> list[Build]:
        heroes = []
        for name in os.listdir(self.folder):
            if not name.endswith(".json"):
                continue
            try:
                b = Build.load(os.path.join(self.folder, name))
            except Exception:  # noqa: BLE001 - skip broken files, never crash on start
                continue
            b.id = name[:-5]
            heroes.append(b)
        heroes.sort(key=lambda h: h.name.lower())
        return heroes

    def save(self, b: Build) -> None:
        tmp = self._path(b.id) + ".tmp"
        b.save(tmp)
        os.replace(tmp, self._path(b.id))

    def delete(self, hero_id: str) -> None:
        if os.path.exists(self._path(hero_id)):
            os.remove(self._path(hero_id))
