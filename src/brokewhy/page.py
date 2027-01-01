"""One self-contained page with the results. It loads nothing from the internet."""
from __future__ import annotations

import html
import os
from urllib.parse import quote
from typing import List

from . import __version__
from .explain import explain
from .report import clean

ICON = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512" role="img" aria-label="brokewhy"><title>brokewhy</title><rect width="512" height="512" rx="116" fill="#ffc62e"/><g transform="translate(246.0 436.0) scale(2.3) translate(0 -70)"><path d="M13 -68.8L6 -47 L25 -41 L22 -22 L45 -27 L66.5 -22A70 70 0 1 1 13 -68.8Z" fill="#3f74ff"/><path d="M69 8A70 70 0 0 1 -18 67.6C30 62 54 34 56 -24.6L66.5 -22Q69 -8 69 8Z" fill="#1c3fc4" opacity=".45"/><path d="M6 -47L-9 -36L-1 -22" fill="none" stroke="#1c3fc4" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/><g transform="translate(15 -17) rotate(14 42 -46)"><path d="M13 -68.8L6 -47 L25 -41 L22 -22 L45 -27 L66.5 -22A70 70 0 0 0 13 -68.8Z" fill="#3f74ff"/></g><g transform="translate(-41 -33) rotate(-42)"><rect x="-21" y="-9" width="42" height="18" rx="9" fill="#ffe3b8"/><g fill="#d79b57"><circle cx="-4" cy="-3" r="1.8"/><circle cx="4" cy="-3" r="1.8"/><circle cx="-4" cy="3" r="1.8"/><circle cx="4" cy="3" r="1.8"/></g></g><ellipse cx="-22" cy="6" rx="14.5" ry="17.5" fill="#fff"/><ellipse cx="22" cy="6" rx="14.5" ry="17.5" fill="#fff"/><circle cx="-17" cy="1" r="8.5" fill="#0c1030"/><circle cx="27" cy="1" r="8.5" fill="#0c1030"/><ellipse cx="2" cy="40" rx="8" ry="9.5" fill="#0c1030"/></g></svg>'''
CSS = """
:root{--ink:#1b1f24;--soft:#5b6570;--line:#d9dee3;--bg:#fff;--side:#f4f6f8;--red:#c62828;--amber:#9a5b00;--green:#1c7a3d;--blue:#1559b5;--code:#f4f6f8}
@media(prefers-color-scheme:dark){:root{--ink:#e7eaee;--soft:#9aa5b1;--line:#323a43;--bg:#171b20;--side:#1e242b;--red:#ff8a80;--amber:#f0b45a;--green:#7bd69a;--blue:#8ab8ff;--code:#1e242b}}
*{box-sizing:border-box}body{margin:0;font:16px/1.55 "Segoe UI",system-ui,sans-serif;color:var(--ink);background:var(--bg)}
main{max-width:62rem;margin:0 auto;padding:2.2rem 1.2rem 4rem}h1{font-size:1.7rem;margin:0;line-height:1.25;text-wrap:balance}
main>svg{width:3.5rem;height:3.5rem;display:block;margin-bottom:1rem}.sub{color:var(--soft);margin:.3rem 0 1.8rem}a{color:var(--blue)}
.map{border-collapse:collapse;width:100%;margin:0 0 2.4rem}.map th{text-align:left;font-weight:600;color:var(--soft);font-size:.9rem}
.map td,.map th{padding:.45rem .8rem .45rem 0;border-bottom:1px solid var(--line);vertical-align:top}.map td:last-child,.map th:last-child{text-align:right;padding-right:0;font-variant-numeric:tabular-nums}
.path{font-family:Consolas,ui-monospace,monospace;font-size:.92em;overflow-wrap:anywhere}
section{border-top:3px solid var(--line);padding:1.1rem 0 1.6rem}section.fix{border-color:var(--red)}section.check{border-color:var(--amber)}section.done{border-color:var(--green)}
h2{font-size:1.15rem;margin:0 0 .2rem}.tag{font-weight:600;font-size:.9rem}.fix .tag,.map .fix{color:var(--red)}.check .tag,.map .check{color:var(--amber)}.done .tag,.map .done{color:var(--green)}
.err{font-family:Consolas,ui-monospace,monospace;font-size:.92rem;background:var(--code);padding:.55rem .75rem;margin:.6rem 0;overflow-wrap:anywhere}
pre{font-family:Consolas,ui-monospace,monospace;font-size:.88rem;line-height:1.5;background:var(--code);margin:.6rem 0;padding:.6rem 0;overflow-x:auto}pre span{display:block;padding:0 .75rem;white-space:pre}pre b{font-weight:400;color:var(--soft);display:inline-block;width:3.2em}
pre .hit{background:color-mix(in srgb,var(--red) 16%,transparent)}dl{display:grid;grid-template-columns:7.5rem 1fr;gap:.35rem 1rem;margin:.8rem 0 0}dt{color:var(--soft)}dd{margin:0;overflow-wrap:anywhere}
@media(max-width:34rem){dl{grid-template-columns:1fr;gap:0}dd{margin-bottom:.5rem}}
"""
KIND = {"FIX NOW": ("fix", "Fix now"), "CHECK": ("check", "Check"), "LIKELY FIXED": ("done", "Likely fixed"), "OUTSIDE": ("", "Outside this project")}


