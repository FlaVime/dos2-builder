"""Pack the in-game bridge mod (mod/) into an LSPK v18 .pak and install it.

    python tools/build_mod.py            # build + copy to Documents/Larian Studios/.../Mods
    python tools/build_mod.py --no-install

The pak goes to dist/DOS2Builder_Bridge.pak, packed by LSLib (tools/lslib, gitignored).
Needs Norbyte's Script Extender in the game.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from dos2builder.lspk import Pak  # noqa: E402
from dos2builder.paths import documents  # noqa: E402

MOD_UUID = "6f3b1c2e-8d4a-4b7e-9a51-2c7d0e9f4b18"
MOD_NAME = "DOS2 Builder Bridge"
FOLDER = f"DOS2Builder_{MOD_UUID}"
VERSION = 268435456  # 1.0.0.0
# Engine version the mod was "published" with (3.6.48.2642, as in Larian's DE gift bag mods).
# Below 3.6 the game shows the mod as an incompatible Classic Edition mod.
PUBLISH_VERSION = 909118034
ORIGINS = ("DivinityOrigins_1301db3d-1f54-4e98-9be5-5094030916e4", "1301db3d-1f54-4e98-9be5-5094030916e4",
           "Divinity: Original Sin 2", 373234071)

META = f"""<?xml version="1.0" encoding="UTF-8" ?>
<save>
    <header version="2" />
    <version major="3" minor="6" revision="6" build="0" />
    <region id="Config">
        <node id="root">
            <children>
                <node id="Dependencies">
                    <children>
                        <node id="ModuleShortDesc">
                            <attribute id="Folder" value="{ORIGINS[0]}" type="30" />
                            <attribute id="MD5" value="" type="23" />
                            <attribute id="Name" value="{ORIGINS[2]}" type="22" />
                            <attribute id="UUID" value="{ORIGINS[1]}" type="22" />
                            <attribute id="Version" value="{ORIGINS[3]}" type="4" />
                        </node>
                    </children>
                </node>
                <node id="ModuleInfo">
                    <attribute id="Author" value="flame" type="30" />
                    <attribute id="CharacterCreationLevelName" value="" type="22" />
                    <attribute id="Description" value="Sends your party to DOS2 Builder (read-only). Needs Script Extender." type="30" />
                    <attribute id="Folder" value="{FOLDER}" type="30" />
                    <attribute id="GMTemplate" value="" type="22" />
                    <attribute id="LobbyLevelName" value="" type="22" />
                    <attribute id="MD5" value="" type="23" />
                    <attribute id="MenuLevelName" value="" type="22" />
                    <attribute id="Name" value="{MOD_NAME}" type="22" />
                    <attribute id="NumPlayers" value="4" type="1" />
                    <attribute id="PhotoBooth" value="" type="22" />
                    <attribute id="StartupLevelName" value="" type="22" />
                    <attribute id="Tags" value="" type="30" />
                    <attribute id="Type" value="Add-on" type="22" />
                    <attribute id="UUID" value="{MOD_UUID}" type="22" />
                    <attribute id="Version" value="{VERSION}" type="4" />
                    <children>
                        <node id="PublishVersion">
                            <attribute id="Version" value="{PUBLISH_VERSION}" type="4" />
                        </node>
                        <node id="Scripts" />
                        <node id="TargetModes">
                            <children>
                                <node id="Target">
                                    <attribute id="Object" value="Story" type="22" />
                                </node>
                            </children>
                        </node>
                    </children>
                </node>
            </children>
        </node>
    </region>
</save>
"""


def collect() -> list[tuple[str, bytes]]:
    files = [(f"Mods/{FOLDER}/meta.lsx", META.encode("utf-8"))]
    src = os.path.join(ROOT, "mod")
    for dirpath, _, names in os.walk(src):
        for n in sorted(names):
            full = os.path.join(dirpath, n)
            rel = os.path.relpath(full, src).replace("\\", "/")
            with open(full, "rb") as f:
                files.append((f"Mods/{FOLDER}/{rel}", f.read()))
    # Legacy layout too (OsiToolsConfig.json + Story/RawFiles/Lua), in case the extender
    # build does not pick up ScriptExtender/Config.json. The Lua guards against double loading.
    extra = []
    for name, data in files:
        if name.endswith("/ScriptExtender/Config.json"):
            extra.append((f"Mods/{FOLDER}/OsiToolsConfig.json", data))
        elif "/ScriptExtender/Lua/" in name:
            extra.append((name.replace("/ScriptExtender/Lua/", "/Story/RawFiles/Lua/"), data))
    return files + extra


DIVINE = os.path.join(ROOT, "tools", "lslib", "Tools", "Divine.exe")


def write_pak(path: str, files: list[tuple[str, bytes]]) -> None:
    """Pack with LSLib's Divine (DOS2 DE wants LSPK v13 with LSLib's hash; a hand-written v18 pak
    crashed the game while it scanned the Mods folder)."""
    if not os.path.exists(DIVINE):
        raise SystemExit(f"Divine.exe not found: {DIVINE}. "
                         "Unpack LSLib ExportTool (github.com/Norbyte/lslib/releases) into tools/lslib")
    with tempfile.TemporaryDirectory() as stage:
        for name, data in files:
            dst = os.path.join(stage, name)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as f:
                f.write(data)
        if os.path.exists(path):
            os.remove(path)
        subprocess.run([DIVINE, "-g", "dos2de", "-a", "create-package", "-s", stage, "-d", os.path.abspath(path)],
                       check=True, capture_output=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-install", action="store_true")
    args = ap.parse_args()

    files = collect()
    out = os.path.join(ROOT, "dist", "DOS2Builder_Bridge.pak")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    write_pak(out, files)

    # round trip through our own reader
    pak = Pak(out)
    got = {e.name: pak.read(e) for e in pak.entries}
    assert got == dict(files), "pak round trip failed"
    print(f"built {out} ({os.path.getsize(out)} bytes, {len(files)} files)")
    for name, _ in files:
        print("  ", name)

    if not args.no_install:
        mods = os.path.join(documents(), "Larian Studios", "Divinity Original Sin 2 Definitive Edition", "Mods")
        os.makedirs(mods, exist_ok=True)
        dst = os.path.join(mods, "DOS2Builder_Bridge.pak")
        shutil.copyfile(out, dst)
        print("installed", dst)


if __name__ == "__main__":
    main()
