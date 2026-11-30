"""Share a hero as a short text code (to paste in a chat) or as a .dos2hero file."""
from __future__ import annotations

import base64
import json
import uuid
import zlib

from .model import Build

PREFIX = "DOS2B1:"
FILE_EXT = ".dos2hero"


# Not sent: the local id, and the co-op owner (a player's name has no use on another computer and would sit
# on the code server for 90 days).
PRIVATE = ("id", "owner")


def encode(b: Build) -> str:
    d = b.to_dict()
    for k in PRIVATE:
        d.pop(k, None)
    raw = json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return PREFIX + base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode("ascii").rstrip("=")


def message(b: Build) -> str:
    """What goes to the clipboard: a line a person can read, then the code. The friend copies the whole
    message from the chat; the app finds the code in it by itself."""
    return f"Герой «{b.name}», {b.level} уровень, для DOS2 Builder. Скопируйте это сообщение и откройте программу.\n" \
           + encode(b)


def find(text: str) -> bool:
    return PREFIX in (text or "")


def _inflate(raw: bytes) -> bytes:
    """zlib with a size cap: a code from chat can't blow up into gigabytes."""
    z = zlib.decompressobj()
    out = z.decompress(raw, 1 << 20)
    if z.unconsumed_tail:
        raise ValueError("код героя слишком большой")
    return out


def decode(text: str) -> Build:
    """Accepts a code (spaces and line breaks are ignored) or the JSON of a .dos2hero file."""
    text = text.strip()
    if text.startswith("{"):
        d = json.loads(text)
    else:
        start = text.find(PREFIX)
        if start < 0:
            raise ValueError("Это не код героя: он должен начинаться с DOS2B1:")
        body = "".join(text[start + len(PREFIX):].split())
        body += "=" * (-len(body) % 4)
        try:
            d = json.loads(_inflate(base64.urlsafe_b64decode(body)).decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            raise ValueError("Код повреждён: возможно, он скопирован не целиком") from e
    b = Build.from_dict(clean(d))
    b.id = uuid.uuid4().hex[:12]
    return b


# ---------- a hero from someone else is data to check, not to trust ----------------------------------------
# Every field must have the type of its default; anything else is dropped. A crafted code can then neither
# crash the app (a string where a number goes) nor bloat it (huge lists or texts): the hero is saved to disk,
# and a broken one would break every start.
_MAX_TEXT, _MAX_ITEMS = 2000, 400


def _like(template, v):
    if isinstance(template, bool):
        return v if isinstance(v, bool) else template
    if isinstance(template, int):
        return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 10 ** 6 else template
    if isinstance(template, float):
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 10 ** 6 else template
    if isinstance(template, str):
        return v[:_MAX_TEXT] if isinstance(v, str) else template
    if isinstance(template, list):
        return [x[:200] for x in v if isinstance(x, str)][:_MAX_ITEMS] if isinstance(v, list) else template
    return template


def _numbers(v) -> dict:
    """{name: number}: points, bonuses."""
    if not isinstance(v, dict):
        return {}
    return {str(k)[:60]: int(x) for k, x in list(v.items())[:_MAX_ITEMS]
            if isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) < 10 ** 6}


def _item(v) -> dict | None:
    from .model import Item
    if not isinstance(v, dict) or not isinstance(v.get("kind"), str):
        return None
    tmpl = Item(kind="")
    out = {}
    for f in Item.__dataclass_fields__:
        if f not in v:
            continue
        if f == "bonuses":
            out[f] = _numbers(v[f])
        elif f == "extra_damage":
            ed = v[f] if isinstance(v[f], dict) else {}
            out[f] = {str(k)[:30]: [int(x) for x in r[:2]] for k, r in list(ed.items())[:10]
                      if isinstance(r, list) and len(r) >= 2 and all(isinstance(x, int) and abs(x) < 10 ** 6
                                                                    for x in r[:2])}
        else:
            out[f] = _like(getattr(tmpl, f), v[f])
    return out


def clean(d) -> dict:
    """Only known fields of the types the app expects."""
    if not isinstance(d, dict):
        raise ValueError("Это не герой")
    tmpl = Build()
    out = {}
    for k, v in d.items():
        if k in PRIVATE or not hasattr(tmpl, k) or k == "gear":
            continue
        if k in ("attributes", "abilities", "civil", "extra_attributes"):
            out[k] = _numbers(v)
        elif k == "equipment":
            eq = v if isinstance(v, dict) else {}
            items = {str(slot)[:30]: _item(it) for slot, it in list(eq.items())[:20]}
            out[k] = {slot: it for slot, it in items.items() if it}
        elif k == "game_base":
            out[k] = {f: (_numbers(x) if isinstance(x, dict) else _like([], x))
                      for f, x in v.items() if f in ("attributes", "abilities", "civil", "talents")} \
                if isinstance(v, dict) else {}
        elif k == "weapon":   # an old format, rebuilt by Build.from_dict
            out[k] = {f: _like(t, v.get(f)) for f, t in (("type", ""), ("min", 0), ("max", 0),
                                                          ("damage_type", ""), ("crit_chance", 0),
                                                          ("offhand", ""))} if isinstance(v, dict) else None
            if not out[k]:
                out.pop(k)
        else:
            out[k] = _like(getattr(tmpl, k), v)
    return out
