"""The hero advisor: the report carries the calculator's numbers, and every server answer becomes a clear message."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from dos2builder import advisor, cloud
from dos2builder.calc import Rules
from dos2builder.model import Build, Item

RULES = Rules()


def hero() -> Build:
    b = Build(name="Тест", level=10)
    b.attributes["strength"] = 10
    b.abilities["warfare"] = 3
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


class _Advise(BaseHTTPRequestHandler):
    status, reply, seen = 200, {"answer": "Поднимите Военное дело."}, {}

    def log_message(self, *a):
        pass

    def do_POST(self):
        _Advise.seen = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        data = json.dumps(self.reply).encode()
        self.send_response(self.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def server(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Advise)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(cloud, "SERVER", f"http://127.0.0.1:{srv.server_port}")
    yield _Advise
    srv.shutdown()


def test_ask_sends_report_and_question(server):
    server.status, server.reply = 200, {"answer": "Поднимите Военное дело."}
    assert advisor.ask(RULES, hero(), "  Куда вложить очки?  ") == "Поднимите Военное дело."
    assert server.seen["question"] == "Куда вложить очки?"
    assert "Атрибуты" in server.seen["report"]


@pytest.mark.parametrize("status,reply,message", [
    (429, {"error": "too many requests"}, "Подождите"),
    (503, {"error": "advisor is off"}, "выключен"),
    (502, {"error": "refused"}, "ошибкой 502"),
    (200, {"answer": "  "}, "не смог ответить"),
    (200, ["not", "a", "dict"], "не смог ответить"),
])
def test_server_errors_become_messages(server, status, reply, message):
    server.status, server.reply = status, reply
    with pytest.raises(advisor.AdvisorError, match=message):
        advisor.ask(RULES, hero(), "Почему мало урона?")


def test_empty_question_is_not_sent(server):
    server.seen = {}
    with pytest.raises(advisor.AdvisorError, match="Напишите вопрос"):
        advisor.ask(RULES, hero(), "   ")
    assert server.seen == {}
