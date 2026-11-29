"""Skill descriptions with [1], [2] ... filled in the way the game does: damage for the given hero, radii and
boosts from the stats (see tools/desc_params.py)."""
from __future__ import annotations

import re

from . import theme


def damage_text(rules, build, sid: str) -> str:
    sk = rules.gd.skill_by_id.get(sid)
    if not build or not sk:
        return "урон"
    try:
        b2 = build.copy()
        b2.attack, b2.high_ground, b2.backstab = sid, False, False
        d = rules.damage(b2)
    except Exception:   # a skill the damage model does not cover still reads fine
        return "урон"
    kind = f" ({rules.gd.damage_name(sk['damage_type']).lower()})" if sk["damage_type"] else ""
    return f"{d.lo:.0f}–{d.hi:.0f} урона{kind}"


def description(rules, build, sk: dict, color: str = theme.GOLD_HI) -> str:
    params = sk.get("params", [])
    text = sk["desc_ru"]

    def value(m: re.Match) -> str:
        i = int(m.group(1)) - 1
        if i >= len(params):
            return m.group(0)
        p = params[i]
        v = p.get("v", "")
        if p["k"] == "damage":
            v = damage_text(rules, build, p["skill"])
        elif v.endswith(" м") and text[m.end():m.end() + 2] == " м":
            v = v[:-2]   # the description already says "м"
        return f"<span style='color:{color}'>{v}</span>"
    return re.sub(r"\[(\d)\]", value, text).replace("\n", "<br>")
