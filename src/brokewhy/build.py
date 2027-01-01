"""Read errors printed by compilers, which have a place but no stack trace."""
from __future__ import annotations

import re
from typing import List

from .traces import Event, Frame

RULES = [
    ("java", re.compile(r"^(?:\[ERROR\] )?(.+?\.java):(?:(\d+)|\[(\d+),\d+\]):? (?:error: )?(.+)$")),
    ("go", re.compile(r"^(?:vet: )?(\.{0,2}/?[\w./-]+\.go):(\d+):\d+: (.+)$")),
    ("typescript", re.compile(r"^(.+?\.tsx?)(?:\((\d+),\d+\): |:(\d+):\d+ - )(error TS\d+: .+)$")),
    ("csharp", re.compile(r"^\s*(.+?\.cs)\((\d+),\d+\): (error CS\d+: .+?)(?: \[.+\])?$")),
]


def parse_build(text: str, source: str = "") -> List[Event]:
    out, seen, L = [], set(), text.replace("\r\n", "\n").split("\n")
    for i, l in enumerate(L):
        for lang, rx in RULES:
            m = rx.match(l)
            if not m:
                continue
            g = [x for x in m.groups() if x is not None]
            file, line, msg = g[0], int(g[1]), g[2]
            if lang == "java":
                if "error" not in l.lower():
                    break
                for t in L[i + 1:i + 6]:             # javac names the symbol a few lines below
                    s = re.match(r"^\s*symbol:\s+(.*)$", t)
                    if s:
                        msg += "; symbol: " + s.group(1)
                        break
                    if rx.match(t):
                        break
            if (file, line, msg) not in seen:
                seen.add((file, line, msg))
                out.append(Event(lang, "CompileError", msg.strip(), [Frame(file, line)], None, source, i + 1))
            break
    return out
