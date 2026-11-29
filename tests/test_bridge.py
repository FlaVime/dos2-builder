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
