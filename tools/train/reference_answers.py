"""Reference answers for the hero advisor, written by code from the calculator's numbers.

answer(rules, hero, question) -> Reference(text, facts) or None for a question it has no rule for.
text is a short answer in the advisor's voice (a calm mentor, «ты», straight to the point), built only from
calc.Rules results, so its numbers are always right. facts are the names a good answer must mention (the
strongest attack, the best point), for scoring any model automatically (score()).

These are the training targets for a local model: they come from the project's own calculator, not from
an AI model's output.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from dos2builder.calc import DAMAGE_ABILITY, Rules  # noqa: E402
from dos2builder.gamedata import ATTRIBUTES, COMBAT_ABILITIES  # noqa: E402
from dos2builder.model import Build  # noqa: E402

QUESTIONS = [
    "Почему у меня мало урона?",
    "Куда вложить следующие очки?",
    "Есть ли в билде ошибки?",
    "Какой атакой бить чаще всего?",
    "Стоит ли качать криты?",
    "Нужно ли Восприятие?",
    "Хватит ли мне здоровья?",
]


@dataclass
class Reference:
    text: str
    facts: list[str] = field(default_factory=list)   # names a good answer has to mention
    avoid: list[str] = field(default_factory=list)   # things a good answer must not tell to raise


def _pct(v: float) -> str:
    return f"{v:.1f}"


class _Hero:
    """Everything the answers need, computed once per hero."""

    def __init__(self, rules: Rules, b: Build):
        self.rules, self.b, self.gd = rules, b, rules.gd
        self.s = rules.summary(b)
        sids = [""] + [sid for sid in b.skills if sid in self.gd.skill_by_id
                       and (self.gd.skill_by_id[sid]["damage_multiplier"] or self.gd.skill_by_id[sid]["uses_weapon"])]
        self.attacks = []
        for sid in sids:
            t = b.copy()
            t.attack = sid
            d = rules.damage(t)
            sk = self.gd.skill_by_id.get(sid)
            ap = max(1, sk["ap"]) if sk else 2
            self.attacks.append((d, sid, ap, t))
        self.attacks.sort(key=lambda a: -a[0].expected)
        self.main = self.attacks[0]
        self.hints = [h for h in rules.next_point_hints(self.main[3], "damage") if h.gain_pct > 0]
        self.free_attr = self.s.attr_total - self.s.attr_used
        self.free_combat = self.s.combat_total - self.s.combat_used

    def name(self, key: str) -> str:
        return self.gd.name(key)

    def best(self, kind: str):
        return next((h for h in self.hints if h.kind == kind), None)

    def grows_from(self, d) -> list[str]:
        names = [n for n, _p in d.add_parts]
        if d.school_part:
            names.append(d.school_part[0])
        elif d.damage_type in DAMAGE_ABILITY:
            names.append(self.name(DAMAGE_ABILITY[d.damage_type]))
        return names

    def used_attributes(self) -> set[str]:
        """Attributes some attack grows from, plus the ones every build uses."""
        used = {"constitution", "memory", "wits"}
        names = {self.name(a): a for a in ATTRIBUTES}
        for d, *_ in self.attacks:
            for n in self.grows_from(d):
                if n in names:
                    used.add(names[n])
        return used


def _why_low(h: _Hero) -> Reference:
    d, _sid, ap, _t = h.main
    lines = [f"Твоя сильнейшая атака «{d.label}»: {d.expected:.0f} урона в среднем, {d.expected / ap:.0f} за ОД. "
             f"Она растёт от: {', '.join(h.grows_from(d))}."]
    facts = [d.label]
    best = h.hints[0] if h.hints else None
    if best:
        lines.append(f"Сильнее всего её поднимет **{h.name(best.key)}**: +{_pct(best.gain_pct)}% урона за очко.")
        facts.append(h.name(best.key))
    if d.crit_multiplier and d.crit_chance < 10:
        lines.append(f"Шанс крита у неё всего {d.crit_chance:.0f}%, так что криты почти не помогают.")
    elif not d.crit_multiplier:
        lines.append("Эта атака не критует, поэтому Восприятие ей урона не добавит.")
    free = h.free_attr + h.free_combat
    if free > 0:
        lines.append(f"Ещё у тебя {free} свободных очков: вложи их, это самый быстрый рост урона.")
    return Reference(" ".join(lines), facts)


def _where_points(h: _Hero) -> Reference:
    lines, facts = [], []
    attr, abil = h.best("attribute"), h.best("ability")
    d = h.main[0]
    if abil:
        lines.append(f"Боевую способность вкладывай в **{h.name(abil.key)}**: {abil.extra} для атаки «{d.label}».")
        facts.append(h.name(abil.key))
    if attr:
        lines.append(f"Атрибут: **{h.name(attr.key)}**, {attr.extra}.")
        facts.append(h.name(attr.key))
    hp = next((x for x in h.rules.next_point_hints(h.b, "hp") if x.gain_pct > 0), None)
    if hp:
        lines.append(f"Если тебя часто убивают, {h.name(hp.key)} даёт +{hp.gain_pct:.0f} здоровья за очко.")
    if h.free_attr + h.free_combat == 0:
        lines.insert(0, "Свободных очков сейчас нет, это план на следующий уровень.")
    return Reference(" ".join(lines) or "Все очки упёрлись в потолки, вкладывать некуда.", facts)


def _mistakes(h: _Hero) -> Reference:
    found, facts = [], []
    found += h.s.problems
    if h.free_attr > 0:
        found.append(f"не потрачено {h.free_attr} очков атрибутов")
    if h.free_combat > 0:
        found.append(f"не потрачено {h.free_combat} очков боевых способностей")
    wasted = [a for a in ATTRIBUTES if h.b.attributes.get(a, 0) >= 3 and a not in h.used_attributes()]
    for a in wasted:
        found.append(f"{h.b.attributes[a]} очков в {h.name(a)}, а ни одна твоя атака от неё не растёт")
        facts.append(h.name(a))
    if not found:
        return Reference(f"Ошибок нет: очки потрачены, требования навыков выполнены. Главная атака «{h.main[0].label}» "
                         f"растёт от того, во что ты вкладывал.", [h.main[0].label])
    return Reference("Вижу такое: " + "; ".join(found) + ".", facts)


def _which_attack(h: _Hero) -> Reference:
    d, _sid, ap, _t = h.main
    per_ap = max(h.attacks, key=lambda a: a[0].expected / a[2])
    text = f"Бей «{d.label}»: {d.expected:.0f} урона в среднем, больше всех остальных атак."
    if per_ap[1] != h.main[1]:
        text += (f" Если ОД мало, выгоднее «{per_ap[0].label}»: {per_ap[0].expected / per_ap[2]:.0f} за ОД "
                 f"против {d.expected / ap:.0f}.")
    if len(h.attacks) > 1:
        second = h.attacks[1][0]
        text += f" Следом идёт «{second.label}» ({second.expected:.0f})."
    return Reference(text, [d.label])


def _crits(h: _Hero) -> Reference:
    d = h.main[0]
    if not d.crit_multiplier:
        return Reference(f"Для атаки «{d.label}» нет: она не критует. Заклинания критуют только с талантом «Первозданная "
                         f"магия» и с оружием в руке. Вкладывай в то, от чего она растёт: "
                         f"{', '.join(h.grows_from(d))}.", [d.label], ["Восприятие"])
    wits = next((x for x in h.hints if x.key == "wits"), None)
    best = h.hints[0] if h.hints else None
    text = f"Шанс крита у атаки «{d.label}» {d.crit_chance:.0f}%, удар крита {d.crit_hit:.0f}."
    if best and wits and best.key != "wits":
        text += (f" Очко Восприятия даст +{_pct(wits.gain_pct)}% среднего урона, а {h.name(best.key)}: "
                 f"+{_pct(best.gain_pct)}%. Пока выгоднее {h.name(best.key)}.")
        return Reference(text, [h.name(best.key)])
    return Reference(text + " Восприятие сейчас лучший рост урона, так что криты качать стоит.", ["Восприятие"])


def _wits(h: _Hero) -> Reference:
    ref = _crits(h)
    return Reference(ref.text + " Ещё Восприятие даёт +1 к инициативе за очко.", ref.facts, ref.avoid)


def _health(h: _Hero) -> Reference:
    hp = h.rules.max_hp(h.b)
    con = next((x for x in h.rules.next_point_hints(h.b, "hp") if x.key == "constitution"), None)
    text = f"У тебя {hp:.0f} здоровья на {h.b.level} уровне."
    if con:
        text += f" Очко Телосложения даёт +{con.gain_pct:.0f}."
    text += (" Хватит ли, зависит от брони и позиции: если тебя убивают раньше, чем падает броня, "
             "поднимай Телосложение и броню в снаряжении.")
    return Reference(text, ["Телосложение"])


_RULES = {
    QUESTIONS[0]: _why_low, QUESTIONS[1]: _where_points, QUESTIONS[2]: _mistakes, QUESTIONS[3]: _which_attack,
    QUESTIONS[4]: _crits, QUESTIONS[5]: _wits, QUESTIONS[6]: _health,
}


def answer(rules: Rules, b: Build, question: str) -> Reference | None:
    rule = _RULES.get(question)
    return rule(_Hero(rules, b)) if rule else None


_RAISE = r"(подними|поднимай|подниму|вкладывай|вложи|качай|прокачай|повышай|повысь)[^.\n]{0,25}"


def score(ref: Reference, text: str) -> float:
    """1.0 when the answer names every fact and tells to raise nothing it should avoid; 0 for an empty answer."""
    if not text.strip():
        return 0.0
    low = text.lower().replace("*", "")
    hit = sum(1 for f in ref.facts if f.lower() in low) / len(ref.facts) if ref.facts else 1.0
    bad = any(re.search(_RAISE + re.escape(a.lower()[:-1]), low) for a in ref.avoid)   # any word ending
    return round(hit * (0.5 if bad else 1.0), 2)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    from dos2builder.profiles import ProfileStore
    rules = Rules()
    for b in ProfileStore().load_all()[:2]:
        for q in QUESTIONS:
            r = answer(rules, b, q)
            print(f"## {b.name} | {q}\n{r.text}\n   facts: {r.facts} avoid: {r.avoid}\n")
