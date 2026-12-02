"""A live progress page for local evals and training: an HTML file that reloads itself every few seconds.

    write(path, state)    state: title, subtitle, done, total, started (time.time()), finished (bool),
                          rows [{hero, question, score, seconds, answer, reference}] for evals,
                          loss [(step, value)] for training, notes [str]

Open the file once in a browser (open_in_browser); every write() updates what it shows.
"""
from __future__ import annotations

import html
import os
import time
from collections import defaultdict

CSS = """
body{background:#0f0c09;color:#ddd1b7;font:15px/1.45 Georgia,'Times New Roman',serif;margin:0;padding:28px 36px}
h1{color:#ecd296;font-weight:normal;letter-spacing:.06em;margin:0 0 2px;font-size:26px}
.sub{color:#8e8371;margin-bottom:22px}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:20px}
.card{background:#1e1813;border:1px solid #70552f;border-radius:4px;padding:12px 16px}
.card b{display:block;color:#ecd296;font-size:26px;font-weight:normal}
.card span{color:#8e8371;font-size:13px}
.bar{height:14px;background:#120e0a;border:1px solid #70552f;border-radius:7px;overflow:hidden;margin:6px 0 22px}
.bar i{display:block;height:100%;background:linear-gradient(90deg,#8a6a35,#ecd296)}
h2{color:#c9a465;font-weight:normal;font-size:17px;margin:22px 0 8px;border-bottom:1px solid #3a2d1e;padding-bottom:4px}
table{border-collapse:collapse;width:100%}
td{padding:5px 8px;border-bottom:1px solid #2a221a;vertical-align:top}
.q td:first-child{width:46%}
.qbar{height:10px;background:#120e0a;border-radius:5px;overflow:hidden}
.qbar i{display:block;height:100%}
.s{font-variant-numeric:tabular-nums;width:56px;text-align:right}
.box{background:#1e1813;border:1px solid #3a2d1e;border-radius:4px;padding:10px 14px;white-space:pre-wrap;font-size:14px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.muted{color:#8e8371}
.done{color:#8fbf6a}
svg{background:#1e1813;border:1px solid #3a2d1e;border-radius:4px}
"""


def _color(s: float) -> str:
    return "#8fbf6a" if s >= 0.8 else "#d6b26a" if s >= 0.5 else "#e0705f"


def _hms(sec: float) -> str:
    sec = int(max(0, sec))
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def _loss_svg(loss: list) -> str:
    if len(loss) < 2:
        return "<p class='muted'>Потери появятся после первых шагов.</p>"
    w, h, pad = 900, 220, 30
    xs = [s for s, _ in loss]
    ys = [v for _, v in loss]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    sx = lambda x: pad + (x - x0) / max(1e-9, x1 - x0) * (w - 2 * pad)  # noqa: E731
    sy = lambda y: h - pad - (y - y0) / max(1e-9, y1 - y0) * (h - 2 * pad)  # noqa: E731
    pts = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in loss)
    return (f"<svg width='{w}' height='{h}'><polyline fill='none' stroke='#ecd296' stroke-width='2' points='{pts}'/>"
            f"<text x='{pad}' y='18' fill='#8e8371' font-size='12'>{y1:.3f}</text>"
            f"<text x='{pad}' y='{h - 8}' fill='#8e8371' font-size='12'>{y0:.3f} · шаг {x1}</text></svg>")


def write(path: str, state: dict) -> None:
    done, total = state.get("done", 0), max(1, state.get("total", 1))
    started = state.get("started", time.time())
    elapsed = time.time() - started
    eta = elapsed / done * (total - done) if done else 0
    finished = state.get("finished", False)
    rows = state.get("rows", [])
    scores = [r["score"] for r in rows if "score" in r]
    mean = sum(scores) / len(scores) if scores else 0.0
    secs = [r["seconds"] for r in rows if "seconds" in r]

    cards = [(f"{done} / {total}", "сделано"), (_hms(elapsed), "прошло"),
             ("готово" if finished else _hms(eta), "осталось" if not finished else "статус")]
    if scores:
        cards.append((f"{mean:.2f}", "средняя оценка (0…1)"))
    elif state.get("loss"):
        cards.append((f"{state['loss'][-1][1]:.3f}", "потери сейчас"))
    else:
        cards.append(("—", "оценка"))

    out = [f"<!doctype html><meta charset='utf-8'>{'' if finished else '<meta http-equiv=refresh content=4>'}"
           f"<title>{html.escape(state.get('title', 'Прогресс'))}</title><style>{CSS}</style>",
           f"<h1>{html.escape(state.get('title', ''))}</h1>",
           f"<div class='sub'>{html.escape(state.get('subtitle', ''))}"
           f"{' · <span class=done>закончено</span>' if finished else ''}</div>",
           "<div class='grid'>" + "".join(f"<div class='card'><b>{v}</b><span>{k}</span></div>" for v, k in cards)
           + "</div>",
           f"<div class='bar'><i style='width:{done / total * 100:.1f}%'></i></div>"]
    if secs:
        out.append(f"<p class='muted'>В среднем {sum(secs) / len(secs):.1f} с на ответ.</p>")
    for n in state.get("notes", []):
        out.append(f"<p class='muted'>{html.escape(n)}</p>")
    if state.get("loss") is not None:
        out.append("<h2>Потери при обучении (чем ниже, тем лучше модель повторяет эталоны)</h2>")
        out.append(_loss_svg(state["loss"]))
    if scores:
        by_q = defaultdict(list)
        for r in rows:
            by_q[r["question"]].append(r["score"])
        out.append("<h2>Оценка по вопросам</h2><table class='q'>")
        for q, v in by_q.items():
            m = sum(v) / len(v)
            out.append(f"<tr><td>{html.escape(q)}</td><td><div class='qbar'><i style='width:{m * 100:.0f}%;"
                       f"background:{_color(m)}'></i></div></td><td class='s'>{m:.2f}</td>"
                       f"<td class='s muted'>{len(v)}</td></tr>")
        out.append("</table>")
        last = rows[-1]
        out.append("<h2>Последний ответ</h2>"
                   f"<p class='muted'>{html.escape(last['hero'])} · {html.escape(last['question'])} · "
                   f"оценка <b style='color:{_color(last['score'])}'>{last['score']:.2f}</b></p>"
                   "<div class='two'>"
                   f"<div><p class='muted'>Модель</p><div class='box'>{html.escape(last.get('answer', ''))}</div></div>"
                   f"<div><p class='muted'>Эталон из расчётов</p><div class='box'>"
                   f"{html.escape(last.get('reference', ''))}</div></div></div>")
        out.append("<h2>Все ответы</h2><table>")
        for r in reversed(rows):
            out.append(f"<tr><td class='s' style='color:{_color(r['score'])}'>{r['score']:.2f}</td>"
                       f"<td>{html.escape(r['hero'])}</td><td>{html.escape(r['question'])}</td>"
                       f"<td class='s muted'>{r.get('seconds', 0):.0f} с</td></tr>")
        out.append("</table>")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    os.replace(tmp, path)   # the browser never reads a half-written page


def open_in_browser(path: str) -> None:
    try:
        os.startfile(os.path.abspath(path))   # Windows
    except (AttributeError, OSError):
        import webbrowser
        webbrowser.open("file://" + os.path.abspath(path))
