"""An update patch carries code only, so the code may import only what the player's exe contains.

tests/runtime_modules.txt lists the exe's modules (tools/runtime_modules.py, run by build.bat). If this test
fails, the new code needs a module the exe lacks: bump NEEDS_RUNTIME in dos2builder/__init__.py and build a
new exe (build.bat), or do without the module.
"""
import ast
import glob
import importlib.util
import os

import pytest

from dos2builder import NEEDS_RUNTIME

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIST = os.path.join(ROOT, "tests", "runtime_modules.txt")


def exe_modules() -> tuple[int, set[str]]:
    with open(LIST, encoding="utf-8") as f:
        lines = f.read().splitlines()
    runtime = int(lines[0].split()[2].rstrip(":"))
    return runtime, {ln.strip() for ln in lines[1:] if ln.strip() and not ln.startswith("#")}


def is_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def imports(path: str):
    """(line, module) for every absolute import; `from a import b` also yields a.b when b is a module."""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield node.lineno, a.name
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.lineno, node.module
            for a in node.names:
                if is_module(f"{node.module}.{a.name}"):
                    yield node.lineno, f"{node.module}.{a.name}"


def test_code_imports_only_what_the_exe_has():
    runtime, have = exe_modules()
    if NEEDS_RUNTIME > runtime:
        pytest.skip(f"NEEDS_RUNTIME is {NEEDS_RUNTIME}, the list is for runtime {runtime}: "
                    "build.bat writes the new list with the new exe")
    missing = []
    for path in sorted(glob.glob(os.path.join(ROOT, "dos2builder", "**", "*.py"), recursive=True)):
        for line, mod in imports(path):
            if mod == "dos2builder" or mod.startswith("dos2builder.") or mod in have:
                continue
            missing.append(f"{os.path.relpath(path, ROOT)}:{line}  {mod}")
    assert not missing, ("the exe (runtime %d) has no such modules; bump NEEDS_RUNTIME and build a new exe:\n"
                         % runtime) + "\n".join(missing)
