"""Read error messages and stack traces from logs, in eight languages."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class Frame:
    file: str
    line: int
    func: str = ""


@dataclass
class Event:
    lang: str
    kind: str                      # TypeError, NullPointerException, ...
    message: str
    frames: List[Frame] = field(default_factory=list)   # innermost first
    time: Optional[str] = None     # 2026-12-28 19:12:01, as written in the log
    source: str = ""               # log file
    at: int = 0                    # line of the log


TIME = re.compile(r"(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d:\d\d)")
PY_HEAD = "Traceback (most recent call last):"
PY_FRAME = re.compile(r'^\s*File "([^"]+)", line (\d+)(?:, in (.+))?$')
PY_ERROR = re.compile(r"^([A-Za-z_][\w.]*(?:Error|Exception|Warning|Exit|Interrupt|Iteration|Timeout|NotFound|DoesNotExist)|[A-Za-z_][\w]*\.[\w.]+)(?:: ?(.*))?$")
PT_LOC = re.compile(r"^([^\s:][^:\n]*\.py):(\d+): (?:in (\S+)|([A-Za-z_][\w.]*)?)\s*$")
PT_E = re.compile(r"^E\s{3,}([A-Za-z_][\w.]*(?:Error|Exception|Failed|Exit)): ?(.*)$")
JS_ERROR = re.compile(r"^(?:Uncaught |\[cause\]: |.*?\s)?((?:[A-Z][A-Za-z]*)?(?:Error|Exception))(?: \[[A-Z_]+\])?: (.*)$")
JS_FRAME = re.compile(r"^\s+at (?:(.*?) \()?(?:file://)?((?:[A-Za-z]:)?[^():\s][^()]*?):(\d+):\d+\)?\s*(?:\{)?$")
PHP_FATAL = re.compile(r"(?:PHP )?(Fatal error|Warning|Notice|Deprecated|Parse error|Recoverable fatal error): +(.*?) in (/?[^\s:][^:]*?\.\w+)(?::(\d+)| on line (\d+))\s*$")
PHP_FRAME = re.compile(r"^#\d+ (/?[^(]+?)\((\d+)\): (.*)$")
LARAVEL = re.compile(r"^\[(\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d)[^\]]*\] \w+\.(ERROR|CRITICAL|ALERT|EMERGENCY|WARNING): (.*)$")
LARAVEL_EXC = re.compile(r"\[object\] \(([\w\\]+)\(code: [^)]*\): (.*?) at (/?[^\s:][^:]*?\.\w+):(\d+)\)")
VIEW = re.compile(r"\(View: ([^)]+)\)")
JAVA_ERROR = re.compile(r"^(?:Exception in thread \"[^\"]*\" |Caused by: |.*?\s)?((?:[a-z_][\w]*\.)+[A-Z][\w$]*(?:Exception|Error|Throwable)\w*)(?:: (.*))?$")
JAVA_FRAME = re.compile(r"^\s+at (?:[\w.]+/)?((?:[\w$]+\.)*[\w$]+)\.([\w$<>]+)\(([\w$]+\.\w+):(\d+)\)")
CS_ERROR = re.compile(r"^(?:Unhandled exception\. | ---> |.*?\s)?((?:[A-Z]\w*\.)+[A-Z]\w*(?:Exception|Error))(?: \([^)]*\))?: (.*)$")
CS_FRAME = re.compile(r"^\s+at (.+?)\(.*?\) in (.+?):line (\d+)")
RB_ERROR = re.compile(r"^(?:.*?\s)?([^\s:][^:]*\.(?:rb|erb|rake|ru)):(\d+):in [`'](.+?)': (.*?) \(([A-Z][\w:]*)\)\s*$")
RB_TOP = re.compile(r"^([^\s:][^:]*\.(?:rb|erb|rake|ru)):(\d+): (.*?) \(([A-Z][\w:]*)\)\s*$")
RB_FRAME = re.compile(r"^\s*(?:from )?([^\s:][^:]*\.(?:rb|erb|rake|ru)):(\d+):in [`'](.+?)'")
RAILS = re.compile(r"^(?:\[[^\]]*\]\s*)?([A-Z][\w:]*(?:Error|Invalid|NotFound|Missing\w*)) \((.*)\):?\s*$")
GO_PANIC = re.compile(r"^(?:.*?\s)?panic: (.*?)(?: \[recovered\])?$")
GO_FRAME = re.compile(r"^\t(.+?\.go):(\d+)(?: \+0x[0-9a-f]+)?$")


def _clock(lines: List[str], i: int) -> Optional[str]:
    for k in range(i, max(-1, i - 4), -1):
        m = TIME.search(lines[k])
        if m:
            return f"{m.group(1)} {m.group(2)}"
    return None


def _php_kind(name: str) -> str:
    return name.rsplit("\\", 1)[-1]


def parse(text: str, source: str = "") -> List[Event]:
    lines = text.replace("\r\n", "\n").split("\n")
    out: List[Event] = []
    i = 0
    while i < len(lines):
        got = None
        for reader in (_laravel, _python, _pytest, _php, _go, _ruby, _java, _csharp, _js):
            got = reader(lines, i)
            if got:
                break
        if got:
            ev, j = got
            ev.source, ev.at = source, i + 1
            ev.time = ev.time or _clock(lines, i)
            out.append(ev)
            i = max(j, i + 1)
        else:
            i += 1
    return out


Got = Optional[Tuple[Event, int]]


def _python(L: List[str], i: int) -> Got:
    if not L[i].rstrip().endswith(PY_HEAD) and not L[i].startswith('  File "'):
        return None
    syntax_only = L[i].startswith('  File "')
    first = None
    while True:
        j = i if syntax_only else i + 1
        frames: List[Frame] = []
        kind = msg = ""
        while j < len(L):
            m = PY_FRAME.match(L[j])
            if m:
                frames.append(Frame(m.group(1), int(m.group(2)), m.group(3) or ""))
            elif L[j].strip() and not L[j].startswith(" "):
                e = PY_ERROR.match(L[j].strip()) or (frames and re.match(r"^([A-Z]\w*)(?:: ?(.*))?$", L[j].strip()))
                if e:
                    kind, msg = e.group(1).rsplit(".", 1)[-1], (e.group(2) or "").strip()
                    j += 1
                break
            elif L[j].startswith("    ") or not L[j].strip() or L[j].startswith("  ["):
                if not L[j].strip() and syntax_only:
                    break
            j += 1
        if not frames or not kind or (syntax_only and kind not in ("SyntaxError", "IndentationError", "TabError")):
            return first
        ev = Event("python", kind, msg, frames[::-1], _clock(L, i))
        # a chained error: keep the first one when the log says it was the direct cause
        k = j
        while k < len(L) and not L[k].strip():
            k += 1
        link = L[k].strip() if k < len(L) else ""
        direct = link.startswith("The above exception was the direct cause")
        if direct or link.startswith("During handling of the above exception"):
            n = k + 1
            while n < len(L) and not L[n].strip():
                n += 1
            if n < len(L) and L[n].startswith(PY_HEAD):
                keep = first[0] if first else (ev if direct else None)
                rest = _python(L, n)
                if rest:
                    return (keep or rest[0]), rest[1]
        return (first[0] if first else ev), j


def _pytest(L: List[str], i: int) -> Got:
    """The default report of pytest, which prints source lines between the locations."""
    m = re.match(r"^_{3,} (\S.*?) _{3,}$", L[i])
    if not m:
        return None
    frames, kind, msg, j = [], "", "", i + 1
    while j < len(L) and not re.match(r"^(_{3,} \S.* _{3,}|={3,}.*)$", L[j]):
        e = PT_E.match(L[j])
        if e and not kind:
            kind, msg = e.group(1).rsplit(".", 1)[-1], e.group(2).strip()
        p = PT_LOC.match(L[j])
        if p:
            frames.append(Frame(p.group(1), int(p.group(2)), p.group(3) or ""))
            if p.group(4) and not kind:                   # a plain assert has no message of its own
                kind = p.group(4).rsplit(".", 1)[-1]
                msg = next((x[1:].strip() for x in L[i:j] if x.startswith("E  ")), "")
        j += 1
    return (Event("python", kind, msg, frames[::-1]), j) if frames and kind else None


def _laravel(L: List[str], i: int) -> Got:
    m = LARAVEL.match(L[i])
    if not m:
        return None
    j, block = i + 1, [L[i]]
    while j < len(L) and not LARAVEL.match(L[j]):
        block.append(L[j])
        j += 1
    text = "\n".join(block)
    found = LARAVEL_EXC.findall(text.split("[previous exception]")[0]) or LARAVEL_EXC.findall(text)
    when = m.group(1).replace("T", " ")
    if not found:
        return None
    parts = text.split("[previous exception]")
    kind, msg, file, line = found[0]
    body = parts[0]
    if len(parts) > 1 and kind.endswith("ViewException"):   # Blade wraps the real error
        prev = LARAVEL_EXC.findall(parts[-1])
        if prev:
            kind, msg, file, line = prev[-1]
            body = parts[-1]
    frames = [Frame(file, int(line))]
    view = VIEW.search(text)
    if view:
        frames.insert(0, Frame(view.group(1), 0, "view"))
    frames += [Frame(f.group(1), int(f.group(2)), f.group(3)) for f in map(PHP_FRAME.match, body.split("\n")) if f]
    return Event("php", _php_kind(kind), msg.strip(), frames, when), j


def _php(L: List[str], i: int) -> Got:
    if "PHP " not in L[i] and not re.match(r"^(Fatal error|Warning|Notice|Parse error|Deprecated):", L[i]):
        return None
    if "Uncaught" in L[i]:
        j = i + 1
        text = L[i]
        while j < len(L) and not L[j].startswith("Stack trace:") and j < i + 12 and not re.search(r" in /?\S+:\d+$", text):
            text += "\n" + L[j]
            j += 1
        m = re.search(r"Uncaught ([\w\\]+)(?:: (.*))? in ((?:[A-Za-z]:)?[^\s:][^:]*?):(\d+)$", text, re.S)
        if not m:
            return None
        frames = [Frame(m.group(3), int(m.group(4)))]
        kind, msg = _php_kind(m.group(1)), (m.group(2) or "").strip()
        while j < len(L) and (L[j].startswith("#") or L[j].startswith("Stack trace:") or L[j].startswith("  thrown in") or not L[j].strip() or L[j].startswith("Next ")):
            n = re.match(r"^Next ([\w\\]+)(?:: (.*?))? in (/?[^\s:][^:]*?):(\d+)$", L[j])
            if n:
                break   # the first exception is the cause
            f = PHP_FRAME.match(L[j])
            if f:
                frames.append(Frame(f.group(1), int(f.group(2)), f.group(3)))
            j += 1
        while j < len(L) and L[j].strip() and not L[j].startswith("PHP "):
            j += 1
        return Event("php", kind, msg, frames), j
    m = PHP_FATAL.search(L[i])
    if not m:
        return None
    return Event("php", m.group(1), m.group(2).strip(), [Frame(m.group(3), int(m.group(4) or m.group(5)))]), i + 1


def _go(L: List[str], i: int) -> Got:
    m = GO_PANIC.match(L[i])
    if not m:
        return None
    frames, j, func = [], i + 1, ""
    while j < len(L) and j < i + 400:
        f = GO_FRAME.match(L[j])
        if f:
            if not func.startswith(("panic(", "runtime.")):
                frames.append(Frame(f.group(1), int(f.group(2)), func))
        elif L[j].startswith("goroutine ") and frames:
            break
        elif L[j].startswith("exit status") or (frames and L[j].startswith(("FAIL", "ok  "))):
            break
        else:
            func = re.sub(r"\(.*$", "", L[j].replace("created by ", "")) if L[j].strip() else func
            func = "panic(" if L[j].startswith("panic(") else func
        j += 1
    return (Event("go", "panic", m.group(1).strip(), frames), j) if frames else None


def _ruby(L: List[str], i: int) -> Got:
    m = RB_ERROR.match(L[i])
    if m:
        frames, kind, msg = [Frame(m.group(1), int(m.group(2)), m.group(3))], m.group(5), m.group(4)
    else:
        m = RB_TOP.match(L[i])
        r = None if m else RAILS.match(L[i])
        if m:
            frames, kind, msg = [Frame(m.group(1), int(m.group(2)))], m.group(4), m.group(3)
        elif r:
            frames, kind, msg = [], r.group(1), r.group(2)
        else:
            return None
    j = i + 1
    while j < len(L):
        f = RB_FRAME.match(L[j])
        if f:
            frames.append(Frame(f.group(1), int(f.group(2)), f.group(3)))
        elif L[j].strip() and frames and (L[j].startswith("\tfrom") or not re.match(r"^\s*[\^~]|^\s{2,}", L[j])):
            if not L[j].startswith("\tfrom"):
                break
        elif not frames and L[j].strip() and j > i + 12:
            break
        j += 1
    return (Event("ruby", kind.rsplit("::", 1)[-1], msg, frames), j) if frames else None


def _java(L: List[str], i: int) -> Got:
    m = JAVA_ERROR.match(L[i])
    if not m or i + 1 >= len(L):
        return None
    kind, msg, frames, j = m.group(1), m.group(2) or "", [], i + 1
    while j < len(L):
        f = JAVA_FRAME.match(L[j])
        if f:
            pkg = f.group(1).rsplit(".", 1)[0].replace(".", "/") + "/" if "." in f.group(1) else ""
            frames.append(Frame(pkg + f.group(3), int(f.group(4)), f.group(2)))
        elif L[j].startswith("Caused by: "):
            c = JAVA_ERROR.match(L[j])
            if c:                       # the last cause is the one that started it
                kind, msg, frames = c.group(1), c.group(2) or "", []
        elif re.match(r"^\s+(at |\.\.\. \d+ (more|common))|^\s+Suppressed", L[j]):
            pass
        elif frames or j > i + 6:
            break
        else:
            msg += " " + L[j].strip()
        j += 1
    return (Event("java", kind.rsplit(".", 1)[-1], msg.strip(), frames), j) if frames else None


def _csharp(L: List[str], i: int) -> Got:
    m = CS_ERROR.match(L[i])
    if not m:
        return None
    kind, msg, frames, j = m.group(1), m.group(2), [], i + 1
    while j < len(L):
        f = CS_FRAME.match(L[j])
        n = re.match(r"^ ---> ((?:\w+\.)+\w+)(?: \([^)]*\))?: (.*)$", L[j])
        if f:
            frames.append(Frame(f.group(2), int(f.group(3)), f.group(1).rsplit(".", 1)[-1]))
        elif n:
            kind, msg, frames = n.group(1), n.group(2), []
        elif re.match(r"^\s+--- End of inner", L[j]):
            while j + 1 < len(L) and re.match(r"^\s+at ", L[j + 1]):
                j += 1
        elif not re.match(r"^\s+at ", L[j]):
            break
        j += 1
    return (Event("csharp", kind.rsplit(".", 1)[-1], msg, frames), j) if frames else None


def _js(L: List[str], i: int) -> Got:
    m = JS_ERROR.match(L[i])
    if not m:
        return None
    frames, j, msg = [], i + 1, m.group(2)
    while j < len(L):
        f = JS_FRAME.match(L[j])
        if f:
            if not f.group(2).startswith("node:"):
                frames.append(Frame(f.group(2), int(f.group(3)), (f.group(1) or "").replace("async ", "").replace("new ", "")))
        elif re.match(r"^\s+at ", L[j]):
            pass
        elif frames or j > i + 8:
            break
        j += 1
    if not frames and "SyntaxError" in L[i]:      # node prints the place before the error
        for k in range(i - 1, max(-1, i - 7), -1):
            p = re.match(r"^(?:file://)?(/.+?|[A-Za-z]:.+?):(\d+)$", L[k])
            if p:
                frames = [Frame(p.group(1), int(p.group(2)))]
                break
    if not frames:
        return None
    lang = "typescript" if re.search(r"\.tsx?$", frames[0].file) else "javascript"
    return Event(lang, m.group(1), msg.strip(), frames), j
