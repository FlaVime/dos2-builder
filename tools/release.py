"""Publish an app update: the code, not the exe.

    set GITHUB_TOKEN=...            (fine-grained token, this repo, Contents: Read and write)
    python tools/release.py notes.md

Packs dos2builder/*.py, data/game/*.json and the mod .pak (dist/, from tools/build_mod.py) into
DOS2Builder-patch-r<NEEDS_RUNTIME>.zip, tags the current commit v<__version__>, pushes the tag and
creates a GitHub release with the zip attached. Running apps see it on their next start and update
with one click (dos2builder/updater.py). No game art goes into the zip.

The zip is signed with the release key in %USERPROFILE%/.dos2builder/release_key.hex (Ed25519 seed, hex).
It never goes into the repo; keep a backup: without it no app will accept a new update.
GITHUB_TOKEN is taken from the environment, or from the user's registry environment (setx) if the
current terminal started before it was set.

Before running: bump __version__ in dos2builder/__init__.py, commit and push.
Before publishing, the script checks (and stops on failure) that:
  - the tests pass here (pytest);
  - the commit is pushed to origin/master;
  - the GitHub Actions run for this commit (.github/workflows/tests.yml) has passed.
`--dry-run` only builds the zip in dist/, no checks.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import subprocess
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from dos2builder import NEEDS_RUNTIME, __version__, sign  # noqa: E402
from dos2builder.mod_install import PAK_NAME  # noqa: E402
from dos2builder.updater import PUBLIC_KEY, REPO  # noqa: E402

KEY_PATH = os.path.join(os.path.expanduser("~"), ".dos2builder", "release_key.hex")


def sign_zip(path: str) -> str:
    with open(KEY_PATH, encoding="ascii") as f:
        secret = bytes.fromhex(f.read().strip())
    if sign.public_key(secret) != PUBLIC_KEY:
        raise SystemExit("release_key.hex does not match updater.PUBLIC_KEY")
    with open(path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    sig = sign.sign(secret, sign.patch_message(__version__, digest))
    assert sign.verify(PUBLIC_KEY, sign.patch_message(__version__, digest), sig)
    with open(path + ".sig", "w", encoding="ascii") as f:
        f.write(sig.hex())
    return path + ".sig"


def token() -> str:
    t = os.environ.get("GITHUB_TOKEN", "").strip()
    if not t and sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                t = str(winreg.QueryValueEx(k, "GITHUB_TOKEN")[0]).strip()
        except OSError:
            pass
    return t


def build_zip(out: str = "") -> str:
    """The patch zip (tests/test_smoke.py builds one in a temp folder and starts the app from it)."""
    out = out or os.path.join(ROOT, "dist", f"DOS2Builder-patch-r{NEEDS_RUNTIME}.zip")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    files = [p for p in glob.glob(os.path.join(ROOT, "dos2builder", "**", "*.py"), recursive=True)]
    files += glob.glob(os.path.join(ROOT, "data", "game", "*.json"))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(files):
            z.write(p, os.path.relpath(p, ROOT).replace("\\", "/"))
        pak = os.path.join(ROOT, "dist", PAK_NAME)
        if os.path.exists(pak):
            z.write(pak, f"mod/{PAK_NAME}")
        else:
            print(f"warning: no dist/{PAK_NAME}, the update keeps the mod from the exe")
        z.writestr("patch.json", json.dumps({"version": __version__, "runtime": NEEDS_RUNTIME}))
    return out


def api(url: str, token: str, data: bytes, content_type: str = "application/json") -> dict:
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "Content-Type": content_type, "User-Agent": "DOS2Builder-release"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def get_json(url: str, token: str) -> dict:
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "User-Agent": "DOS2Builder-release"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def preflight(tok: str) -> str:
    """Why this commit can't be released, or "" when it can."""
    print("Running the tests...")
    if subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT).returncode != 0:
        return "The tests failed: fix them first."
    if git("fetch", "-q", "origin").returncode != 0:
        return "Could not fetch origin: check the connection."
    sha = git("rev-parse", "HEAD").stdout.strip()
    if git("merge-base", "--is-ancestor", sha, "origin/master").returncode != 0:
        return "This commit is not in origin/master: merge it and push first."
    runs = get_json(f"https://api.github.com/repos/{REPO}/commits/{sha}/check-runs", tok).get("check_runs") or []
    if not runs:
        return "GitHub has no test run for this commit yet: wait a minute and try again."
    if any(r.get("status") != "completed" for r in runs):
        return "GitHub is still testing this commit: wait until it finishes."
    bad = [r.get("name") or "?" for r in runs if r.get("conclusion") not in ("success", "skipped", "neutral")]
    if bad:
        return f"GitHub tests failed for this commit ({', '.join(bad)}): see the Actions tab."
    return ""


def main() -> int:
    zpath = build_zip()
    spath = sign_zip(zpath)
    print(f"{os.path.basename(zpath)}: {os.path.getsize(zpath) / 1024:.0f} KB, version {__version__}, signed")
    if "--dry-run" in sys.argv:
        return 0
    tok = token()
    if not tok:
        print("Set GITHUB_TOKEN first.")
        return 1
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    notes = ""
    if args:
        with open(args[0], encoding="utf-8") as f:
            notes = f.read()
    tag = f"v{__version__}"
    if subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"], cwd=ROOT,
                      capture_output=True).returncode == 0:
        print(f"Tag {tag} already exists: bump __version__ in dos2builder/__init__.py.")
        return 1
    if git("status", "--porcelain", "dos2builder", "data/game").stdout.strip():
        print("Uncommitted changes in dos2builder/ or data/game: commit them first.")
        return 1
    problem = preflight(tok)
    if problem:
        print(problem)
        return 1
    subprocess.run(["git", "tag", tag], cwd=ROOT, check=True)
    subprocess.run(["git", "push", "origin", tag], cwd=ROOT, check=True)
    rel = api(f"https://api.github.com/repos/{REPO}/releases", tok,
              json.dumps({"tag_name": tag, "name": f"DOS2 Builder {__version__}", "body": notes,
                         "make_latest": "true"}).encode())
    base = rel["upload_url"].split("{")[0]
    for path, kind in ((spath, "text/plain"), (zpath, "application/zip")):   # the signature first
        with open(path, "rb") as f:
            api(f"{base}?name={os.path.basename(path)}", tok, f.read(), kind)
    print(f"Released {tag}: {rel['html_url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
