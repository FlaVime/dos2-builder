"""Score a local model (Ollama) on the held-out advisor questions.

    python tools/train/eval_local.py DATA_DIR MODEL [--n 40] [--out answers.jsonl]

Asks MODEL (an Ollama model name, e.g. gemma3:12b or a fine-tuned one) the first --n test examples of
DATA_DIR/test.jsonl, with the same system prompt and user turn the live advisor uses, and scores each answer
against DATA_DIR/test_refs.jsonl (reference_answers.score: names the right attack and point, doesn't tell to
raise what it shouldn't). Prints the mean score, the average time and the per-question means.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import dashboard  # noqa: E402
from reference_answers import Reference, score  # noqa: E402

OLLAMA = "http://localhost:11434/api/chat"


def ask(model: str, messages: list[dict]) -> str:
    body = json.dumps({"model": model, "messages": messages, "stream": False,
                       "options": {"num_ctx": 8192, "temperature": 0.3}}).encode("utf-8")
    req = urllib.request.Request(OLLAMA, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)["message"]["content"]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    data, model = sys.argv[1], sys.argv[2]
    n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 40
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else ""
    with open(os.path.join(data, "test.jsonl"), encoding="utf-8") as f:
        rows = [json.loads(x) for x in f][:n]
    with open(os.path.join(data, "test_refs.jsonl"), encoding="utf-8") as f:
        refs = [json.loads(x) for x in f][:n]
    scores, times, by_q = [], [], defaultdict(list)
    sink = open(out, "w", encoding="utf-8") if out else None
    page = os.path.join(data, f"eval_{model.replace(':', '_').replace('/', '_')}.html")
    state = {"title": f"Проверка модели {model}", "total": len(rows), "done": 0, "started": time.time(),
             "subtitle": f"{len(rows)} вопросов героям, которых модель не видела; оценка по фактам из расчётов",
             "rows": []}
    dashboard.write(page, state)
    if "--no-browser" not in sys.argv:
        dashboard.open_in_browser(page)
    for i, (row, ref) in enumerate(zip(rows, refs)):
        t = time.time()
        try:
            text = ask(model, row["messages"][:2])
        except OSError as e:
            text = ""
            print("error:", e)
        dt = time.time() - t
        sc = score(Reference(ref["reference"], ref["facts"], ref["avoid"]), text)
        scores.append(sc)
        times.append(dt)
        by_q[ref["question"]].append(sc)
        print(f"{i + 1:>3}/{len(rows)} {sc:.2f} {dt:5.1f}s {ref['hero']} | {ref['question']}", flush=True)
        if sink:
            sink.write(json.dumps({**ref, "answer": text, "score": sc, "seconds": round(dt, 1)},
                                  ensure_ascii=False) + "\n")
        state["done"] = i + 1
        state["rows"].append({"hero": ref["hero"], "question": ref["question"], "score": sc, "seconds": dt,
                              "answer": text, "reference": ref["reference"]})
        dashboard.write(page, state)
    if sink:
        sink.close()
    state["finished"] = True
    dashboard.write(page, state)
    print(f"\n{model}: score {sum(scores) / len(scores):.2f}, {sum(times) / len(times):.1f} s per answer")
    for q, v in by_q.items():
        print(f"  {sum(v) / len(v):.2f}  {q}")


if __name__ == "__main__":
    main()
