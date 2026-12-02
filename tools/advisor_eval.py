"""Ask the live advisor a fixed set of questions about every saved hero, to judge a model or a prompt change.

    python tools/advisor_eval.py run answers.json [--per-hero N] [--thinking] [--synthetic N [--seed S]]
    python tools/advisor_eval.py vote answers.json

`run` asks each hero (Documents\\DOS2 Builder\\heroes, or with --synthetic N made-up heroes from
tools/hero_gen.py, so the eval covers the whole game) the questions below, one every 21 s (the server allows
3 a minute per IP), and writes question, hero, answer, model, id and seconds to answers.json.
`vote` sends the "vote" field of each entry ("up" / "down"; set by a reviewer) to the server as source "review".
Review votes are for measuring models only; training examples come from players' votes (source "player").
"""
from __future__ import annotations

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from dos2builder import advisor  # noqa: E402
from dos2builder.calc import Rules  # noqa: E402
from dos2builder.profiles import ProfileStore  # noqa: E402

QUESTIONS = advisor.PRESETS + [
    "Какую атаку мне использовать чаще всего и почему?",
    "Стоит ли вкладывать в Восприятие?",
    "Что важнее поднять к следующему уровню: атрибут или способность?",
    "Хорошо ли подобрано снаряжение под мой билд?",
]
PAUSE = 21


def run(path: str, per_hero: int, thinking: bool = False, synthetic: int = 0, seed: int = 1) -> None:
    rules = Rules()
    if synthetic:
        from hero_gen import generate
        heroes = generate(rules, synthetic, seed)
    else:
        heroes = ProfileStore().load_all()
    out = []
    for h in heroes:
        for q in QUESTIONS[:per_hero]:
            t = time.time()
            entry = {"hero": h.name, "level": h.level, "question": q, "thinking": thinking,
                     "mistake": h.notes if synthetic else ""}
            try:
                a = advisor.ask(rules, h, q, thinking=thinking)
                entry.update(answer=a.text, model=a.model, id=a.id, cached=a.cached, seconds=round(time.time() - t, 1))
            except advisor.AdvisorError as e:
                entry.update(error=str(e), seconds=round(time.time() - t, 1))
            out.append(entry)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=1)
            print(f"{len(out):>3} {h.name} | {q} | {entry.get('seconds')} s | {entry.get('error', 'ok')}", flush=True)
            if not entry.get("cached"):
                time.sleep(PAUSE)


def vote(path: str) -> None:
    with open(path, encoding="utf-8") as f:
        entries = json.load(f)
    for e in entries:
        if e.get("vote") in ("up", "down") and e.get("id"):
            try:
                advisor.vote(e["id"], e["vote"] == "up", source="review")
                print("voted", e["vote"], e["hero"], "|", e["question"])
            except advisor.AdvisorError as err:
                print("not voted:", err, e["hero"], "|", e["question"])
            time.sleep(13)   # the server takes 5 votes a minute from one IP


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 3 or sys.argv[1] not in ("run", "vote"):
        raise SystemExit(__doc__)
    if sys.argv[1] == "run":
        n = int(sys.argv[sys.argv.index("--per-hero") + 1]) if "--per-hero" in sys.argv else len(QUESTIONS)
        def opt(key: str, default: int) -> int:
            return int(sys.argv[sys.argv.index(key) + 1]) if key in sys.argv else default
        run(sys.argv[2], n, "--thinking" in sys.argv, opt("--synthetic", 0), opt("--seed", 1))
    else:
        vote(sys.argv[2])
