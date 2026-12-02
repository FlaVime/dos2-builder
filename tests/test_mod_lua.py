"""The in-game mod's Lua parses. A typo there would otherwise show up only inside the game."""
import glob
import os

import pytest

luaparser = pytest.importorskip("luaparser.ast", reason="pip install -r requirements.txt")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = sorted(glob.glob(os.path.join(ROOT, "mod", "**", "*.lua"), recursive=True))


def test_mod_has_lua():
    assert FILES


@pytest.mark.parametrize("path", FILES, ids=[os.path.basename(p) for p in FILES])
def test_lua_syntax(path):
    with open(path, encoding="utf-8") as f:
        src = f.read()
    try:
        luaparser.parse(src)
    except Exception as e:  # noqa: BLE001
        pytest.fail(f"{os.path.relpath(path, ROOT)}: {e}")
