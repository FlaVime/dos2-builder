"""The hero advisor: the report carries the calculator's numbers, the answer streams in, every server answer
becomes a clear message, and votes reach the server."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from dos2builder import advisor, cloud
from dos2builder.calc import Rules
from dos2builder.model import Build, Item

RULES = Rules()
ID = "a" * 64


def hero() -> Build:
    b = Build(name="Тест", level=10)
    b.attributes["strength"] = 10
    b.abilities["warfare"] = 3
    b.skills = ["Projectile_Fireball"] if "Projectile_Fireball" in RULES.gd.skill_by_id else []
    b.equipment["main_hand"] = Item(kind="sword_2h", name="Меч", level=10, min=40, max=44, rarity="epic",
                                    bonuses={"strength": 2, "crit_chance": 3})
    return b


def test_report_has_the_calculators_numbers():
    b = hero()
    r = advisor.hero_report(RULES, b)
    d = RULES.damage(b)
    assert "Тест" in r and "уровень 10" in r
    assert f"{d.expected:.0f}" in r                      # the damage the app shows
    assert "эпический" in r and "Шанс крита +3%" in r     # names as the game shows them, not ids
    assert "Что даст +1 очко" in r
    assert len(r) <= advisor.MAX_REPORT


def test_report_says_what_each_attack_grows_from():
    r = advisor.hero_report(RULES, hero())
    attacks = {ln.split(":")[0].strip(): ln for ln in r.splitlines() if "растёт от:" in ln}
    assert "Сила" in attacks["Обычная атака"].split("растёт от:")[1]
    assert "(школа, умножает сверху)" in attacks["Обычная атака"]
    if "Огненный шар" in attacks:   # a spell grows from Intelligence, not from the weapon's Strength
        grows = attacks["Огненный шар"].split("растёт от:")[1]
        assert "Интеллект" in grows and "Сила" not in grows


class _Server(BaseHTTPRequestHandler):
    status, lines, seen = 200, [], {}

    def log_message(self, *a):
        pass

    def do_POST(self):
        _Server.seen = {"path": self.path, **json.loads(self.rfile.read(int(self.headers["Content-Length"])))}
        data = "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in self.lines).encode()
        self.send_response(self.status)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def server(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Server)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(cloud, "SERVER", f"http://127.0.0.1:{srv.server_port}")
    yield _Server
    srv.shutdown()


def test_answer_streams_in(server):
    server.status = 200
    server.lines = [{"t": "Поднимите "}, {"t": "Военное дело."},
                    {"done": True, "id": ID, "model": "@cf/google/gemma-4-26b-a4b-it", "cached": False}]
    seen = []
    ans = advisor.ask(RULES, hero(), "  Куда вложить очки?  ", on_text=seen.append)
    assert seen == ["Поднимите ", "Поднимите Военное дело."]
    assert (ans.text, ans.id, ans.cached) == ("Поднимите Военное дело.", ID, False)
    assert ans.model.endswith("gemma-4-26b-a4b-it")
    assert server.seen["path"] == "/advise" and server.seen["question"] == "Куда вложить очки?"
    assert server.seen["thinking"] is False
    server.lines[-1]["thinking"] = True
    assert advisor.ask(RULES, hero(), "Куда вложить очки?", thinking=True).thinking
    assert server.seen["thinking"] is True
    assert "растёт от" in server.seen["report"]


@pytest.mark.parametrize("status,lines,message", [
    (429, [{"error": "too many requests"}], "Подождите"),
    (503, [{"error": "advisor is off"}], "выключен"),
    (502, [{"error": "bad"}], "ошибкой 502"),
    (200, [{"t": "Начал"}, {"error": "advisor failed"}], "не смог ответить"),
    (200, [{"error": "refused"}], "не стал отвечать"),
    (200, [{"t": "оборвалось на полуслове"}], "не смог ответить"),      # the stream ended without "done"
    (200, [{"t": "   "}, {"done": True, "id": ID, "model": "m"}], "не смог ответить"),
])
def test_server_errors_become_messages(server, status, lines, message):
    server.status, server.lines = status, lines
    with pytest.raises(advisor.AdvisorError, match=message):
        advisor.ask(RULES, hero(), "Почему мало урона?")


def test_empty_question_is_not_sent(server):
    server.seen = {}
    with pytest.raises(advisor.AdvisorError, match="Напишите вопрос"):
        advisor.ask(RULES, hero(), "   ")
    assert server.seen == {}


def test_vote(server):
    server.status, server.lines = 200, [{"ok": True}]
    advisor.vote(ID, False)
    assert server.seen == {"path": "/feedback", "id": ID, "vote": "down", "source": "player"}
    server.status = 404
    with pytest.raises(advisor.AdvisorError, match="устарел"):
        advisor.vote(ID, True)
    with pytest.raises(advisor.AdvisorError):
        advisor.vote("", True)


def test_suggestions_fit_the_hero_and_vary():
    b = hero()   # level 10, little spent, a skill it can't use, 8% crit: four questions fit it
    fit = {"Есть ли в билде ошибки?", "Куда вложить следующие очки?", "Какой талант взять следующим?",
           "Стоит ли качать криты?"}
    for seed in range(5):
        qs = advisor.suggestions(RULES, b, 3, seed=seed)
        assert len(qs) == 3 and len(set(qs)) == 3 and all(q in advisor.POOL for q in qs)
        assert len(fit & set(qs)) >= 2   # the fitting ones lead, one place stays for variety
    assert len({tuple(advisor.suggestions(RULES, b, 3, seed=s)) for s in range(10)}) > 1


def test_easter_question_is_answered_without_the_server(server):
    assert advisor.is_easter_question("Как открыть пасхалку?")
    assert advisor.is_easter_question("а есть секрет?")
    assert not advisor.is_easter_question("Почему у меня мало урона?")
    assert all(not advisor.is_easter_question(q) for q in advisor.POOL)   # hidden: never offered
    assert "↑ ↑ ↓ ↓ ← → ← → B A" in advisor.EASTER_ANSWER
    assert "портрет" not in advisor.EASTER_ANSWER and "easter" not in advisor.EASTER_ANSWER


def test_report_explains_talents():
    b = hero()
    b.talents = ["lone_wolf"]
    r = advisor.hero_report(RULES, b)
    mine = r[r.index("Таланты героя:"):]
    assert "Одинокий Волк: Удваивает" in mine.splitlines()[1]          # the game's own description
    free = r[r.index("Таланты, которые можно взять сейчас:"):]   # level 10 has more talent points than one
    assert "Стеклянная пушка" not in free                          # incompatible with Lone Wolf
    b.talents = ["lone_wolf", "executioner", "mnemonic"]
    assert "Таланты, которые можно взять сейчас" not in advisor.hero_report(RULES, b)   # no free point


def test_report_ends_with_the_rules_reference():
    r = advisor.hero_report(RULES, hero())
    ref = r[r.index("Справка по правилам игры:"):]
    assert "Восприятие: Каждое очко выше 10 даёт +1% к шансу крита" in ref
    assert "Военное дело: За очко весь физический урон становится больше на 5%" in ref
    assert "Первозданная магия" in ref and "до 40" in ref
    assert r.index("Урон по атакам") < r.index("Справка по правилам")   # the hero first, the rules after


def test_point_hints_follow_the_strongest_attacks_not_the_picked_one():
    b = hero()
    b.attributes["intelligence"] = 20
    b.abilities["pyrokinetic"] = 5
    b.attack = ""   # the app shows the basic attack, but this hero also has a strong spell
    heads = [ln for ln in advisor.hero_report(RULES, b).splitlines() if ln.startswith("Что даст +1 очко для атаки")]
    assert any("«Огненный шар»" in h for h in heads)   # the spell gets its own hints
    assert any("«Обычная атака»" in h for h in heads)  # and the weapon its own
