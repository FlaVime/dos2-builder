"""App updates from GitHub Releases, code only.

The exe a friend gets once by hand carries the Python runtime, Qt and the game art. A release carries
only the logic: DOS2Builder-patch-r<N>.zip with dos2builder/*.py, data/game/*.json and the mod .pak
(tools/release.py). The app unpacks it into %LOCALAPPDATA%/DOS2 Builder/beta/<version>/ and run_app.py
loads the code from there on the next start, ahead of the code inside the exe.

r<N> is the exe runtime the patch needs (NEEDS_RUNTIME in __init__). Bump it when the code starts using
a library, Qt module or stdlib module the exe does not contain; such a release needs a new exe.
run_app.py falls back to the code inside the exe if a patch fails to import or to start.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass

from . import __version__, sign

REPO = "FlaVime/dos2-builder"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
PATCH_RE = re.compile(r"^DOS2Builder-patch-r(\d+)\.zip$")
# the author's release key (tools/release.py); a patch without a valid signature is never installed
PUBLIC_KEY = bytes.fromhex("c19771b4c51651c462c7ec72220aaeb5d72a157788d6bd9436f19151aafc17ae")
MAX_PATCH = 30 * 2 ** 20


def app_root() -> str:
    return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "DOS2 Builder", "beta")


def exe_runtime() -> int:
    """Runtime of the running exe (set by run_app.py); 0 when running from sources."""
    try:
        return int(os.environ.get("DOS2B_RUNTIME", "0"))
    except ValueError:
        return 0


@dataclass
class Release:
    version: str
    notes: str
    url: str          # API url of the patch asset
    size: int
    sha256: str       # from the asset digest, "" if GitHub did not give one
    runtime: int      # exe runtime the patch needs
    sig_url: str = "" # API url of the .sig asset (Ed25519 signature, hex)

    @property
    def needs_new_exe(self) -> bool:
        return self.runtime > exe_runtime()


def parse_version(text: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", text or "")
    return tuple(int(n) for n in nums[:3]) or (0,)


def is_newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def can_self_update() -> bool:
    return exe_runtime() > 0


def release_from_json(data: dict) -> Release | None:
    assets = {a.get("name") or "": a for a in data.get("assets") or []}
    for name, a in assets.items():
        m = PATCH_RE.match(name)
        if m:
            digest = a.get("digest") or ""
            sig = assets.get(name + ".sig")
            return Release(version=(data.get("tag_name") or "").lstrip("v"), notes=data.get("body") or "",
                           url=a["url"], size=int(a.get("size") or 0),
                           sha256=digest.split(":", 1)[1] if digest.startswith("sha256:") else "",
                           runtime=int(m.group(1)), sig_url=sig["url"] if sig else "")
    return None


def _get(url: str, accept: str, timeout: float):
    req = urllib.request.Request(url, headers={"User-Agent": "DOS2Builder", "Accept": accept,
                                               "X-GitHub-Api-Version": "2022-11-28"})
    return urllib.request.urlopen(req, timeout=timeout)


def check(timeout: float = 10) -> Release | None:
    """A newer release than this app, or None. Raises OSError when offline."""
    try:
        with _get(API, "application/vnd.github+json", timeout) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:   # no release yet
            return None
        raise
    rel = release_from_json(data)
    return rel if rel and is_newer(rel.version) else None


def install(rel: Release, progress=lambda done, total: None) -> str:
    """Download and unpack the patch, make it the current one. Returns its folder. Raises OSError/ValueError."""
    if not rel.sig_url:
        raise ValueError("у обновления нет подписи автора, не ставлю")
    with _get(rel.sig_url, "application/octet-stream", 30) as r:
        try:
            signature = bytes.fromhex(r.read(1024).decode("ascii").strip())
        except (UnicodeDecodeError, ValueError):
            raise ValueError("подпись обновления повреждена") from None
    root = app_root()
    os.makedirs(root, exist_ok=True)
    sha = hashlib.sha256()
    done = 0
    with tempfile.TemporaryFile() as tmp:
        with _get(rel.url, "application/octet-stream", 30) as r:
            total = rel.size or int(r.headers.get("Content-Length") or 0)
            while chunk := r.read(64 * 1024):
                tmp.write(chunk)
                sha.update(chunk)
                done += len(chunk)
                if done > MAX_PATCH:
                    raise ValueError("обновление подозрительно большое, не ставлю")
                progress(done, total)
        if (rel.size and done != rel.size) or (rel.sha256 and sha.hexdigest() != rel.sha256.lower()):
            raise ValueError("файл скачался не полностью или повреждён")
        if not sign.verify(PUBLIC_KEY, sign.patch_message(rel.version, sha.hexdigest()), signature):
            raise ValueError("подпись не совпала: это обновление выпустил не автор, не ставлю")
        tmp.seek(0)
        target = os.path.join(root, rel.version)
        staging = target + ".new"
        shutil.rmtree(staging, ignore_errors=True)
        with zipfile.ZipFile(tmp) as z:
            for name in z.namelist():   # no absolute paths or ".." in a patch
                if name.startswith(("/", "\\")) or ".." in name.replace("\\", "/").split("/"):
                    raise ValueError(f"странный путь в архиве: {name}")
            z.extractall(staging)
    if not os.path.isfile(os.path.join(staging, "dos2builder", "__main__.py")):
        shutil.rmtree(staging, ignore_errors=True)
        raise ValueError("в архиве нет кода приложения")
    shutil.rmtree(target, ignore_errors=True)
    os.replace(staging, target)
    _write_json(os.path.join(root, "current.json"), {"version": rel.version, "runtime": rel.runtime})
    return target


def _write_json(path: str, data: dict) -> None:
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(path + ".tmp", path)


def restart() -> None:
    """Start the exe again once this process has exited. The caller quits the app right after."""
    exe = sys.executable
    quoted = "'" + exe.replace("'", "''") + "'"
    script = f"Wait-Process -Id {os.getpid()} -ErrorAction SilentlyContinue; Start-Process -FilePath {quoted}"
    # -EncodedCommand: Cyrillic folder names survive, no .bat codepage trouble
    encoded = base64.b64encode(script.encode("utf-16-le")).decode()
    subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-EncodedCommand", encoded],
                     creationflags=subprocess.CREATE_NO_WINDOW, close_fds=True)   # no DETACHED_PROCESS: PowerShell quits without a console


def boot_ok() -> None:
    """The app came up fine: run_app.py will not treat this start as a crashed patch."""
    try:
        os.remove(os.path.join(app_root(), "booting"))
    except OSError:
        pass


def cleanup() -> None:
    """Remove patch folders other than the one in use (older ones and leftovers of a failed install)."""
    root = app_root()
    if not can_self_update():
        return
    # patches of the old 1.0.x numbering (before the 0.x beta) lived in "app": the beta exe never uses them
    shutil.rmtree(os.path.join(os.path.dirname(root), "app"), ignore_errors=True)
    if not os.path.isdir(root):
        return
    keep = os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for name in os.listdir(root):
        path = os.path.join(root, name)
        if os.path.isdir(path) and name != keep:
            shutil.rmtree(path, ignore_errors=True)
