import math

import pytest

from dos2builder.calc import Rules
from dos2builder.model import Build, Item


@pytest.fixture(scope="module")
def rules():
    return Rules()


def test_point_budgets(rules):
    assert rules.attribute_points(1) == 3
    assert rules.attribute_points(10) == 21
    assert rules.combat_points(1) == 2
    assert rules.combat_points(20) == 21
    assert rules.talent_levels()[:5] == [1, 3, 8, 13, 18]
    assert rules.talent_points(18) == 5
    # from real saves: level 3 -> 2, 6 -> 3, 10 -> 4, 14 -> 5, 16 -> 5
    assert [rules.civil_points(lv) for lv in (1, 3, 5, 6, 9, 10, 13, 14, 16)] == [1, 2, 2, 3, 3, 4, 4, 5, 5]


def test_bonus_talents_and_polymorph(rules):
    b = Build(talents=["all_skilled_up", "bigger_and_better"])
    b.abilities["polymorph"] = 2
    assert rules.combat_points(1, b) == 3
    assert rules.attribute_points(1, b) == 3 + 2 + 2


def test_budgets_match_saves(rules):
    """Real party members (tools/inspect_saves.py): (level, attribute, combat) budgets without bonuses."""
    for level, attr, combat in [(3, 7, 4), (5, 11, 6), (6, 13, 7), (8, 17, 9), (10, 21, 11), (14, 29, 15),
                                (16, 33, 17)]:
        assert rules.attribute_points(level) == attr
        assert rules.combat_points(level) == combat
    assert rules.talent_points(16) == 4


def test_memory_matches_saves(rules):
    """Real party members whose memory was completely full: (level, Memory, Mnemonic, slots)."""
    cases = [(6, 10, False, 6), (8, 10, False, 7), (8, 15, True, 15), (8, 12, False, 9), (10, 13, False, 11),
             (10, 14, False, 12), (12, 18, False, 17), (12, 14, False, 13), (14, 13, False, 13),
             (14, 18, False, 18), (16, 21, True, 25), (16, 14, False, 15), (16, 17, False, 18)]
    for level, memory, mnemonic, slots in cases:
        b = Build(level=level, talents=["mnemonic"] if mnemonic else [])
        b.attributes["memory"] = memory - 10
        assert rules.memory_slots(b) == slots, (level, memory, mnemonic)


def test_memory(rules):
    b = Build(level=1)
    assert rules.memory_slots(b) == 4
    b.attributes["memory"] = 3
    b.talents = ["mnemonic"]
    assert rules.memory_slots(b) == 4 + 3 + 3


def test_lone_wolf_doubles_with_caps(rules):
    b = Build(talents=["lone_wolf"])
    b.attributes["strength"] = 20
    b.abilities["warfare"] = 6
    b.abilities["polymorph"] = 3
    assert rules.attribute(b, "strength") == 40
    assert rules.ability(b, "warfare") == 10
    assert rules.ability(b, "polymorph") == 3


def test_skill_requirements(rules):
    b = Build()
    meteor = rules.gd.skill_by_id["ProjectileStrike_MeteorShower"]
    assert rules.missing_for_skill(b, meteor) == {"pyrokinetic": 5}
    b.abilities["pyrokinetic"] = 3
    b.equipment["amulet"] = Item(kind="amulet", bonuses={"pyrokinetic": 2})
    assert rules.missing_for_skill(b, meteor) == {}


def test_plan_for_skills(rules):
    b = Build()
    plan = rules.plan_for_skills(b, ["ProjectileStrike_MeteorShower", "Projectile_PyroclasticEruption"])
    assert plan.need == {"pyrokinetic": 5, "geomancer": 5}
    assert plan.combat_points == 10
    assert plan.earliest_level == 9  # 2 + (lv-1) >= 10
    assert plan.memory == 6


def test_weapon_damage_school_is_multiplicative(rules):
    """Game.Math: weapon range * (1 + attr + weapon ability + items), then * (1 + school boost)."""
    b = Build(race="elf")
    b.equipment["main_hand"] = Item(kind="sword_2h", min=100, max=100)
    assert rules.damage(b).hit == pytest.approx(100)
    b.attributes["strength"] = 10       # +50%
    b.abilities["two_handed"] = 2       # +10%
    b.abilities["warfare"] = 4          # x1.2 on top
    d = rules.damage(b)
    assert d.add_total == pytest.approx(0.6)
    assert d.hit == pytest.approx(160 * 1.2)
    assert d.crit_multiplier == pytest.approx(160)


