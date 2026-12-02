"""Hero advisor: a question about the hero, answered by a language model through our code server
(server/worker.js, /advise: Claude Haiku with an Anthropic key on the server, a free Workers AI model without).

The app does the math. hero_report() writes the hero and everything the calculator knows about it (damage of
every attack, what one more point gives, point budgets, problems) as plain text, and the model only explains
those numbers. The API key lives on the server; the app sends only the report and the question.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from . import cloud
from .calc import GOALS, Rules
from .gamedata import ATTRIBUTES, CIVIL, COMBAT_ABILITIES
from .model import RACES, RARITIES, SLOTS, SPECIAL_STATS, Build, special_label, special_value

MAX_QUESTION = 500
MAX_REPORT = 12000

# ready-made questions for the dialog
PRESETS = ["Почему у меня мало урона?", "Куда вложить следующие очки?", "Есть ли в билде ошибки?"]


class AdvisorError(Exception):
    pass


def _fmt(x: float) -> str:
    return f"{x:.0f}" if abs(x) >= 10 else f"{x:.1f}"


def hero_report(rules: Rules, b: Build) -> str:
    """Everything the model needs, in plain Russian text: names as the game shows them, numbers from calc."""
    gd = rules.gd
    lines = [f"Герой: {b.name}, раса {RACES.get(b.race, b.race)}, уровень {b.level}."]

    lines.append("Атрибуты (итог с предметами): " + ", ".join(
        f"{gd.name(a)} {rules.attribute(b, a)}" for a in ATTRIBUTES))
    lines.append("Боевые способности: " + (", ".join(
        f"{gd.name(a)} {rules.ability(b, a)}" for a in COMBAT_ABILITIES if rules.ability(b, a)) or "нет"))
    lines.append("Гражданские: " + (", ".join(
        f"{gd.name(a)} {rules.civil(b, a)}" for a in CIVIL if rules.civil(b, a)) or "нет"))
    talents = [gd.talent_by_id[t]["ru"] for t in b.talents if t in gd.talent_by_id]
    lines.append("Таланты: " + (", ".join(talents) or "нет"))
    skills = [gd.skill_by_id[s]["name_ru"] for s in b.skills if s in gd.skill_by_id]
    lines.append("Навыки: " + (", ".join(skills) or "нет"))

    if b.equipment:
        lines.append("Снаряжение:")
        for slot, it in b.equipment.items():
            rarity = RARITIES.get(it.rarity, (it.rarity,))[0].lower()
            parts = [f"{it.title()} (ур. {it.level}, {rarity})"]
            if it.is_weapon:
                parts.append(f"урон {it.min}-{it.max} {it.damage_type}")
            if it.bonuses:
                parts.append(", ".join(f"{special_label(k)} {special_value(k, v)}" if k in SPECIAL_STATS
                                       else f"{gd.name(k)} {v:+d}" for k, v in it.bonuses.items()))
            if it.effects:
                parts.append(", ".join(it.effects))
            lines.append(f"  {SLOTS.get(slot, (slot,))[0]}: " + "; ".join(parts))
    else:
        lines.append("Снаряжение: ничего не надето.")

    s = rules.summary(b)
    lines.append(f"Очки: атрибуты {s.attr_used}/{s.attr_total}, боевые {s.combat_used}/{s.combat_total}, "
                 f"гражданские {s.civil_used}/{s.civil_total}, таланты {s.talent_used}/{s.talent_total}, "
                 f"память {s.memory_used}/{s.memory_total}.")
    lines.append("Проблемы билда: " + ("; ".join(s.problems) if s.problems else "нет"))
    lines.append(f"Здоровье {rules.max_hp(b):.0f}, инициатива {rules.initiative(b)}.")

    lines.append("Урон по атакам (в среднем с учётом критов; за 1 ОД):")
    attacks = [""] + [sid for sid in b.skills if sid in gd.skill_by_id
                      and (gd.skill_by_id[sid]["damage_multiplier"] or gd.skill_by_id[sid]["uses_weapon"])]
    rows = []
    for sid in attacks:
        t = b.copy()
        t.attack = sid
        d = rules.damage(t)
        sk = gd.skill_by_id.get(sid)
        ap = max(1, sk["ap"]) if sk else 2
        rows.append((d.expected, f"  {d.label}: {_fmt(d.expected)} ({_fmt(d.expected / ap)} за ОД), "
                                 f"обычный удар {d.lo:.0f}-{d.hi:.0f}, крит {d.crit_hit:.0f}, "
                                 f"шанс крита {d.crit_chance:.0f}%"))
    lines += [r for _v, r in sorted(rows, key=lambda r: -r[0])]

    d = rules.damage(b)
    lines.append(f"Выбранная атака «{d.label}»: бонусы, которые складываются: "
                 + (", ".join(f"{n} +{p * 100:.0f}%" for n, p in d.add_parts) or "нет")
                 + (f"; школа {d.school_part[0]} +{d.school_part[1] * 100:.0f}% сверху" if d.school_part else "")
                 + (". " + " ".join(d.notes) if d.notes else "."))

    for goal in ("damage", "crit_hit", "hp"):
        hints = [h for h in rules.next_point_hints(b, goal) if h.gain_pct > 0][:5]
        if hints:
            lines.append(f"Что даст +1 очко (цель «{GOALS[goal]}»), лучшие сверху:")
            lines += [f"  {gd.name(h.key)}: {h.extra}" for h in hints]
    return "\n".join(lines)[:MAX_REPORT]


def available() -> bool:
    return cloud.available()


def ask(rules: Rules, b: Build, question: str, timeout: float = 60) -> str:
    """The advisor's answer (Markdown). Raises AdvisorError with a message for the player."""
    question = (question or "").strip()[:MAX_QUESTION]
    if not question:
        raise AdvisorError("Напишите вопрос")
    if not available():
        raise AdvisorError("Сервер не настроен")
    body = json.dumps({"report": hero_report(rules, b), "question": question}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(cloud.SERVER + "/advise", data=body, method="POST",
                                 headers={"User-Agent": cloud.UA, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise AdvisorError("Советник занят: слишком много вопросов. Подождите немного.") from e
        if e.code == 503:
            raise AdvisorError("Советник сейчас выключен.") from e
        raise AdvisorError(f"Советник ответил ошибкой {e.code}") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise AdvisorError("Нет связи с советником. Проверьте интернет.") from e
    answer = data.get("answer") if isinstance(data, dict) else None
    if not isinstance(answer, str) or not answer.strip():
        raise AdvisorError("Советник не смог ответить. Попробуйте спросить иначе.")
    return answer.strip()
