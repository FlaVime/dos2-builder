"""Parser for DOS2 Stats/Generated/Data/*.txt files.

Format:
    new entry "Name"
    type "SkillData"
    using "Parent"
    data "Key" "Value"

Later files in load order override earlier ones field by field. `using` copies the parent's
fields first; the entry's own fields override them.
"""
from __future__ import annotations

import os
import re
from collections.abc import Iterable

LINE = re.compile(r'^(new entry|type|using|data)\s+"([^"]*)"(?:\s+"(.*)")?\s*$')

# Mods that belong to the base game (not optional Gift Bag mods, Arena or Game Master).
BASE_MODS = ("Shared", "Shared_DOS", "DivinityOrigins_", "ArmorSets")   # ArmorSets: Definitive Edition armor sets


def parse_file(path: str) -> dict[str, dict]:
    entries: dict[str, dict] = {}
    cur = None
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        for raw in f:
            m = LINE.match(raw.strip())
            if not m:
                continue
            kind, a, b = m.groups()
            if kind == "new entry":
                cur = entries.setdefault(a, {"_fields": {}, "_using": None, "_type": None})
            elif cur is None:
                continue
            elif kind == "type":
                cur["_type"] = a
            elif kind == "using":
                cur["_using"] = a
            else:
                cur["_fields"][a] = b if b is not None else ""
    return entries


def stats_files(raw_dir: str, pattern: re.Pattern) -> Iterable[str]:
    """Yield matching files from base-game mods, in pak load order."""
    with open(os.path.join(raw_dir, "load_order.txt"), encoding="utf-8") as f:
        order = [line.strip() for line in f if line.strip()]
    for pak in order:
        public = os.path.join(raw_dir, pak, "Public")
        if not os.path.isdir(public):
            continue
        for mod in sorted(os.listdir(public)):
            if not mod.startswith(BASE_MODS):
                continue
            data_dir = os.path.join(public, mod, "Stats", "Generated", "Data")
            if not os.path.isdir(data_dir):
                continue
            for name in sorted(os.listdir(data_dir)):
                if pattern.match(name):
                    yield os.path.join(data_dir, name)


def load(raw_dir: str, pattern: str) -> dict[str, dict]:
    """Merge all matching files and resolve inheritance. Returns {name: {field: value}}."""
    merged: dict[str, dict] = {}
    for path in stats_files(raw_dir, re.compile(pattern)):
        for name, e in parse_file(path).items():
            dst = merged.setdefault(name, {"_fields": {}, "_using": None, "_type": None})
            dst["_fields"].update(e["_fields"])
            if e["_using"]:
                dst["_using"] = e["_using"]
            if e["_type"]:
                dst["_type"] = e["_type"]

    resolved: dict[str, dict] = {}

    def resolve(name: str, depth: int = 0) -> dict:
        if name in resolved:
            return resolved[name]
        e = merged.get(name)
        if e is None or depth > 20:
            return {}
        fields = dict(resolve(e["_using"], depth + 1)) if e["_using"] else {}
        fields.update(e["_fields"])
        resolved[name] = fields
        return fields

    for name in merged:
        resolve(name)
    return resolved


def load_constants(raw_dir: str) -> dict[str, str]:
    """Data.txt: lines `key "Name","Value"`; later paks override."""
    out: dict[str, str] = {}
    kv = re.compile(r'^key\s+"([^"]+)"\s*,\s*"([^"]*)"')
    for path in stats_files(raw_dir, re.compile(r"^Data\.txt$")):
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                m = kv.match(line.strip())
                if m:
                    out[m.group(1)] = m.group(2)
    return out