def test_high_ground_adds_to_crit_multiplier(rules):
    """Game.Math ComputeCharacterHit: DamageMultiplier = 1 + high ground + (crit - 1); melee too."""
    b = Build(race="elf", high_ground=True)
    b.equipment["main_hand"] = Item(kind="sword_2h", min=100, max=100)
    d = rules.damage(b)
    assert d.hit == pytest.approx(120)
    assert d.crit_hit == pytest.approx(100 * (1 + 0.2 + 0.5))
    b.abilities["huntsman"] = 2
    assert rules.damage(b).hit == pytest.approx(130)


def test_backstab_always_crits_with_dagger(rules):
    b = Build(race="elf", backstab=True)
    b.equipment["main_hand"] = Item(kind="dagger", min=100, max=100)
    assert rules.damage(b).crit_chance == 100
    b.equipment["main_hand"] = Item(kind="sword_1h", min=100, max=100)
    assert rules.damage(b).crit_chance < 100


def test_dual_wield_offhand_adds_half(rules):
    b = Build(race="elf")
    b.equipment["main_hand"] = Item(kind="dagger", min=100, max=100)
    b.equipment["off_hand"] = Item(kind="dagger", min=100, max=100)
    assert rules.weapon_ability(b) == "dual_wielding"
    assert rules.damage(b).hit == pytest.approx(150)


def test_spell_damage_from_level(rules):
    """BaseLevelDamage from Data.txt constants; Int and school boost scale it."""
    assert rules.level_damage(10) == pytest.approx(245 / (9 * 0.2 + 5))
    b = Build(level=10, attack="Projectile_Fireball", race="elf")
    d = rules.damage(b)
    assert d.base_lo < d.hit < d.base_hi + 1
    b.attributes["intelligence"] = 10
    b.abilities["pyrokinetic"] = 2
    d2 = rules.damage(b)
    assert d2.hit == pytest.approx(d.hit * 1.5 * 1.1, rel=0.05)


def test_spells_crit_only_with_savage_sortilege(rules):
    b = Build(attack="Projectile_Fireball")
    b.equipment["main_hand"] = Item(kind="staff", min=10, max=12, damage_type="Fire")
    b.attributes["wits"] = 10
    assert rules.damage(b).crit_chance == 0
    b.talents.append("savage_sortilege")
    assert rules.damage(b).crit_chance > 0


def test_expected_damage_with_crit(rules):
    b = Build(race="elf")
    b.equipment["main_hand"] = Item(kind="dagger", min=100, max=100)
    b.attributes["wits"] = 20                 # 20% crit
    b.abilities["scoundrel"] = 10             # 150 + 50 = 200%
    d = rules.damage(b)
    assert d.crit_chance == pytest.approx(20)
    assert d.crit_multiplier == pytest.approx(200)
    assert d.expected == pytest.approx(100 * (1 + 0.2 * 1.0))


def test_hints_prefer_scaling_attribute(rules):
    b = Build(race="elf")
    b.equipment["main_hand"] = Item(kind="bow", min=10, max=12)
    hints = rules.next_point_hints(b)
    keys = [h.key for h in hints]
    assert "finesse" in keys and "strength" not in keys


def test_summary_flags_overspend(rules):
    b = Build(level=1)
    b.attributes["strength"] = 5
    b.talents = ["executioner"]
    s = rules.summary(b)
    assert any("Атрибуты" in p for p in s.problems)
    assert any("Палач" in p for p in s.problems)


def test_roundtrip(tmp_path):
    b = Build(name="Тест", level=7, talents=["lone_wolf"], skills=["Projectile_Fireball"])
    b.equipment["ring1"] = Item(kind="ring", name="Кольцо ловкача", bonuses={"finesse": 2, "crit_chance": 3})
    p = tmp_path / "b.json"
    b.save(str(p))
    assert Build.load(str(p)).to_dict() == b.to_dict()


def test_gear_sums_items(rules):
    b = Build()
    b.equipment["ring1"] = Item(kind="ring", bonuses={"wits": 2, "crit_chance": 3})
    b.equipment["ring2"] = Item(kind="ring", bonuses={"wits": 1, "scoundrel": 1})
    b.equipment["helmet"] = Item(kind="helmet", phys_armor=50, bonuses={"memory": 1})
    g = b.gear()
    assert g.attributes["wits"] == 3 and g.crit_chance == 3 and g.abilities["scoundrel"] == 1
    assert rules.attribute(b, "wits") == 13
    assert rules.memory_slots(b) == 4 + 1


