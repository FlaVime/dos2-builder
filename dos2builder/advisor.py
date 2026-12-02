"""Hero advisor: a question about the hero, answered by a language model through our code server
(server/worker.js, /advise: Claude Haiku with an Anthropic key on the server, a free Workers AI model without).

The app does the math. hero_report() writes the hero and everything the calculator knows about it (damage of
every attack, what one more point gives, point budgets, problems) as plain text, and the model only explains
those numbers. The API key lives on the server; the app sends only the report and the question.
"""
from __future__ import annotations

import json
import random
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from . import cloud
from .calc import DAMAGE_ABILITY, GOALS, Rules
from .gamedata import ATTRIBUTES, CIVIL, COMBAT_ABILITIES
from .model import RACES, RARITIES, SLOTS, SPECIAL_STATS, Build, special_label, special_value
from .rules_text import rules_reference

MAX_QUESTION = 500
MAX_REPORT = 12000

# ready-made questions for the dialog
PRESETS = ["Почему у меня мало урона?", "Куда вложить следующие очки?", "Есть ли в билде ошибки?"]

# what the dialog offers to click: a few at a time, the ones that fit this hero first (suggestions)
POOL = PRESETS + [
    "Какой атакой бить чаще всего?",
    "Стоит ли качать криты?",
    "Хватит ли мне здоровья?",
    "Подходит ли снаряжение под билд?",
    "Какой талант взять следующим?",
    "Что качать к следующему уровню?",
    "Какая школа у меня сильнее?",
    "Нужно ли Восприятие?",
    "Хватает ли ячеек памяти?",
    "Как поднять инициативу?",
    "Что делать с гражданскими очками?",
    "Как играть этим героем в бою?",
]

# the hidden question: asked about the easter egg, the knight tells how to open it, without the server
_EASTER_RE = re.compile(r"пасхал|секрет|easter|конами|konami", re.I)
EASTER_ANSWER = (
    "Тише, это между нами. Набери на клавиатуре старый код героев: **↑ ↑ ↓ ↓ ← → ← → B A**.\n\n"
    "Тогда я пройду по карте Ривеллона от Форта Радости до Аркса.")


def is_easter_question(question: str) -> bool:
    return bool(_EASTER_RE.search(question or ""))


def suggestions(rules: Rules, b: Build, n: int = 3, seed: int | None = None) -> list[str]:
    """n questions to offer: first those this hero's numbers call for, the rest at random from POOL."""
    s = rules.summary(b)
    fit = []
    if s.problems:
        fit.append("Есть ли в билде ошибки?")
    if (s.attr_total - s.attr_used) + (s.combat_total - s.combat_used) > 0:
        fit.append("Куда вложить следующие очки?")
    if s.talent_total > s.talent_used:
        fit.append("Какой талант взять следующим?")
    if s.memory_used > s.memory_total:
        fit.append("Хватает ли ячеек памяти?")
    d = rules.damage(b)
    if d.crit_multiplier and d.crit_chance < 10:
        fit.append("Стоит ли качать криты?")
    rnd = random.Random(seed)
    rest = [q for q in POOL if q not in fit]
    rnd.shuffle(rest)
    rnd.shuffle(fit)
    return (fit[:max(1, n - 1)] + rest)[:n] if fit else rest[:n]


class AdvisorError(Exception):
    pass


def _fmt(x: float) -> str:
    return f"{x:.0f}" if abs(x) >= 10 else f"{x:.1f}"


def _short(text: str, limit: int = 240) -> str:
    """A description cut at a sentence end near the limit, so the report stays small."""
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text or "нет описания"
    cut = text.rfind(". ", 0, limit)
    return text[:cut + 1] if cut > 40 else text[:limit].rstrip() + "…"


