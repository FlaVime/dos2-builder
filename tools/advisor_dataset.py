"""The advisor's rated answers from the server, for measuring models and building training data.

    python tools/advisor_dataset.py stats
    python tools/advisor_dataset.py export dataset.jsonl [--all]
    python tools/advisor_dataset.py fewshot examples.json        (publish: the server puts them into every prompt)
    python tools/advisor_dataset.py fewshot --clear

Reads the vote:<id> entries POST /feedback keeps in the KV namespace (server/worker.js), with the Cloudflare
credentials of tools/deploy_worker.py.

export writes one chat example per line ({"messages": [system, user, assistant]}), the shape LoRA trainers
such as Hugging Face AutoTrain take. By default only answers players (source "player") rated up: review votes
come from Claude, and Anthropic's terms forbid using Claude's output to train other models. --all also writes
the rest, with their vote and source, for analysis only.

fewshot publishes 1-5 hand-picked examples ([{"question", "report", "answer"}]) to the KV key "fewshot";
the Worker shows them to the model before the real question. Pick them from players' liked answers.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import deploy_worker as dw  # noqa: E402

MAX_FEWSHOT = 5


def _namespace(token: str, acct: str) -> str:
    spaces = dw.call("GET", f"/accounts/{acct}/storage/kv/namespaces?per_page=100", token)["result"]
    ns = next((n["id"] for n in spaces if n["title"] == dw.NAME), None)
    if not ns:
        raise SystemExit(f"no KV namespace {dw.NAME}: deploy the worker first")
    return ns


def _get_raw(path: str, token: str) -> bytes:
    import urllib.request
    req = urllib.request.Request(dw.API + path, headers={"Authorization": f"Bearer {token}", "User-Agent": dw.UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def votes() -> list[dict]:
    token, acct = dw.env("CLOUDFLARE_API_TOKEN"), dw.env("CLOUDFLARE_ACCOUNT_ID")
    ns = _namespace(token, acct)
    base = f"/accounts/{acct}/storage/kv/namespaces/{ns}"
    keys, cursor = [], ""
    while True:
        q = "prefix=vote:&limit=1000" + (f"&cursor={urllib.parse.quote(cursor)}" if cursor else "")
        page = dw.call("GET", f"{base}/keys?{q}", token)
        keys += [k["name"] for k in page["result"]]
        cursor = (page.get("result_info") or {}).get("cursor") or ""
        if not cursor:
            break
    out = []
    for k in keys:
        try:
            out.append(json.loads(_get_raw(f"{base}/values/{urllib.parse.quote(k)}", token)))
        except (OSError, ValueError) as e:
            print("skipped", k, e)
    return out


def system_prompt() -> str:
    """ADVISE_SYSTEM from server/worker.js, so the examples train on the prompt the model really gets."""
    src = open(os.path.join(ROOT, "server", "worker.js"), encoding="utf-8").read()
    start = src.index("const ADVISE_SYSTEM = `") + len("const ADVISE_SYSTEM = `")
    return src[start:src.index("`;", start)]


def stats(vs: list[dict]) -> None:
    from collections import Counter
    print(f"{len(vs)} rated answers")
    for key in ("source", "vote", "model", "thinking"):
        print(f"  {key}:", dict(Counter(str(v.get(key)) for v in vs)))
    print("  trainable (player, up):", sum(1 for v in vs if v.get("source") == "player" and v.get("vote") == "up"))


def export(vs: list[dict], path: str, everything: bool) -> None:
    system = system_prompt()
    n = 0
    with open(path, "w", encoding="utf-8") as f:
        for v in vs:
            trainable = v.get("source") == "player" and v.get("vote") == "up"
            if not (trainable or everything):
                continue
            row = {"messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": f"<report>\n{v['report']}\n</report>\n\n<question>{v['question']}</question>"},
                {"role": "assistant", "content": v["answer"]},
            ]}
            if everything:
                row.update(vote=v.get("vote"), source=v.get("source"), model=v.get("model"), trainable=trainable)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            n += 1
    print(f"{path}: {n} examples" + ("" if everything else " (players' liked answers only)"))


def fewshot(path: str | None) -> None:
    token, acct = dw.env("CLOUDFLARE_API_TOKEN"), dw.env("CLOUDFLARE_ACCOUNT_ID")
    base = f"/accounts/{acct}/storage/kv/namespaces/{_namespace(token, acct)}/values/fewshot"
    if path is None:
        dw.call("DELETE", base, token)
        print("few-shot examples removed")
        return
    with open(path, encoding="utf-8") as f:
        ex = json.load(f)
    if not isinstance(ex, list) or not 1 <= len(ex) <= MAX_FEWSHOT or \
            not all(isinstance(e, dict) and all(isinstance(e.get(k), str) and e[k] for k in ("question", "report", "answer"))
                    for e in ex):
        raise SystemExit(f"{path}: need 1-{MAX_FEWSHOT} objects with question, report and answer")
    dw.call("PUT", base, token, json.dumps(ex, ensure_ascii=False).encode("utf-8"), "text/plain; charset=utf-8")
    print(f"{len(ex)} few-shot examples published: the next answers use them")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "stats":
        stats(votes())
    elif cmd == "export" and len(sys.argv) > 2:
        export(votes(), sys.argv[2], "--all" in sys.argv)
    elif cmd == "fewshot" and len(sys.argv) > 2:
        fewshot(None if sys.argv[2] == "--clear" else sys.argv[2])
    else:
        raise SystemExit(__doc__)
