"""Show the problems as text, JSON, or a file for GitHub code scanning."""
from __future__ import annotations

import json
import re
from typing import List

from . import __version__
from .explain import explain

COLOR = {"FIX NOW": "31;1", "CHECK": "33;1", "OUTSIDE": "36", "LIKELY FIXED": "32", "dim": "2"}
CONTROL = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
SECRET = re.compile(r"(?i)((?:password|passwd|secret|token|api[_-]?key|authorization)['\"]?\s*(?:=>|[:=])\s*['\"]?)[^\s'\",)]+")
EMAIL = re.compile(r"([\w.+-])[\w.+-]*@([\w-]+\.[\w.-]+)")


def clean(s: str, limit: int = 160) -> str:
    """Logs can hold terminal commands and personal data. Hide both."""
    s = CONTROL.sub("?", re.sub(r"\s+", " ", re.sub(r"\(SQL: .*|\(Connection: .*", "", s, flags=re.S))).strip()
    s = SECRET.sub(r"\1***", EMAIL.sub(r"\1***@\2", s))
    s = re.sub(r"(?<![\w.#])(?:\+?\d[\d -]{8,}\d)(?![\w.])", "***", s)
    return s if len(s) <= limit else s[:limit - 3] + "..."


def paint(s: str, key: str, on: bool) -> str:
    return f"\033[{COLOR[key]}m{s}\033[0m" if on else s


def text(problems: List, color: bool = False, notes: List[str] = ()) -> str:
    out = []
    for i, p in enumerate(problems, 1):
        where = f"{p.file}:{p.line}" if p.file and p.line else p.file or "outside this project"
        out.append(f"{i}. {paint(p.status, p.status, color)}  {clean(where)}")
        out.append(f"   error    {clean(p.event.kind)}: {clean(p.event.message)}")
        what, todo = explain(p.event)
        if what:
            out.append(f"   meaning  {clean(what, 220)}")
        if p.found_by == "log" and (p.count > 1 or p.last):
            s = f"{p.count} time{'s' if p.count != 1 else ''}"
            if p.last:
                s += f", first {p.first[:16]}, last {p.last[:16]}" if p.first != p.last else f", at {p.last[:16]}"
            out.append(f"   seen     {s}")
        v = p.verdict
        if v and v.suspects:
            s = v.suspects[0]
            out.append(f"   {'origin  ' if v.strong else 'maybe   '} {s.commit.sha[:7]}  {s.commit.date}  \"{clean(s.commit.subject, 80)}\"")
            out.append(f"   because  it {clean('; it '.join(s.reasons[:2]))}")
            if not v.strong and len(v.suspects) > 1:
                n = v.suspects[1]
                out.append(f"   or       {n.commit.sha[:7]}  {n.commit.date}  \"{clean(n.commit.subject, 80)}\"")
        elif v and v.note:
            out.append(f"   origin   not found. {clean(v.note)}")
        if p.fixed_by:
            out.append(f"   changed  {p.fixed_by.sha[:7]}  {p.fixed_by.date}  \"{clean(p.fixed_by.subject, 80)}\" came after the last error")
        elif todo:
            out.append(f"   next     {clean(todo)}")
        out.append("")
    n = {k: sum(p.status == k for p in problems) for k in ("FIX NOW", "CHECK", "OUTSIDE", "LIKELY FIXED")}
    if problems:
        out.append(f"{n['FIX NOW']} to fix, {n['CHECK']} to check, {n['LIKELY FIXED']} likely fixed"
                   + (f", {n['OUTSIDE']} outside this project" if n["OUTSIDE"] else "") + ".")
    else:
        out.append("No errors found.")
    out += list(notes)
    return "\n".join(out)


def as_json(problems: List, notes: List[str] = ()) -> str:
    def one(p):
        what, todo = explain(p.event)
        v = p.verdict
        return {"status": p.status, "file": p.file, "line": p.line, "language": p.event.lang, "kind": p.event.kind,
                "message": clean(p.event.message, 400), "meaning": what, "next": todo, "count": p.count,
                "first": p.first, "last": p.last, "found_by": p.found_by,
                "strong": bool(v and v.strong), "note": v.note if v else "",
                "suspects": [{"commit": s.commit.sha, "date": s.commit.date, "subject": clean(s.commit.subject),
                              "score": round(s.score, 2), "reasons": s.reasons} for s in (v.suspects if v else [])],
                "changed_after": p.fixed_by.sha if p.fixed_by else None}
    return json.dumps({"version": __version__, "problems": [one(p) for p in problems], "notes": list(notes)}, indent=2)


def as_sarif(problems: List) -> str:
    level = {"FIX NOW": "error", "CHECK": "warning", "LIKELY FIXED": "note", "OUTSIDE": "note"}
    live = [p for p in problems if p.file]
    kinds = sorted({p.event.kind for p in live})

    def msg(p):
        s = f"{clean(p.event.message)}"
        if p.verdict and p.verdict.suspects:
            x = p.verdict.suspects[0]
            s += f" {'Origin' if p.verdict.strong else 'Possible origin'}: {x.commit.sha[:7]} \"{clean(x.commit.subject, 80)}\"."
        return s
    return json.dumps({"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0", "runs": [{
        "tool": {"driver": {"name": "brokewhy", "version": __version__,
                            "rules": [{"id": k, "shortDescription": {"text": k}} for k in kinds]}},
        "results": [{"ruleId": p.event.kind, "level": level[p.status], "message": {"text": msg(p)},
                     "locations": [{"physicalLocation": {"artifactLocation": {"uri": p.file},
                                                         "region": {"startLine": max(1, p.line)}}}]} for p in live]}]}, indent=2)