def test_old_weapon_format_converts():
    b = Build.from_dict({"weapon": {"type": "dagger", "min": 5, "max": 7, "offhand": "weapon"}})
    assert b.main_weapon().kind == "dagger" and b.offhand_kind() == "weapon"


def test_import_from_real_save(rules):
    """Uses the player's own saves when they exist; budgets of imported heroes must fit exactly."""
    from dos2builder import save_import
    saves = save_import.list_saves()
    if not saves:
        pytest.skip("no DOS2 saves on this machine")
    heroes = save_import.read_party(saves[0].path, set(rules.gd.skill_by_id))
    assert heroes
    for h in heroes:
        s = rules.summary(h.build)
        assert s.attr_used == s.attr_total and s.combat_used == s.combat_total
        assert s.talent_used <= s.talent_total
        assert s.memory_used <= s.memory_total


def test_share_code_roundtrip():
    from dos2builder import share
    b = Build(name="Лоусе", level=16, talents=["executioner"], skills=["Projectile_Fireball"])
    b.equipment["main_hand"] = Item(kind="crossbow", rarity="legendary", min=83, max=88, bonuses={"finesse": 2})
    code = share.encode(b)
    assert code.startswith("DOS2B1:") and len(code) < 2500
    c = share.decode("  " + code[:30] + "\n" + code[30:] + " ")   # survives chat line breaks
    assert c.to_dict() | {"id": ""} == b.to_dict() | {"id": ""} and c.id != b.id
    with pytest.raises(ValueError):
        share.decode("DOS2B1:broken")


def test_import_equipment_from_real_save(rules):
    from dos2builder import save_import
    saves = save_import.list_saves()
    if not saves:
        pytest.skip("no DOS2 saves on this machine")
    heroes = save_import.read_party(saves[0].path, set(rules.gd.skill_by_id), rules)
    assert any(h.build.equipment for h in heroes)
    for h in heroes:
        w = h.build.main_weapon()
        assert w is None or w.max >= w.min > 0


def test_item_armor(rules):
    # each part takes its own slot's share; a boost (no Slot) counts as a helmet (15%)
    assert rules.armor_scaling(10) > rules.armor_scaling(5) > rules.armor_scaling(1) > 0
    s = rules.armor_scaling(14)
    assert rules.item_armor(14, [("Breast", 100)]) == math.ceil(s * 0.3)
    assert rules.item_armor(14, [("Breast", 100), ("", 20)]) == math.ceil(s * 0.3) + math.ceil(s * 0.15 * 0.2)
    assert rules.item_armor(14, [("Breast", 100)], boost_pct=20) == math.floor(math.ceil(s * 0.3) * 1.2)
    assert rules.item_armor(14, [("Breast", 0)]) == 0


def test_armor_matches_game_tooltips(rules):
    """Tooltips read in game (QuickSave_5): Lohse's amulet 114, Rahkt Muvora 34/22, boots 31/22."""
    from dos2builder import save_import
    amulet = save_import.build_item(rules, "amulet", "ARM_Amulet", 15, "Legendary",
                                    ["Boost_Armor_Amulet_Armour_Magical_Large"], [])
    assert amulet.magic_armor == 114
    chest = save_import.build_item(rules, "chest", "ARM_UNIQUE_RC_LightUpperBody", 9, "Unique", [], [])
    assert (chest.phys_armor, chest.magic_armor) == (34, 22)
    boots = save_import.build_item(rules, "boots", "ARM_Light_Boots", 11, "Legendary",
                                   ["Boost_Armor_All_Armour_Physical_Base_Large_Leather"], [])
    assert (boots.phys_armor, boots.magic_armor) == (31, 22)


def test_generated_item_name_and_armor(rules):
    from dos2builder import save_import
    # an epic level 8 amulet from a real save: +magic armor boost, name picked by the saved indices
    it = save_import.build_item(rules, "amulet", "ARM_Amulet", 8, "Epic",
                                ["Boost_Armor_Amulet_Armour_Magical_Large"], [],
                                {"LevelGroupIndex": 27, "NameGroupIndex": 0, "NameIndex": 14, "NameCool": 0})
    assert it.name
    assert it.phys_armor == 0
    assert it.magic_armor == rules.item_armor(8, [("Amulet", 100), ("", 30)])
    # out-of-range indices fall back to no name instead of failing
    bad = save_import.build_item(rules, "amulet", "ARM_Amulet", 8, "Epic", [], [], {"LevelGroupIndex": 999})
    assert bad.name == ""


