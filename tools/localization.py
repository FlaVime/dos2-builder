"""Read the game's localization straight from the .pak archives.

Stats entries reference text by key (`DisplayName "Projectile_Fireball_DisplayName"`). The keys map
to handles in Localization/Stats*.lsb, and handles map to text in russian.xml / english.xml.
For UI words without a stats key we fall back to matching the English text: English text ->
handles -> Russian (most common translation wins).
"""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

from lspk import Pak

# handle, then a few attribute bytes, then the length-prefixed key string
_KEY = re.compile(rb"(h[0-9a-g]{36})\x00.{0,64}?[\x03-\xff]\x00\x00\x00([A-Za-z][A-Za-z0-9_]{2,})\x00", re.S)
_TAG = re.compile(r"<[^>]+>")
_BASE_PAKS = re.compile(r"^(Shared|SharedDOS|Origins|Patch\d+)\.pak$", re.I)
_BASE_MODS = ("Public/Shared/", "Public/Shared_DOS/", "Public/DivinityOrigins_")


def _read_xml(pak_path: str, inner: str) -> dict[str, str]:
    pak = Pak(pak_path)
    hits = pak.find(lambda n: n.lower() == inner.lower())
    if not hits:
        raise FileNotFoundError(f"{inner} not in {pak_path}")
    root = ET.fromstring(pak.read(hits[0]))
    return {c.get("contentuid"): (c.text or "") for c in root.iter("content")}


def _pak_order(name: str) -> tuple:
    m = re.match(r"Patch(\d+)", name, re.I)
    return (2, int(m.group(1))) if m else ((0, 0) if name.lower().startswith("shared") else (1, 0))


def _read_stat_keys(data_dir: str) -> dict[str, str]:
    keys: dict[str, str] = {}
    for name in sorted((n for n in os.listdir(data_dir) if _BASE_PAKS.match(n)), key=_pak_order):
        pak = Pak(os.path.join(data_dir, name))
        for e in pak.find(lambda n: n.startswith(_BASE_MODS) and "/Localization/" in n and n.endswith(".lsb")):
            for handle, key in _KEY.findall(pak.read(e)):
                keys[key.decode()] = handle.decode()
    return keys


class Translator:
    def __init__(self, game_dir: str):
        data = os.path.join(game_dir, "DefEd", "Data")
        loc = os.path.join(data, "Localization")
        en = _read_xml(os.path.join(loc, "English.pak"), "Localization/English/english.xml")
        self._ru = _read_xml(os.path.join(loc, "Russian", "Russian.pak"), "Localization/Russian/russian.xml")
        self._keys = _read_stat_keys(data)
        self._by_en: dict[str, Counter] = defaultdict(Counter)
        for uid, text in en.items():
            tr = self._ru.get(uid)
            if tr:
                self._by_en[_norm(text)][tr] += 1
        self.en_count, self.ru_count, self.key_count = len(en), len(self._ru), len(self._keys)

    def by_key(self, key: str) -> str | None:
        handle = self._keys.get(key)
        text = self._ru.get(handle) if handle else None
        return clean(text) if text else None

    def by_handle(self, handle: str) -> str | None:
        text = self._ru.get(handle) if handle else None
        return clean(text) if text else None

    def ru(self, english: str) -> str | None:
        c = self._by_en.get(_norm(english))
        return clean(c.most_common(1)[0][0]) if c else None


def clean(s: str) -> str:
    s = s.replace("<br>", "\n").replace("<br/>", "\n")
    s = _TAG.sub("", s)
    return "\n".join(" ".join(line.split()) for line in s.strip().strip("|").splitlines()).strip()


def _norm(s: str) -> str:
    return " ".join(_TAG.sub("", s).strip().strip("|").split()).lower()
