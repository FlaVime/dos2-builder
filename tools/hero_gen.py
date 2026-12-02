"""Made-up heroes across the whole game, for advisor evals and datasets that don't hang on one player's party.

    python tools/hero_gen.py 12 [--seed 7]       (prints a summary of each hero)

generate() builds valid heroes from archetypes (warriors, rogue, ranger, mages of every school, summoner,
hybrids), at levels 4-20, with points spent inside the game's budgets (calc.Rules), skills whose requirements
are met, free talents, a weapon of the right kind and level, and a few pieces of gear. About a third get a
typical mistake (unspent points, a wasted attribute, a skill they can't use) so the advisor has something to
find. Names say what the hero is ("Маг огня, ур. 12"): nothing comes from a real player.
"""
from __future__ import annotations

import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dos2builder.calc import Rules  # noqa: E402
from dos2builder.gamedata import ATTRIBUTES, CIVIL  # noqa: E402
from dos2builder.model import RACES, Build, Item  # noqa: E402

# name, weapon, off-hand, attribute weights, combat ability priorities (most wanted first), skill schools
ARCHETYPES = [
    ("Воин с двуручником", "sword_2h", "", {"strength": 6, "constitution": 2, "wits": 1, "memory": 1},
     ["warfare", "two_handed", "warfare", "two_handed", "perseverance"], ["warfare", "polymorph"]),
    ("Рыцарь со щитом", "mace_1h", "shield", {"strength": 5, "constitution": 3, "memory": 1, "wits": 1},
     ["warfare", "single_handed", "leadership", "perseverance"], ["warfare", "geomancer"]),
    ("Разбойник с кинжалами", "dagger", "dagger", {"finesse": 6, "wits": 2, "memory": 1, "constitution": 1},
     ["scoundrel", "dual_wielding", "warfare", "scoundrel"], ["scoundrel", "polymorph"]),
    ("Лучник", "bow", "", {"finesse": 6, "wits": 2, "memory": 1, "constitution": 1},
     ["ranged", "huntsman", "warfare", "ranged"], ["huntsman", "warfare"]),
    ("Маг огня", "staff", "", {"intelligence": 6, "memory": 2, "wits": 1, "constitution": 1},
     ["pyrokinetic", "aerotheurge", "pyrokinetic", "hydrosophist"], ["pyrokinetic", "aerotheurge"]),
    ("Маг земли и воды", "wand", "wand", {"intelligence": 6, "memory": 2, "constitution": 2},
     ["geomancer", "hydrosophist", "geomancer"], ["geomancer", "hydrosophist"]),
    ("Некромант", "wand", "shield", {"intelligence": 5, "constitution": 2, "memory": 2, "wits": 1},
     ["necromancer", "geomancer", "necromancer"], ["necromancer", "geomancer"]),
    ("Призыватель", "staff", "", {"constitution": 3, "memory": 3, "intelligence": 2, "wits": 2},
     ["summoning", "summoning", "leadership"], ["summoning", "pyrokinetic"]),
    ("Гибрид: сила и магия", "sword_2h", "", {"strength": 4, "intelligence": 3, "constitution": 2, "memory": 1},
     ["warfare", "aerotheurge", "two_handed", "aerotheurge"], ["warfare", "aerotheurge", "polymorph"]),
    ("Гибрид: лучник и маг", "crossbow", "", {"finesse": 4, "intelligence": 3, "wits": 2, "memory": 1},
     ["ranged", "hydrosophist", "huntsman", "geomancer"], ["huntsman", "hydrosophist", "geomancer"]),
]
WEAPON_SCALE = {"sword_2h": 0.8, "axe_2h": 0.8, "mace_2h": 0.8, "spear": 0.75, "staff": 0.75, "bow": 0.8,
                "crossbow": 0.82, "sword_1h": 0.45, "axe_1h": 0.45, "mace_1h": 0.45, "dagger": 0.4, "wand": 0.35}
GEAR = ["helmet", "chest", "gloves", "amulet", "ring1", "belt"]
RARITY = ["uncommon", "rare", "epic", "legendary"]


def _spread(rnd: random.Random, total: int, weights: dict[str, int], cap: int) -> dict[str, int]:
    """total points over keys by weight, none above cap."""
    out = {k: 0 for k in weights}
    keys = list(weights)
    for _ in range(total):
        open_ = [k for k in keys if out[k] < cap]
        if not open_:
            break
        k = rnd.choices(open_, [weights[x] for x in open_])[0]
        out[k] += 1
    return out


