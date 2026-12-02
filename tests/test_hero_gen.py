"""Made-up heroes for advisor evals (tools/hero_gen.py) are valid builds the advisor can report on."""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

from hero_gen import ARCHETYPES, generate, hero  # noqa: E402

from dos2builder import advisor  # noqa: E402
from dos2builder.calc import Rules  # noqa: E402

RULES = Rules()


def test_every_archetype_makes_a_hero_within_the_budgets():
    for seed in range(3):
        for h in generate(RULES, len(ARCHETYPES), seed):
            s = RULES.summary(h)
            assert s.attr_used <= s.attr_total and s.combat_used <= s.combat_total
            assert s.talent_used <= s.talent_total and s.memory_used <= s.memory_total
            assert h.main_weapon() and h.skills
            assert RULES.damage(h).expected > 0
            assert "ур." in h.name                       # says what it is, no real player's name
            assert "растёт от:" in advisor.hero_report(RULES, h)


def test_mistakes_show_up():
    rnd = random.Random(5)
    heroes = [hero(RULES, rnd) for _ in range(60)]
    assert {h.notes for h in heroes} >= {"", "unspent", "wasted", "skill"}
    for h in heroes:
        s = RULES.summary(h)
        if h.notes == "unspent":
            assert s.attr_used < s.attr_total
        if h.notes == "skill" and any(RULES.missing_for_skill(h, RULES.gd.skill_by_id[x]) for x in h.skills):
            assert s.problems
