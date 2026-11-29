import json

from dos2builder import bridge


HERO = {
    "name": "Лоусе", "race": "Human", "origin": "Lohse", "icon": "",
    "derived": {"Level": 16},
    "talents": ["AnimalEmpathy", "Executioner", "Perfectionist", "ExtraSkillPoints", "Human_Inventive",
                "Human_Civil", "Quest_SpidersKiss_Null", "SomethingNew"],
    "upgrade": {"Attributes": [10, 31, 10, 10, 14, 18],
                "Abilities": [7, 1, 0, 0, 0, 0, 6] + [0] * 33},
    "skills": [{"id": "Projectile_Snipe", "learned": True, "activated": True, "zeroMemory": False},
               {"id": "Projectile_Multishot", "learned": True, "activated": False, "zeroMemory": False},
               {"id": "Shout_Unknown", "learned": True, "activated": True, "zeroMemory": False}],
    "equipment": {},
}


def _game(tmp_path, **changes):
    hero = {**HERO, "guid": "S_Player_Lohse_bb93", **changes}
    p = tmp_path / "party.json"
    p.write_text(json.dumps({"format": 3, "heroes": [hero]}), encoding="utf-8")
    return bridge.read_party(str(p), {"Projectile_Snipe", "Projectile_Multishot"})


def test_live_sync_updates_linked_heroes_only(tmp_path):
    [g] = _game(tmp_path)
    linked = g.build
    linked.name, linked.notes, linked.attack = "Моя Лоусе", "мои заметки", "Projectile_Snipe"
    other = bridge.Build(name="Лоусе")  # same name, not linked: stays as it is
    assert bridge.sync([linked, other], _game(tmp_path)) == []

    up = _game(tmp_path, derived={"Level": 17}, upgrade={**HERO["upgrade"], "Attributes": [10, 32, 10, 10, 14, 18]})
    changed = bridge.sync([linked, other], up)
    assert [(h is linked, note) for h, note in changed] == [(True, "уровень 17")]
    assert linked.level == 17 and linked.attributes["finesse"] == 22
    assert (linked.name, linked.notes, linked.attack) == ("Моя Лоусе", "мои заметки", "Projectile_Snipe")
    assert other.level == 1


def test_link_by_name(tmp_path):
    hero = bridge.Build(name="Лоусе")
    assert bridge.link_by_name(hero, _game(tmp_path)) and hero.game_link == "S_Player_Lohse_bb93"
    assert not bridge.link_by_name(bridge.Build(name="Фейн"), _game(tmp_path))


def test_hero_from_bridge_json(tmp_path):
    p = tmp_path / "party.json"
    p.write_text(json.dumps({"format": 2, "heroes": [HERO]}), encoding="utf-8")
    [h] = bridge.read_party(str(p), {"Projectile_Snipe", "Projectile_Multishot"})
    b = h.build
    assert b.name == "Лоусе" and b.level == 16 and b.race == "human"
    assert b.attributes["finesse"] == 21 and b.attributes["wits"] == 8 and b.attributes["strength"] == 0
    assert b.abilities["warfare"] == 7 and b.abilities["huntsman"] == 1 and b.abilities["ranged"] == 6
    assert b.talents == ["pet_pal", "executioner", "hothead", "all_skilled_up"]
    assert h.unknown_talents == ["SomethingNew"]
    assert b.skills == ["Projectile_Snipe"] and h.skipped_skills == 1
