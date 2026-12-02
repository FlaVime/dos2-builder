"""Write tests/runtime_modules.txt: every Python module inside the exe (from PyInstaller's build/ tables).

    python tools/runtime_modules.py

build.bat runs it after PyInstaller. tests/test_runtime.py checks that the app code imports nothing
outside this list: a patch is code only, and code that needs a module the exe lacks would fail on the
player's computer. Such code needs NEEDS_RUNTIME bumped and a new exe.
"""
from __future__ import annotations

import ast
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build", "DOS2Builder")
OUT = os.path.join(ROOT, "tests", "runtime_modules.txt")


def toc(name: str):
    with open(os.path.join(BUILD, name), encoding="utf-8") as f:
        return ast.literal_eval(f.read())


def extension_name(path: str) -> str:
    """'PySide6\\QtNetwork.pyd' -> 'PySide6.QtNetwork', 'lz4\\block\\_block.cp313-win_amd64.pyd' -> 'lz4.block._block'."""
    stem = path.replace("\\", "/").rsplit(".", 1)[0]
    return stem.split(".", 1)[0].replace("/", ".")


def main() -> None:
    sys.path.insert(0, ROOT)
    from dos2builder import NEEDS_RUNTIME
    mods = {name for name, _, kind in toc("PYZ-00.toc")[1] if kind == "PYMODULE"}
    for name, _, kind in toc("PKG-00.toc")[2]:
        if kind == "PYMODULE":
            mods.add(name)
        elif kind == "EXTENSION":
            mods.add(extension_name(name))
    with zipfile.ZipFile(os.path.join(BUILD, "base_library.zip")) as z:   # os, re, io...: PyInstaller keeps them here
        for n in z.namelist():
            if n.endswith(".pyc"):
                n = n[:-4].replace("/", ".")
                mods.add(n[:-len(".__init__")] if n.endswith(".__init__") else n)
    mods.update(sys.builtin_module_names)
    mods = sorted(m for m in mods if m != "dos2builder" and not m.startswith("dos2builder."))
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"# runtime {NEEDS_RUNTIME}: modules inside the exe, written by tools/runtime_modules.py\n")
        f.write("\n".join(mods) + "\n")
    print(f"{OUT}: {len(mods)} modules, runtime {NEEDS_RUNTIME}")


if __name__ == "__main__":
    main()
