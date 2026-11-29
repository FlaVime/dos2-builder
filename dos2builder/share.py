"""Share a hero as a short text code (to paste in a chat) or as a .dos2hero file."""
from __future__ import annotations

import base64
import json
import uuid
import zlib

from .model import Build

PREFIX = "DOS2B1:"
FILE_EXT = ".dos2hero"


def encode(b: Build) -> str:
    d = b.to_dict()
    d.pop("id", None)
    raw = json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return PREFIX + base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode("ascii").rstrip("=")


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
    b = Build.from_dict(d)
    b.id = uuid.uuid4().hex[:12]
    return b