def test_import_gives_names_and_armor(rules):
    from dos2builder import save_import
    saves = save_import.list_saves()
    if not saves:
        pytest.skip("no DOS2 saves on this machine")
    heroes = save_import.read_party(saves[0].path, set(rules.gd.skill_by_id), rules)
    items = [it for h in heroes for it in h.build.equipment.values()]
    assert any(it.name for it in items)
    assert any(it.phys_armor or it.magic_armor for it in items if not it.is_weapon)


def test_secondary_stats_and_item_skills(rules):
    from dos2builder import save_import
    from dos2builder.model import special_value
    # resistances count on armor, not on weapons; granted skills are listed by id
    gloves = save_import.build_item(rules, "gloves", "ARM_UNIQUE_RC_GY_RykersSpider_Gloves", 14, "Unique", [], [])
    assert gloves.bonuses.get("resist_poison") == 30
    staff = save_import.build_item(rules, "main_hand", "WPN_Staff_Poison", 15, "Epic", [], [])
    assert not any(k.startswith("resist_") for k in staff.bonuses)
    assert staff.skills and rules.gd.skill_name(staff.skills[0]) != staff.skills[0]
    b = Build()
    b.equipment = {"gloves": gloves, "main_hand": staff}
    assert b.gear().resist_poison == 30 and b.gear().skills == staff.skills
    # saved heroes keep the new fields
    assert Build.from_dict(b.to_dict()).equipment["main_hand"].skills == staff.skills
    assert special_value("movement", -25) == "-0.25 м" and special_value("resist_fire", 10) == "+10%"


def test_weapon_damage_split_matches_game(rules):
    from dos2builder import save_import
    # in-game tooltip of a level 16 crossbow (water boost, +12% damage): 72-77 physical, 11-12 water
    it = save_import.build_item(rules, "main_hand", "WPN_Crossbow", 16, "Legendary",
                                ["Boost_Weapon_Damage_Water_Medium_Crossbow", "Boost_Weapon_Damage_Bonus_Medium"], [])
    assert (it.damage_type, it.min, it.max) == ("Physical", 72, 77)
    assert it.extra_damage == {"Water": [11, 12]}


def test_attribute_boosts_grow_with_item_level(rules):
    from dos2builder import save_import
    # in game: level 15 amulet with a +1 Constitution boost shows +2; ability boosts stay +1
    it = save_import.build_item(rules, "amulet", "ARM_Amulet", 15, "Legendary",
                                ["Boost_Armor_Amulet_Primary_Constitution", "Boost_Armor_Amulet_Ability_Water"], [])
    assert it.bonuses["constitution"] == 2 and it.bonuses["hydrosophist"] == 1


def test_lohse_from_quicksave_5(rules):
    """Numbers read off the game screen for one real save (skipped on other machines)."""
    from dos2builder import save_import
    saves = [s for s in save_import.list_saves() if s.title == "QuickSave_5"]
    if not saves:
        pytest.skip("QuickSave_5 not on this machine")
    heroes = {h.build.name: h.build for h in save_import.read_party(saves[0].path, set(rules.gd.skill_by_id), rules)}
    b = heroes.get("Лоусе")
    if b is None:
        pytest.skip("Lohse not in this save")
    assert b.gear().attributes["finesse"] == 9
    assert rules.memory_used(b) == rules.memory_slots(b) == 15


def test_effect_lines():
    from dos2builder import effects
    names = {"BURNING": "Горение", "HASTE": "Ускорение"}
    assert effects.describe("BURNING,10,2", "", names, True) == ["При ударе: 10% шанс, «Горение» на 2 хода"]
    assert effects.describe("Self:OnEquip:HASTE", "", names, False) == ["Пока надето: «Ускорение»"]
    assert effects.describe("", "30::Fire:melee", names, False) == ["Отражает 30% полученного урона ближнего боя (огонь)"]
    assert effects.turns(1) == "на 1 ход" and effects.turns(5) == "на 5 ходов"


def test_konami_watcher():
    from dos2builder.ui.easter import KONAMI, VK_A, VK_UP, KonamiWatcher
    k = KonamiWatcher()
    assert not any(k.feed(x) for x in KONAMI[:-1]) and k.feed(KONAMI[-1])
    assert not k.feed(VK_A)
    # an extra Up at the start still works
    for x in [VK_UP] + KONAMI[:-1]:
        k.feed(x)
    assert k.feed(KONAMI[-1])
    # the same press seen twice by the event filter counts once
    k2 = KonamiWatcher()
    for i, x in enumerate(KONAMI):
        k2.feed(x, i)
        assert not k2.feed(x, i)
