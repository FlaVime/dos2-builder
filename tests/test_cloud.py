"""Short hero codes against a local stand-in for server/worker.js (same routes and answers)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from dos2builder import cloud, share
from dos2builder.model import Build


class _Worker(BaseHTTPRequestHandler):
    store: dict = {}

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode().strip()
        if not body.startswith(share.PREFIX):
            return self._send(400, json.dumps({"error": "not a hero code"}))
        code = "482917"
        self.store[code] = body
        self._send(200, json.dumps({"code": code, "days": 90}))

    def do_GET(self):
        from urllib.parse import unquote
        code = cloud.normalize(unquote(self.path[len("/hero/"):]))
        if code in self.store:
            return self._send(200, self.store[code], "text/plain")
        self._send(404, json.dumps({"error": "no such code"}))


@pytest.fixture
def server(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Worker)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(cloud, "SERVER", f"http://127.0.0.1:{srv.server_port}")
    yield
    srv.shutdown()


def test_normalize_and_pretty():
    for typed in ("482917", "482 917", "482-917", " 48 29 17 ", "482.917"):
        assert cloud.normalize(typed) == "482917"
        assert cloud.looks_like_code(typed)
    assert cloud.pretty("482917") == "482 917"
    assert not cloud.looks_like_code("DOS2B1:abc123456")
    assert not cloud.looks_like_code("12345")
    assert not cloud.looks_like_code("герой 482917")


def test_round_trip(server):
    b = Build(name="Лоусе", level=8)
    code = cloud.upload(b)
    assert code == "482917"
    back = cloud.fetch("482 917")
    assert back.name == "Лоусе" and back.level == 8


def test_unknown_code(server):
    with pytest.raises(cloud.CodeError, match="Такого кода нет"):
        cloud.fetch("111 111", pause=0)


def test_offline(monkeypatch):
    monkeypatch.setattr(cloud, "SERVER", "http://127.0.0.1:9")
    with pytest.raises(cloud.CodeError, match="Нет связи"):
        cloud.fetch("111 111", timeout=2)


def test_real_heroes_survive_cleaning():
    from dos2builder import bridge
    from dos2builder.calc import Rules
    rules = Rules()
    party = bridge.read_party(skill_ids=set(rules.gd.skill_by_id), rules=rules) if bridge.available() else []
    for g in party:
        b = g.build
        b.owner = "flame"
        back = share.decode(share.encode(b))
        want = {k: v for k, v in b.to_dict().items() if k not in ("id", "owner")}
        got = {k: v for k, v in back.to_dict().items() if k not in ("id", "owner")}
        assert got == want, b.name
        assert back.owner == ""   # the player's name does not travel


def test_crafted_hero_is_tamed():
    import base64
    import zlib
    evil = {"name": 123, "level": "99; drop", "race": ["x"], "attributes": {"strength": "a lot", "finesse": 5},
            "talents": ["lone_wolf", {"x": 1}, 7], "skills": "Projectile_Fireball",
            "equipment": {"main_hand": {"kind": "sword_1h", "min": "10", "max": 12, "bonuses": {"strength": 1e30}},
                          "off_hand": "shield", "ring": {"no_kind": 1}},
            "notes": "x" * 100000, "__class__": "boom", "to_dict": 1, "owner": "someone"}
    raw = json.dumps(evil).encode()
    b = share.decode(share.PREFIX + base64.urlsafe_b64encode(zlib.compress(raw)).decode().rstrip("="))
    assert b.name == "Герой" or isinstance(b.name, str)
    assert isinstance(b.level, int) and b.attributes.get("finesse") == 5 and "strength" not in b.attributes or \
        isinstance(b.attributes.get("strength"), int)
    assert b.talents == ["lone_wolf"] and b.skills == []
    assert set(b.equipment) == {"main_hand"} and b.equipment["main_hand"].max == 12
    assert b.equipment["main_hand"].min == 0 and b.equipment["main_hand"].bonuses == {}
    assert len(b.notes) <= 2000 and b.owner == ""
    assert callable(b.to_dict)


def test_rate_limited_server_says_wait(monkeypatch):
    class _Busy(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(429)
            self.send_header("Content-Length", "0")
            self.end_headers()

    srv = HTTPServer(("127.0.0.1", 0), _Busy)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(cloud, "SERVER", f"http://127.0.0.1:{srv.server_port}")
    try:
        with pytest.raises(cloud.CodeError, match="Подождите минуту"):
            cloud.fetch("482917", retries=0)
    finally:
        srv.shutdown()
