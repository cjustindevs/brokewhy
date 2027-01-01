"""Join repeated errors into one problem, and decide what needs attention first."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .repo import Repo
from .traces import Event

WARN = {"Warning", "Notice", "Deprecated", "DeprecationWarning", "UserWarning"}


@dataclass
class Problem:
    event: Event                    # the first time it was seen
    file: str                       # the project file to open, or ""
    line: int
    count: int = 1
    first: Optional[str] = None
    last: Optional[str] = None
    status: str = "FIX NOW"
    verdict: object = None
    fixed_by: object = None
    sources: List[str] = field(default_factory=list)
    found_by: str = "log"


def shape(msg: str) -> str:
    """The message without the parts that change on every run."""
    m = re.sub(r"\(SQL: .*", "", msg, flags=re.S)
    m = re.sub(r"0x[0-9a-fA-F]+|[0-9a-fA-F]{8}-[0-9a-fA-F-]{27}", "#", m)
    m = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "@", m)
    m = re.sub(r"\d+", "#", m)
    return re.sub(r"\s+", " ", m).strip()[:200]


def home(ev: Event, repo: Optional[Repo]):
    """The innermost frame that belongs to this project."""
    from .suspect import TEST
    spare = None
    for f in ev.frames:
        if not repo:
            return f.file, f.line
        got = repo.locate(f.file)
        if got:
            if not TEST.search(got):
                return got, f.line
            spare = spare or (got, f.line)
    return spare or ("", 0)


def group(events: List[Event], repo: Optional[Repo]) -> List[Problem]:
    found: Dict[tuple, Problem] = {}
    for ev in events:
        file, line = home(ev, repo)
        key = (ev.kind, shape(ev.message), file or (ev.frames[0].file if ev.frames else ""), line if ev.kind == "CompileError" else 0)
        p = found.get(key)
        if p is None:
            p = found[key] = Problem(ev, file, line, 0, ev.time, ev.time)
            p.status = "CHECK" if ev.kind in WARN else "FIX NOW"
        p.count += 1
        if ev.time:
            if not p.first or ev.time < p.first:
                p.first, p.event, p.line = ev.time, ev, line or p.line
            if not p.last or ev.time > p.last:
                p.last = ev.time
        if ev.source not in p.sources:
            p.sources.append(ev.source)
    return list(found.values())


ORDER = {"FIX NOW": 0, "CHECK": 1, "OUTSIDE": 2, "LIKELY FIXED": 3}


def sort(problems: List[Problem]) -> List[Problem]:
    def key(p: Problem):
        newest = "".join(chr(0x10FFFF - ord(c)) for c in (p.last or ""))
        return ORDER[p.status], not p.last, newest, -p.count, p.file, p.line
    return sorted(problems, key=key)
