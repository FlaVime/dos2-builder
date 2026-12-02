"""The app starts and works, from the sources and from an update patch built the way tools/release.py builds it.

Each run is a child process (tests/smoke_app.py) with LOCALAPPDATA, APPDATA and USERPROFILE in a temp
folder, so the player's real heroes, settings and installed patches are never touched.
"""
import importlib.util
import os
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SMOKE = os.path.join(ROOT, "tests", "smoke_app.py")


def run_smoke(root: str, home: str) -> None:
    env = dict(os.environ, LOCALAPPDATA=os.path.join(home, "Local"), APPDATA=os.path.join(home, "Roaming"),
               USERPROFILE=home, PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)
    # -I: only <root> is on the path, the repo copy of dos2builder can't sneak in
    r = subprocess.run([sys.executable, "-I", SMOKE, root], env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0 and "SMOKE OK" in r.stdout, f"app failed to start from {root}:\n{r.stdout}\n{r.stderr}"


def test_app_starts_from_sources(tmp_path):
    run_smoke(ROOT, str(tmp_path))


def test_app_starts_from_update_patch(tmp_path):
    spec = importlib.util.spec_from_file_location("release", os.path.join(ROOT, "tools", "release.py"))
    release = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(release)
    zpath = release.build_zip(str(tmp_path / "patch.zip"))
    unpacked = tmp_path / "patch"
    with zipfile.ZipFile(zpath) as z:
        z.extractall(unpacked)
    home = tmp_path / "home"
    home.mkdir()
    run_smoke(str(unpacked), str(home))