def _weapon(rules: Rules, kind: str, level: int, rnd: random.Random) -> Item:
    il = max(1, level - rnd.randint(0, 2))
    base = rules.level_damage(il) * WEAPON_SCALE[kind]
    lo = max(1, round(base * rnd.uniform(0.9, 1.0)))
    hi = max(lo + 1, round(base * rnd.uniform(1.05, 1.15)))
    from dos2builder.model import WEAPONS
    return Item(kind=kind, level=il, rarity=rnd.choice(RARITY), min=lo, max=hi, damage_type=WEAPONS[kind][3],
                crit_chance=rnd.choice([0, 0, 2, 5]))


def hero(rules: Rules, rnd: random.Random, arch=None, level: int | None = None) -> Build:
    gd = rules.gd
    name, weapon, offhand, attr_w, abil_prio, schools = arch or rnd.choice(ARCHETYPES)
    level = level or rnd.randint(4, 20)
    b = Build(name=f"{name}, ур. {level}", level=level, race=rnd.choice(list(RACES)))
    b.role = "generated"
    mistake = rnd.choice(["", "", "unspent", "wasted", "skill"]) if rnd.random() < 0.35 else ""

    attr_total = rules.attribute_points(level, b)
    spend = attr_total - (rnd.randint(2, 4) if mistake == "unspent" else 0)
    weights = dict(attr_w)
    if mistake == "wasted":   # a few points in an attribute this build never uses
        wrong = rnd.choice([a for a in ATTRIBUTES if a not in attr_w])
        weights[wrong] = 2
    b.attributes = {a: 0 for a in ATTRIBUTES}
    b.attributes.update(_spread(rnd, max(0, spend), weights, rules.attr_cap - rules.attr_base))

    combat_total = rules.combat_points(level, b)
    pw: dict[str, int] = {}
    for i, a in enumerate(abil_prio):
        pw[a] = pw.get(a, 0) + (len(abil_prio) - i)
    b.abilities.update(_spread(rnd, combat_total, pw, rules.combat_cap))
    b.civil.update(_spread(rnd, rules.civil_points(level, b), {c: rnd.randint(1, 3) for c in CIVIL},
                           rules.civil_cap))

    b.equipment["main_hand"] = _weapon(rules, weapon, level, rnd)
    if offhand == "shield":
        b.equipment["off_hand"] = Item(kind="shield", level=level, rarity=rnd.choice(RARITY),
                                       phys_armor=level * 12, magic_armor=level * 6)
    elif offhand:
        b.equipment["off_hand"] = _weapon(rules, offhand, level, rnd)
    main_attr = max(attr_w, key=attr_w.get)
    for slot in rnd.sample(GEAR, rnd.randint(2, 4)):
        bonus = rnd.choice([{main_attr: rnd.randint(1, 2)}, {abil_prio[0]: 1}, {"constitution": 1},
                            {"crit_chance": rnd.choice([2, 3, 5])}])
        b.equipment[slot] = Item(kind={"ring1": "ring"}.get(slot, slot), level=max(1, level - rnd.randint(0, 3)),
                                 rarity=rnd.choice(RARITY), bonuses=bonus)

    # skills of the archetype's schools that the hero can use, no Source skills, while memory lasts
    pool = [s for s in gd.skill_by_id.values() if s["school"] in schools and not s["source"]]
    rnd.shuffle(pool)
    for s in pool:
        if rules.memory_used(b) + s["memory"] > rules.memory_slots(b):
            continue
        if not rules.missing_for_skill(b, s):
            b.skills.append(s["id"])
        if len(b.skills) >= 8:
            break
    if mistake == "skill":   # one skill whose requirements are not met
        bad = [s for s in gd.skill_by_id.values() if s["school"] in schools and rules.missing_for_skill(b, s)
               and s["id"] not in b.skills]
        if bad:
            b.skills.append(rnd.choice(bad)["id"])

    free = list(gd.talent_by_id)
    rnd.shuffle(free)
    for tid in free:
        if len(b.talents) >= rules.talent_points(level):
            break
        if rules.talent_status(b, tid)[0]:
            b.talents.append(tid)
    b.notes = mistake
    return b


def generate(rules: Rules, n: int, seed: int = 1) -> list[Build]:
    """n heroes, every archetype in turn, so a small n still covers the game."""
    rnd = random.Random(seed)
    return [hero(rules, rnd, ARCHETYPES[i % len(ARCHETYPES)]) for i in range(n)]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 10
    seed = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else 1
    rules = Rules()
    for h in generate(rules, n, seed):
        s = rules.summary(h)
        d = rules.damage(h)
        print(f"{h.name:32} {RACES[h.race]:8} атр {s.attr_used}/{s.attr_total} бой {s.combat_used}/{s.combat_total} "
              f"навыков {len(h.skills)} талантов {len(h.talents)} урон {d.expected:.0f} "
              f"ошибка: {h.notes or 'нет'}; проблемы: {len(s.problems)}")