def _sources(gd, d) -> str:
    """What an attack's damage grows from: bonuses that add up (attribute, weapon ability, items), then the school.
    Zeros too: "Интеллект +0%" still tells that the attack grows from Intelligence."""
    parts = [f"{n} +{p * 100:.0f}%" for n, p in d.add_parts]
    school = d.school_part
    if not school and d.damage_type in DAMAGE_ABILITY:   # no points in the school yet
        school = (gd.name(DAMAGE_ABILITY[d.damage_type]), 0.0)
    if school:
        parts.append(f"{school[0]} +{school[1] * 100:.0f}% (школа, умножает сверху)")
    return ", ".join(parts) or "нет бонусов"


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
    # what talents do, from the game's own descriptions: the model must not guess what «Одинокий Волк» gives
    mine = [gd.talent_by_id[t] for t in b.talents if t in gd.talent_by_id]
    if mine:
        lines.append("Таланты героя:")
        lines += [f"  {t['ru']}: {_short(t.get('desc_ru', ''))}" for t in mine]
    else:
        lines.append("Таланты героя: нет")
    if rules.talent_points(b.level) > len(b.talents):   # a free talent point: what it can be spent on
        free = [t for tid, t in gd.talent_by_id.items() if tid not in b.talents and rules.talent_status(b, tid)[0]]
        if free:
            lines.append("Таланты, которые можно взять сейчас:")
            lines += [f"  {t['ru']}: {_short(t.get('desc_ru', ''))}" for t in free]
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

    lines.append("Урон по атакам (в среднем с учётом критов; за 1 ОД; от чего растёт):")
    attacks = [""] + [sid for sid in b.skills if sid in gd.skill_by_id
                      and (gd.skill_by_id[sid]["damage_multiplier"] or gd.skill_by_id[sid]["uses_weapon"])]
    rows = []
    for sid in attacks:
        t = b.copy()
        t.attack = sid
        d = rules.damage(t)
        sk = gd.skill_by_id.get(sid)
        ap = max(1, sk["ap"]) if sk else 2
        rows.append((d.expected, sid, d.uses_weapon,
                     f"  {d.label}: {_fmt(d.expected)} ({_fmt(d.expected / ap)} за ОД), "
                     f"обычный удар {d.lo:.0f}-{d.hi:.0f}, крит {d.crit_hit:.0f}, "
                     f"шанс крита {d.crit_chance:.0f}%; растёт от: {_sources(gd, d)}"))
    rows.sort(key=lambda r: -r[0])
    lines += [r[3] for r in rows]

    # what one more point gives, for the hero's strongest weapon attack and strongest spell: not for the attack
    # picked in the app (usually the basic one), or a mage gets "raise Two-Handed" because of the staff
    mains = []
    for weapon in (True, False):
        best = next((r for r in rows if r[2] == weapon and r[0] > 0), None)
        if best:
            mains.append(best)
    mains = [r[1] for r in sorted(mains, key=lambda r: -r[0])]   # the stronger one first
    for sid in mains:
        t = b.copy()
        t.attack = sid
        label = rules.damage(t).label
        for goal in ("damage", "crit_hit"):
            hints = [h for h in rules.next_point_hints(t, goal) if h.gain_pct > 0][:5]
            if hints:
                lines.append(f"Что даст +1 очко для атаки «{label}» (цель «{GOALS[goal]}»), лучшие сверху:")
                lines += [f"  {gd.name(h.key)}: {h.extra}" for h in hints]
    hp = [h for h in rules.next_point_hints(b, "hp") if h.gain_pct > 0][:3]
    if hp:
        lines.append("Что даст +1 очко для здоровья:")
        lines += [f"  {gd.name(h.key)}: {h.extra}" for h in hp]
    lines += rules_reference(gd)   # last: if the report ever hits MAX_REPORT, the hero's own numbers stay
    return "\n".join(lines)[:MAX_REPORT]


def available() -> bool:
    return cloud.available()


@dataclass
class Answer:
    text: str        # Markdown
    id: str          # for vote(); "" if the server gave none
    model: str       # the model that answered
    cached: bool     # the same question about the same hero was answered before
    thinking: bool = False   # answered in the «мудрец» mode


def _http_error(e: urllib.error.HTTPError) -> AdvisorError:
    if e.code == 429:
        return AdvisorError("Советник занят: слишком много вопросов. Подождите немного.")
    if e.code == 503:
        return AdvisorError("Советник сейчас выключен.")
    return AdvisorError(f"Советник ответил ошибкой {e.code}")


def ask(rules: Rules, b: Build, question: str, on_text=None, thinking: bool = False, timeout: float = 120) -> Answer:
    """Ask the advisor. The answer streams in: on_text(text so far) after every piece (from this thread).
    Raises AdvisorError with a message for the player."""
    question = (question or "").strip()[:MAX_QUESTION]
    if not question:
        raise AdvisorError("Напишите вопрос")
    if not available():
        raise AdvisorError("Сервер не настроен")
    # thinking: the «мудрец» mode, the model thinks before it answers (slower)
    body = json.dumps({"report": hero_report(rules, b), "question": question, "thinking": bool(thinking)},
                      ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(cloud.SERVER + "/advise", data=body, method="POST",
                                 headers={"User-Agent": cloud.UA, "Content-Type": "application/json"})
    text, end = "", None
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            for raw in r:   # NDJSON: {"t": piece}..., then {"done": ...} or {"error": ...}
                try:
                    msg = json.loads(raw.decode("utf-8"))
                except ValueError:
                    continue
                if not isinstance(msg, dict):
                    continue
                if isinstance(msg.get("t"), str):
                    text += msg["t"]
                    if on_text:
                        on_text(text)
                elif msg.get("done") or msg.get("error"):
                    end = msg
                    break
    except urllib.error.HTTPError as e:
        raise _http_error(e) from e
    except (urllib.error.URLError, OSError) as e:
        raise AdvisorError("Нет связи с советником. Проверьте интернет.") from e
    if not end or end.get("error") or not text.strip():
        if end and end.get("error") == "refused":
            raise AdvisorError("Советник не стал отвечать на этот вопрос. Спросите иначе.")
        raise AdvisorError("Советник не смог ответить. Попробуйте ещё раз.")
    return Answer(text.strip(), str(end.get("id") or ""), str(end.get("model") or ""), bool(end.get("cached")),
                  bool(end.get("thinking")))


def vote(answer_id: str, up: bool, source: str = "player", timeout: float = 15) -> None:
    """👍 or 👎 for an answer. The server keeps the rated example to compare models and improve the advisor."""
    if not answer_id:
        raise AdvisorError("Этот ответ нельзя оценить")
    body = json.dumps({"id": answer_id, "vote": "up" if up else "down", "source": source}).encode("utf-8")
    req = urllib.request.Request(cloud.SERVER + "/feedback", data=body, method="POST",
                                 headers={"User-Agent": cloud.UA, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout):
            pass
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise AdvisorError("Ответ уже устарел, оценку не сохранить") from e
        raise _http_error(e) from e
    except (urllib.error.URLError, OSError) as e:
        raise AdvisorError("Нет связи с советником. Проверьте интернет.") from e
