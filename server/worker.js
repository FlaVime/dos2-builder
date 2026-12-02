// DOS2 Builder hero codes: a tiny Cloudflare Worker.
//
//   POST /hero          body: a hero code "DOS2B1:..." (the app's long code)  ->  {"code": "482917", "days": 90}
//   GET  /hero/<code>   ->  the long code, or 404
//
// A short code is six digits, easy to say aloud ("482 917"); spaces and dashes in it do not matter.
// The same hero shared twice gets the same code while it lives. Codes expire after 90 days.
// Storage: the KV namespace bound as HEROES. Deployed by tools/deploy_worker.py.
//
// Rate limits per IP (Workers Rate Limiting bindings, set up by tools/deploy_worker.py): SHARE_LIMIT for
// POST, LOOKUP_LIMIT for GET. Over the limit -> 429. They keep one script from spending the KV quota
// (each new hero is 2 writes) or walking through all 900 000 codes. Counters are per Cloudflare location
// and approximate, which is fine for this. Without the bindings (an old deploy) nothing is limited.

const TTL_DAYS = 90;
const MAX_BYTES = 32 * 1024;   // a hero is about 2 KB

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8" },
  });
}

function normalize(text) {
  return (text.match(/\d/g) || []).join("");
}

function newCode() {
  const a = new Uint32Array(1);
  crypto.getRandomValues(a);
  return String(100000 + (a[0] % 900000));   // never starts with 0: nothing to lose when read aloud
}

async function sha256(text) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(d)].map(x => x.toString(16).padStart(2, "0")).join("");
}

async function limited(limiter, req) {
  if (!limiter) return false;
  const ip = req.headers.get("cf-connecting-ip") || "unknown";
  const { success } = await limiter.limit({ key: ip });
  return !success;
}

function tooMany() {
  return new Response(JSON.stringify({ error: "too many requests, wait a minute" }), {
    status: 429,
    headers: { "content-type": "application/json; charset=utf-8", "retry-after": "60" },
  });
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const ttl = TTL_DAYS * 86400;

    if (req.method === "POST" && url.pathname === "/hero") {
      if (await limited(env.SHARE_LIMIT, req)) return tooMany();
      const body = (await req.text()).trim();
      if (body.length > MAX_BYTES || !/^DOS2B1:[A-Za-z0-9_-]+$/.test(body)) {
        return json({ error: "not a hero code" }, 400);
      }
      const key = "h:" + await sha256(body);   // the same hero again: the same code
      const known = await env.HEROES.get(key);
      if (known && /^\d{6}$/.test(known) && await env.HEROES.get(known) !== null) {
        return json({ code: known, days: TTL_DAYS });
      }
      for (let i = 0; i < 10; i++) {
        const code = newCode();
        if (await env.HEROES.get(code) === null) {
          await env.HEROES.put(code, body, { expirationTtl: ttl });
          await env.HEROES.put(key, code, { expirationTtl: ttl });
          return json({ code, days: TTL_DAYS });
        }
      }
      return json({ error: "no free code, try again" }, 503);
    }

    if (req.method === "GET" && url.pathname.startsWith("/hero/")) {
      if (await limited(env.LOOKUP_LIMIT, req)) return tooMany();
      const code = normalize(decodeURIComponent(url.pathname.slice(6)));
      const hero = /^\d{6}$/.test(code) ? await env.HEROES.get(code) : null;
      if (hero === null) return json({ error: "no such code" }, 404);
      return new Response(hero, { headers: { "content-type": "text/plain; charset=utf-8" } });
    }

    return json({ service: "dos2-builder hero codes" });
  },
};
