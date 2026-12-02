"""Build the advisor training set: heroes x questions -> chat examples with reference answers.

    python tools/train/make_dataset.py OUT_DIR [--generated N] [--seed S] [--no-saves]

Heroes: every party member found in the player's DOS2 saves (each save is a snapshot, so the same hero at
levels 3..16 gives different examples) and N made-up heroes from tools/hero_gen.py. Each hero is asked every
question of reference_answers.QUESTIONS. The user turn is exactly what the live advisor sends (report +
question), the system turn is the Worker's prompt, the assistant turn is the code-written reference answer.

Writes OUT_DIR/train.jsonl and OUT_DIR/test.jsonl, split by hero (about 10% of heroes held out), plus
OUT_DIR/test_refs.jsonl with the facts each test answer must mention (for eval_local.py).
"""
from __future__ import annotations

import glob
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from advisor_dataset import system_prompt  # noqa: E402
from hero_gen import generate  # noqa: E402
from reference_answers import QUESTIONS, answer  # noqa: E402

from dos2builder import advisor  # noqa: E402
from dos2builder import save_import as si  # noqa: E402
from dos2builder.calc import Rules  # noqa: E402
from dos2builder.paths import documents  # noqa: E402


def save_heroes(rules: Rules) -> list:
    """One build per (name, level) across all saves."""
    root = os.path.join(documents(), "Larian Studios", "Divinity Original Sin 2 Definitive Edition", "PlayerProfiles")
    ids = set(rules.gd.skill_by_id)
    seen = {}
    for path in sorted(glob.glob(os.path.join(root, "**", "*.lsv"), recursive=True), key=os.path.getmtime):
        try:
            party = si.read_party(path, ids, rules)
        except Exception as e:  # noqa: BLE001  an odd save must not stop the rest
            print("skipped", os.path.basename(path), e)
            continue
        for h in party:
            seen[(h.build.name, h.build.level)] = h.build
    return list(seen.values())


def user_turn(report: str, question: str) -> str:
    return f"<report>\n{report}\n</report>\n\n<question>{question}</question>"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    out = sys.argv[1]

    def opt(key: str, default: int) -> int:
        return int(sys.argv[sys.argv.index(key) + 1]) if key in sys.argv else default

    rules = Rules()
    heroes = [] if "--no-saves" in sys.argv else save_heroes(rules)
    n_saves = len(heroes)
    heroes += generate(rules, opt("--generated", 300), opt("--seed", 1))
    rnd = random.Random(opt("--seed", 1))
    rnd.shuffle(heroes)
    test_n = max(1, len(heroes) // 10)
    system = system_prompt()
    os.makedirs(out, exist_ok=True)
    counts = {"train": 0, "test": 0}
    with open(os.path.join(out, "train.jsonl"), "w", encoding="utf-8") as tr, \
            open(os.path.join(out, "test.jsonl"), "w", encoding="utf-8") as te, \
            open(os.path.join(out, "test_refs.jsonl"), "w", encoding="utf-8") as refs:
        for i, b in enumerate(heroes):
            split = "test" if i < test_n else "train"
            report = advisor.hero_report(rules, b)
            for q in QUESTIONS:
                ref = answer(rules, b, q)
                if ref is None:
                    continue
                row = {"messages": [{"role": "system", "content": system},
                                    {"role": "user", "content": user_turn(report, q)},
                                    {"role": "assistant", "content": ref.text}]}
                (te if split == "test" else tr).write(json.dumps(row, ensure_ascii=False) + "\n")
                if split == "test":
                    refs.write(json.dumps({"hero": b.name, "question": q, "facts": ref.facts, "avoid": ref.avoid,
                                           "reference": ref.text}, ensure_ascii=False) + "\n")
                counts[split] += 1
    print(f"{len(heroes)} heroes ({n_saves} from saves), {counts['train']} train / {counts['test']} test examples "
          f"-> {out}")


if __name__ == "__main__":
    main()
