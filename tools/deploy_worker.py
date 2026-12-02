"""Deploy the hero-code server (server/worker.js) to Cloudflare Workers, no Node.js needed.

    setx CLOUDFLARE_API_TOKEN ...    (token from the "Edit Cloudflare Workers" template)
    setx CLOUDFLARE_ACCOUNT_ID ...
    python tools/deploy_worker.py [subdomain]     (the subdomain is made only if the account has none)

Creates the KV namespace "dos2b-heroes" if missing, uploads the worker with it bound as HEROES, turns on
its workers.dev address, writes that address into dos2builder/cloud.py (SERVER) and checks a round trip.
Run it again after changing server/worker.js.

The hero advisor (/advise) answers with a free Workers AI model (ADVISE_AI_MODEL below, any text model from
https://developers.cloudflare.com/workers-ai/models/ that the account's plan allows). With the Worker secret
ANTHROPIC_API_KEY it answers with Claude Haiku instead. Set it once in the Cloudflare dashboard
(Workers -> dos2b-heroes -> Settings -> Variables and Secrets -> Add, type Secret), or set ANTHROPIC_API_KEY
in the environment and this script uploads it. Redeploys keep the secret (keep_bindings).
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "dos2b-heroes"
API = "https://api.cloudflare.com/client/v4"
UA = "DOS2Builder-deploy"
# per-IP limits (Workers Rate Limiting; period is 10 or 60 s). A player shares a hero or opens a code a few
# times a minute at most; cloud.fetch asks up to 3 times for a fresh code.
# namespace_id: any number, unique within the Cloudflare account.
# the free advisor model (Workers AI, 10 000 Neurons a day free); change it here and redeploy
ADVISE_AI_MODEL = "@cf/google/gemma-4-26b-a4b-it"

RATE_LIMITS = [
    {"type": "ratelimit", "name": "SHARE_LIMIT", "namespace_id": "4801", "simple": {"limit": 5, "period": 60}},
    {"type": "ratelimit", "name": "LOOKUP_LIMIT", "namespace_id": "4802", "simple": {"limit": 30, "period": 60}},
    # the advisor costs money (or the free daily allowance) per question: a few a minute from one player is plenty
    {"type": "ratelimit", "name": "ADVISE_LIMIT", "namespace_id": "4803", "simple": {"limit": 3, "period": 60}},
]


def env(name: str, required: bool = True) -> str:
    v = os.environ.get(name, "").strip()
    if not v and sys.platform == "win32":   # set with setx after this terminal started
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                v = str(winreg.QueryValueEx(k, name)[0]).strip()
        except OSError:
            pass
    if not v and required:
        raise SystemExit(f"{name} is not set (setx {name} ...)")
    return v


def call(method: str, path: str, token: str, body: bytes | None = None, ctype: str = "application/json"):
    req = urllib.request.Request(API + path, data=body, method=method,
                                 headers={"Authorization": f"Bearer {token}", "User-Agent": UA,
                                          "Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        raise SystemExit(f"{method} {path}: HTTP {e.code}\n{text}") from e


def main():
    token, acct = env("CLOUDFLARE_API_TOKEN"), env("CLOUDFLARE_ACCOUNT_ID")
    base = f"/accounts/{acct}"

    try:
        sub = call("GET", f"{base}/workers/subdomain", token).get("result") or {}
    except SystemExit:   # no workers.dev subdomain yet: make one (python tools/deploy_worker.py <name>)
        sub = {}
    if not sub.get("subdomain"):
        want = sys.argv[1] if len(sys.argv) > 1 else "dos2b-" + uuid.uuid4().hex[:6]
        sub = call("PUT", f"{base}/workers/subdomain", token, json.dumps({"subdomain": want}).encode())["result"]
        print("workers.dev subdomain created")
    print("workers.dev subdomain:", sub["subdomain"])

    spaces = call("GET", f"{base}/storage/kv/namespaces?per_page=100", token)["result"]
    ns = next((n["id"] for n in spaces if n["title"] == NAME), None)
    if not ns:
        ns = call("POST", f"{base}/storage/kv/namespaces", token, json.dumps({"title": NAME}).encode())["result"]["id"]
        print("KV namespace created")
    print("KV namespace:", ns)

    with open(os.path.join(ROOT, "server", "worker.js"), "rb") as f:
        script = f.read()
    meta = {"main_module": "worker.js", "compatibility_date": "2024-11-01",
            "bindings": [{"type": "kv_namespace", "name": "HEROES", "namespace_id": ns},
                         {"type": "ai", "name": "AI"},
                         {"type": "plain_text", "name": "ADVISE_AI_MODEL", "text": ADVISE_AI_MODEL}] + RATE_LIMITS,
            "keep_bindings": ["secret_text"]}   # the API key set in the dashboard survives a redeploy
    b = uuid.uuid4().hex
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"metadata\"\r\nContent-Type: application/json\r\n\r\n"
            + json.dumps(meta) + "\r\n"
            f"--{b}\r\nContent-Disposition: form-data; name=\"worker.js\"; filename=\"worker.js\"\r\n"
            "Content-Type: application/javascript+module\r\n\r\n").encode() + script + f"\r\n--{b}--\r\n".encode()
    call("PUT", f"{base}/workers/scripts/{NAME}", token, body, f"multipart/form-data; boundary={b}")
    print("worker uploaded")
    key = env("ANTHROPIC_API_KEY", required=False)
    if key:
        call("PUT", f"{base}/workers/scripts/{NAME}/secrets", token,
             json.dumps({"name": "ANTHROPIC_API_KEY", "text": key, "type": "secret_text"}).encode())
        print("advisor key uploaded")
    call("POST", f"{base}/workers/scripts/{NAME}/subdomain", token, json.dumps({"enabled": True}).encode())
    url = f"https://{NAME}.{sub['subdomain']}.workers.dev"
    print("address:", url)

    path = os.path.join(ROOT, "dos2builder", "cloud.py")
    with open(path, encoding="utf-8") as f:
        src = f.read()
    src = re.sub(r'^SERVER = ".*"', f'SERVER = "{url}"', src, count=1, flags=re.M)
    with open(path, "w", encoding="utf-8") as f:
        f.write(src)
    print("dos2builder/cloud.py updated")

    sys.path.insert(0, ROOT)
    import importlib
    import time

    from dos2builder import cloud
    importlib.reload(cloud)
    from dos2builder.model import Build
    for attempt in range(6):   # a fresh workers.dev address takes a few seconds to answer
        try:
            code = cloud.upload(Build(name="Проверка"))
            back = cloud.fetch(code)
            print(f"round trip ok: {cloud.pretty(code)} -> {back.name}")
            return
        except Exception as e:  # noqa: BLE001
            print("not answering yet:", e)
            time.sleep(5)
    raise SystemExit("deployed, but the round trip failed: check the dashboard")


if __name__ == "__main__":
    main()
