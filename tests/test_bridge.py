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


# ---- plan on top of the game --------------------------------------------------------------
def _linked(attrs, talents=()):
    from dos2builder import save_import as si
    from dos2builder.model import Build
    b = Build(name="X", game_link="g1")
    b.attributes.update(attrs)
    b.talents = list(talents)
    return si.ImportedHero(b, [], [])


def test_sync_keeps_the_plan_and_follows_the_game():
    from dos2builder import bridge
    game = _linked({"finesse": 5, "wits": 2})
    hero = game.build.copy()
    hero.game_base = bridge.game_snapshot(game.build)
    hero.attributes["finesse"] = 7            # plan: +2 finesse
    hero.talents.append("savage_sortilege")   # plan: a talent

    game.build.attributes["finesse"] = 6      # one planned point spent in game
    game.build.attributes["wits"] = 1         # respec: game lowered wits
    bridge.sync([hero], [game])
    assert hero.attributes["finesse"] == 7    # plan kept, one still to go
    assert hero.attributes["wits"] == 1       # untouched key follows the game down
    assert bridge.planned(hero) == {"attributes": {"finesse": 1}, "talents": ["savage_sortilege"]}

    game.build.attributes["finesse"] = 7      # plan reached in game
    game.build.talents.append("savage_sortilege")
    bridge.sync([hero], [game])
    assert bridge.planned(hero) == {}

    hero.attributes["memory"] = 3
    bridge.reset_plan(hero)
    assert hero.attributes["memory"] == 0 and bridge.planned(hero) == {}


def test_first_sync_after_linking_takes_the_game():
    from dos2builder import bridge
    game = _linked({"finesse": 5})
    hero = game.build.copy()
    hero.attributes["finesse"] = 9
    hero.game_base = {}
    bridge.sync([hero], [game])
    assert hero.attributes["finesse"] == 5


def test_origin_names_are_russian_and_old_english_links_rename():
    from dos2builder import bridge
    game = _linked({"finesse": 5})
    game.build.name = bridge.ru_name("The Red Prince")
    hero = game.build.copy()
    hero.name = "The Red Prince"
    hero.game_base = bridge.game_snapshot(game.build)
    assert game.build.name == "Красный Принц"
    assert bridge.sync([hero], [game]) == [(hero, "")]
    assert hero.name == "Красный Принц"
    assert bridge.ru_name("Мой герой") == "Мой герой"


def test_owner_from_mod_and_sync():
    from dos2builder import bridge
    from dos2builder.model import Build
    h = {"guid": "g1", "name": "Ифан", "derived": {"Level": 3}, "upgrade": {}, "owner": {"userId": 65537, "name": "Friend"}}
    g = bridge.hero_from_json(h, set())
    assert g.build.owner == "Friend"
    import copy
    mine = copy.deepcopy(g.build)
    mine.owner = ""   # linked before the mod sent owners
    changed = bridge.sync([mine], [g])
    assert mine.owner == "Friend" and changed and changed[0][1] == ""   # silent: no toast for the owner


def test_is_mine(monkeypatch):
    from dos2builder import bridge, mod_install
    monkeypatch.setattr(mod_install, "profiles", lambda: ["flame", "Debug_Client_Profile_1"])
    assert bridge.is_mine("Flame") and not bridge.is_mine("Friend") and not bridge.is_mine("")


def test_plan_becomes_a_game_command(tmp_path, monkeypatch):
    import copy
    import json
    from dos2builder import bridge
    from dos2builder.model import Build
    monkeypatch.setattr(bridge, "APPLY_ENABLED", True)   # off in the app until the mod confirms a proper way
    b = Build(name="Лоусе", game_link="guid-1")
    b.attributes = {"intelligence": 8}
    b.abilities = {"pyrokinetic": 4}
    b.civil = {"loremaster": 1}
    b.talents = []
    b.game_base = bridge.game_snapshot(b)
    b.attributes["intelligence"] += 2          # the plan on top of the game
    b.abilities["pyrokinetic"] += 1
    b.civil["loremaster"] += 1
    b.talents = ["lone_wolf"]
    cmd, unknown = bridge.apply_command(b)
    assert cmd == {"guid": "guid-1", "name": "Лоусе", "attributes": {"Intelligence": 2},
                   "abilities": {"FireSpecialist": 1}, "civil": {"Loremaster": 1}, "talents": ["LoneWolf"]}
    assert unknown == []
    save_hero = copy.deepcopy(b)
    save_hero.game_link = "save:Лоусе"   # followed through saves: the game cannot be asked
    assert bridge.apply_command(save_hero) == (None, [])
    monkeypatch.setattr(bridge, "COMMANDS_PATH", str(tmp_path / "commands.json"))
    monkeypatch.setattr(bridge, "ANSWER_PATH", str(tmp_path / "commands_ack.json"))
    cid = bridge.send_commands([cmd])
    assert json.loads((tmp_path / "commands.json").read_text(encoding="utf-8"))["id"] == cid
    (tmp_path / "commands_ack.json").write_text(json.dumps({"id": "other", "results": []}), encoding="utf-8")
    assert bridge.read_answer(cid) is None        # an answer to an older command
    (tmp_path / "commands_ack.json").write_text(json.dumps({"id": cid, "results": [{"ok": True}]}), encoding="utf-8")
    assert bridge.read_answer(cid)["results"][0]["ok"]
    bridge.clear_command()
    assert not (tmp_path / "commands.json").exists()


def test_selftest_request_and_report(tmp_path, monkeypatch):
    from dos2builder import mod_install as mi
    monkeypatch.setattr(mi, "SETTINGS_PATH", str(tmp_path / "settings.json"))
    monkeypatch.setattr(mi, "MOD_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(mi, "SELFTEST_PATH", str(tmp_path / "selftest.txt"))
    monkeypatch.setattr(mi.assets_setup, "find_game", lambda: None)
    run = mi.selftest_start()
    assert mi.selftest_pending() == run and mi.selftest_result() is None
    (tmp_path / "selftest.txt").write_text("DOS2 Builder self-test old123\n", encoding="utf-8")
    assert mi.selftest_result() is None            # a report of an older run
    (tmp_path / "selftest.txt").write_text(f"DOS2 Builder self-test {run}\nattribute: add ok\n", encoding="utf-8")
    assert "attribute" in mi.selftest_result()
    assert mi.selftest_pending() == ""             # asked once, answered once
