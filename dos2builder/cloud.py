"""Short hero codes: six digits («482 917») instead of a 2000-character code.

The hero goes to our own small server (server/worker.js on Cloudflare Workers, deployed by
tools/deploy_worker.py) and comes back by its code. A code lives 90 days; the same hero gets the same code.
Only the hero's data travels (name, points, skills, items), nothing about the computer or the player.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

from . import share
from .model import Build

SERVER = "https://dos2b-heroes.flame2041.workers.dev"   # written by tools/deploy_worker.py
UA = "DOS2Builder"
CODE_RE = re.compile(r"^\d{6}$")


class CodeError(Exception):
    pass


def available() -> bool:
    return bool(SERVER)


def normalize(text: str) -> str:
    """«482 917», «482-917», «48 29 17» -> «482917» (as the server does): only the digits count."""
    return "".join(re.findall(r"\d", text or ""))


def looks_like_code(text: str) -> bool:
    """Six digits with nothing but spaces, dashes or dots between them."""
    t = (text or "").strip()
    return bool(CODE_RE.match(normalize(t))) and not re.search(r"[^\d\s.\-·]", t)


def pretty(code: str) -> str:
    """How a code is shown and read aloud: 482 917."""
    d = normalize(code)
    return f"{d[:3]} {d[3:]}" if len(d) == 6 else d


def _open(req: urllib.request.Request, timeout: float):
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise CodeError("Такого кода нет. Проверьте цифры; код живёт 90 дней.") from e
        if e.code == 429:   # the server's per-IP limit (server/worker.js)
            raise CodeError("Слишком много запросов к серверу кодов. Подождите минуту.") from e
        raise CodeError(f"Сервер кодов ответил ошибкой {e.code}") from e
    except (urllib.error.URLError, OSError) as e:
        raise CodeError("Нет связи с сервером кодов. Проверьте интернет.") from e


def upload(b: Build, timeout: float = 15) -> str:
    """Send the hero, get its short code."""
    if not available():
        raise CodeError("Сервер кодов не настроен")
    req = urllib.request.Request(SERVER + "/hero", data=share.encode(b).encode("ascii"), method="POST",
                                 headers={"User-Agent": UA, "Content-Type": "text/plain"})
    with _open(req, timeout) as r:
        code = json.load(r).get("code") or ""
    if not CODE_RE.match(code):
        raise CodeError("Сервер кодов вернул что-то странное")
    return code


def fetch(code: str, timeout: float = 15, retries: int = 2, pause: float = 3) -> Build:
    """The hero behind a short code. A code made seconds ago may not have reached every Cloudflare server
    yet (their storage spreads a new entry within about a minute): "no such code" is asked again twice."""
    import time
    if not available():
        raise CodeError("Сервер кодов не настроен")
    req = urllib.request.Request(SERVER + "/hero/" + urllib.parse.quote(normalize(code)),
                                 headers={"User-Agent": UA})
    for attempt in range(retries + 1):
        try:
            with _open(req, timeout) as r:
                text = r.read(64 * 1024).decode("ascii", "replace")
            break
        except CodeError as e:
            if attempt == retries or not str(e).startswith("Такого кода нет"):
                raise
            time.sleep(pause)
    try:
        return share.decode(text)
    except ValueError as e:
        raise CodeError("Герой по этому коду повреждён") from e