def _code(root: str, file: str, line: int) -> str:
    try:
        with open(os.path.join(root, file), encoding="utf-8", errors="replace") as f:
            text = f.read().split("\n")
    except OSError:
        return ""
    if not 1 <= line <= len(text):
        return ""
    a, b = max(1, line - 3), min(len(text), line + 2)
    return "<pre>" + "".join(f'<span{" class=hit" if n == line else ""}><b>{n}</b>{html.escape(clean(text[n - 1].rstrip(), 200) if not text[n - 1][:1].isspace() else " " * (len(text[n - 1]) - len(text[n - 1].lstrip())) + clean(text[n - 1], 200))}</span>'
                             for n in range(a, b + 1)) + "</pre>"


def page(problems: List, root: str, notes: List[str] = ()) -> str:
    e = html.escape
    live = [p for p in problems if p.status in ("FIX NOW", "CHECK")]
    name = os.path.basename(os.path.abspath(root)) or "project"
    files = {}
    for p in live:
        if p.file:
            f = files.setdefault(p.file, [p.status, 0])
            f[1] += p.count
            f[0] = "FIX NOW" if "FIX NOW" in (f[0], p.status) else f[0]
    bad = sum(v[0] == "FIX NOW" for v in files.values())
    head = f"{bad} file{'s need' if bad != 1 else ' needs'} fixing in {e(name)}" if bad else f"Nothing to fix in {e(name)}"
    out = [f"{ICON}<h1>{head}</h1><p class=sub>{e(' '.join(notes))}</p>"]
    if files:
        out.append("<table class=map><tr><th>File</th><th>Status</th><th>Errors</th></tr>")
        for f, (st, n) in sorted(files.items(), key=lambda x: (x[1][0] != "FIX NOW", -x[1][1])):
            out.append(f"<tr><td class=path>{e(f)}</td><td class={KIND[st][0]}>{KIND[st][1]}</td><td>{n}</td></tr>")
        out.append("</table>")
    for p in problems:
        cls, tag = KIND[p.status]
        where = f"{p.file}:{p.line}" if p.file and p.line else p.file or "Outside this project"
        what, todo = explain(p.event)
        out.append(f'<section class="{cls}"><span class=tag>{tag}</span><h2 class=path>{e(clean(where))}</h2>')
        if what:
            out.append(f"<div>{e(clean(what, 220))}</div>")
        out.append(f"<div class=err>{e(clean(p.event.kind))}: {e(clean(p.event.message, 300))}</div>")
        if p.file and p.line and p.status != "LIKELY FIXED":
            out.append(_code(root, p.file, p.line))
        out.append("<dl>")
        if p.last:
            out.append(f"<dt>Seen</dt><dd>{p.count} time{'s' if p.count != 1 else ''}, last on {e(p.last[:16])}</dd>")
        v = p.verdict
        if v and v.suspects:
            s = v.suspects[0]
            out.append(f"<dt>{'Origin' if v.strong else 'Possible origin'}</dt><dd><span class=path>{s.commit.sha[:7]}</span> {e(clean(s.commit.subject, 120))}<br>{s.commit.date}. It {e(clean('; it '.join(s.reasons[:2])))}.</dd>")
            if not v.strong and len(v.suspects) > 1:
                s = v.suspects[1]
                out.append(f"<dt>Or</dt><dd><span class=path>{s.commit.sha[:7]}</span> {e(clean(s.commit.subject, 120))}</dd>")
        elif v and v.note:
            out.append(f"<dt>Origin</dt><dd>Not found. {e(clean(v.note))}</dd>")
        if p.fixed_by:
            out.append(f"<dt>Changed</dt><dd><span class=path>{p.fixed_by.sha[:7]}</span> {e(clean(p.fixed_by.subject, 120))}, after the last error</dd>")
        elif todo:
            out.append(f"<dt>Next</dt><dd>{e(todo)}</dd>")
        out.append("</dl></section>")
    return (f'<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">'
            f"<title>brokewhy: {e(name)}</title><link rel=icon href='data:image/svg+xml,{quote(ICON)}'><style>{CSS}</style><main>{''.join(out)}"
            f"<p class=sub>brokewhy {__version__}. The origin is the most likely commit, not proof, unless the page says a version could not be read.</p></main></html>")
