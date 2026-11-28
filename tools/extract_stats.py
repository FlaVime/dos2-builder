"""Extract every Stats/Generated text file from the game's .pak archives into data/raw/.

Usage:  python tools/extract_stats.py "D:\\SteamLibrary\\steamapps\\common\\Divinity Original Sin 2"

Read-only on the game folder. Files are written as data/raw/<pak name>/<path inside pak>.
The load order is written to data/raw/load_order.txt (later archives override earlier ones).
"""
from __future__ import annotations

import os
import re
import sys

from lspk import Pak

SKIP = re.compile(r"^(Textures|SharedSounds|Effects|LowTex|Minimaps|Icons|Materials|EngineShaders|Engine|GameMaster|Arena)", re.I)


def pak_order(name: str) -> tuple:
    """Shared first, then Origins, then Patch1, Patch1_*, Patch2 ... Patch10 by number."""
    base = name[:-4]
    if base.lower().startswith("shared"):
        return (0, 0, base)
    if base.lower().startswith("game"):
        return (1, 0, base)
    if base.lower().startswith("origins"):
        return (2, 0, base)
    m = re.match(r"Patch(\d+)(.*)", base)
    if m:
        return (3, int(m.group(1)), m.group(2))
    return (9, 0, base)


def main() -> None:
    game = sys.argv[1]
    data_dir = os.path.join(game, "DefEd", "Data")
    out = os.path.join(os.path.dirname(__file__), "..", "data", "raw")
    os.makedirs(out, exist_ok=True)

    paks = sorted((n for n in os.listdir(data_dir)
                   if n.lower().endswith(".pak") and not re.search(r"_\d+\.pak$", n) and not SKIP.match(n)),
                  key=pak_order)
    order = []
    for name in paks:
        try:
            pak = Pak(os.path.join(data_dir, name))
        except Exception as e:  # noqa: BLE001
            print(f"skip {name}: {e}")
            continue
        hits = pak.find(lambda n: "/Stats/Generated/" in n and n.endswith(".txt"))
        written = 0
        for e in hits:
            data = pak.read(e)
            if not data:
                continue
            dst = os.path.join(out, name[:-4], *e.name.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as f:
                f.write(data)
            written += 1
        print(f"{name:22} {written:4} stats files")
        if written:
            order.append(name[:-4])
    with open(os.path.join(out, "load_order.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(order) + "\n")


if __name__ == "__main__":
    main()
