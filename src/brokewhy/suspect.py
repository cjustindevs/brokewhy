"""Rank the commits that may have started an error.

`git blame` looks only at lines that still exist. Many errors start when a line is removed, when a
function is renamed in another file, or when a helper begins to return nothing. This module reads
the history of every function in the stack trace and of the functions they call, and scores what
each commit changed there.
"""
from __future__ import annotations

import re
import subprocess
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .repo import FMT, Commit, Repo, git, parse_log
from .traces import Event

WORD = re.compile(r"[A-Za-z_$][\w$]*")
CALL = re.compile(r"(?<![\w$])([A-Za-z_][\w$]*)[!?]?\s*\(")
COMMON = set("""if else elif for foreach while return def function func fn class new this self not and or in is None null nil true
    false True False undefined var let const int string str float bool void public private protected static async await
    try catch except finally throw raise import from use require include echo print printf println len range list dict set
    tuple type int super parent switch case default end do then unless begin rescue fmt err error Error Exception TypeError
    of to the a an on no such at with type object value call member line file name must be given expected got cannot read
    property properties reading has attribute undefined method for instance variable constant array key index out bounds
    length get NoneType NullPointerException Object String Integer""".split())
ENGLISH = {"of", "to", "a", "an", "on", "no", "at", "such", "with", "by", "for", "the", "method", "value", "object", "name", "file",
           "line", "key", "index", "length", "property", "call", "member", "array", "constant", "variable", "instance", "given", "expected"}
KEYWORD = COMMON - ENGLISH            # words that are never the name of a variable or a function
SET = r"(?<![\w$.]){}\s*(?:,\s*\w+\s*)*(?::\s*[\w<>\[\]]+\s*)?:?=(?!=)|(?:var|let|const)\s+{}\b"
GUARD = re.compile(r"(?<![\w$])(if|unless|isset|empty|is_null|try|catch|except|rescue|guard|require_once|assert|optional|"
                   r"Optional|default|fallback|getOrDefault|orElse|findOrFail|firstOrFail|firstOrCreate|dig|presence)(?![\w$])"
                   r"|\?\?|\?->|\?\.|&\.|\|\||!==? ?(?:null|undefined|nil)|!= ?nil|is not None|\bor\b|\.get\(|\.fetch\(")
NULLISH = re.compile(r"NoneType|\bnull\b|\bundefined\b|\bnil\b|NullPointer|NullReference|None\b|nil map|nil pointer", re.I)
FILE_POINTS = 1.0         # for a recent change to the same file
WIDE = 30                 # files in one commit before its score is lowered
SECONDS = 15              # time limit for reading the history behind one error
AGE = 0.75                # what is left of a score for every year of age
RETURN = re.compile(r"\breturn\b|=>|^\s*else\b", re.M)
EMPTY = re.compile(r"return\s*(None|null|nil|undefined)?\s*;?\s*$|=> ?null|\bnull\b|\bNone\b|\bnil\b", re.M)
SKIP = re.compile(r"(^|/)(vendor|node_modules|dist|build|public/build|docs?)/|\.(lock|min\.js|map|svg|png|jpg|log|md|txt|rst)$|package-lock\.json$")
TEST = re.compile(r"(^|/)(tests?|spec|specs|__tests__)/|(^|/)(test_[^/]*|[^/]*_test|conftest)\.\w+$|\.(test|spec)\.\w+$|Test\.(php|java|cs)$", re.I)
HEADER = re.compile(r"^\s*(?:(?:export|default|public|private|protected|internal|static|final|abstract|async|override|virtual|"
                    r"suspend|synchronized|open|pub)\s+)*(?:def|function\*?|func|fn|sub)\b"
                    r"|^\s*(?:(?:public|private|protected|internal|static|final|abstract|async|override|virtual|synchronized|get|set)\s+)+"
                    r"[\w<>\[\],.? ]*\s*[\w$]+\s*\([^;]*$"
                    r"|^\s*(?:export\s+)?(?:const|let|var)\s+[\w$]+\s*(?::[^=]+)?=\s*(?:async\s*)?(?:function\b|\([^)]*\)\s*(?::[^=]+)?=>|[\w$]+\s*=>)"
                    r"|^\s+(?!if\b|for\b|while\b|switch\b|catch\b|return\b|else\b|foreach\b|elseif\b)(?:async\s+|static\s+|get\s+|set\s+|\*)?[\w$#]+\s*\([^;()]*\)\s*(?::\s*[\w<>\[\]| ]+)?\s*\{\s*$")


@dataclass
class Suspect:
    commit: Commit
    score: float
    reasons: List[str] = field(default_factory=list)
    place: str = ""


@dataclass
class Verdict:
    suspects: List[Suspect] = field(default_factory=list)
    strong: bool = False
    proved: bool = False        # found by checking older versions of the file, not by scoring
    places: List[str] = field(default_factory=list)
    note: str = ""


@dataclass
class Place:
    file: str
    start: int
    end: int
    line: int           # 0 when the whole function matters
    weight: float
    label: str


def indent(s: str) -> int:
    return len(s) - len(s.lstrip())


def function_at(text: List[str], line: int) -> Tuple[int, int, bool]:
    """First and last line of the function around `line`, found from indentation."""
    n = len(text)
    if not 1 <= line <= n:
        return max(1, min(line, n)), max(1, min(line, n)), False
    here = indent(text[line - 1]) if text[line - 1].strip() else 10 ** 6
    i = line
    while i >= 1:
        s = text[i - 1]
        if s.strip() and HEADER.search(s) and (i == line or indent(s) < here):
            base, j = indent(s), i
            while j < n:
                t = text[j]
                if t.strip() and indent(t) <= base and not re.match(r"^\s*[)\]{]", t):
                    return i, (j + 1 if re.match(r"^\s*(\}|end\b)", t) else j), True
                j += 1
            return i, n, True
        i -= 1
    return max(1, line - 3), min(n, line + 2), False


PROSE = re.compile(r"^\s*(#(?!\[)|//|/\*|\*|\"\"\"|'''|--|<!--|>>>|\.\. |:\w+)|^[\w\s,.`'\"/-]*[a-z]{2,} [a-z]{2,} [\w\s,.`'\"/-]*$")


def _code(lines: List[str]) -> List[str]:
    """Leave out comments and sentences, because an edited comment breaks nothing."""
    return [x for x in lines if not PROSE.search(x) or re.match(r"^\s*(return|raise|yield|del|import|from|if|else|not)\b.*[^.]$", x)]


def _flat(lines: List[str]) -> str:
    return re.sub(r"[\s,;'\"()]", "", "".join(lines))


def _same(a: str, b: str) -> float:
    """How much of line `a` was already in line `b`, from 0 to 1."""
    x, y = WORD.findall(a), WORD.findall(b)
    return sum(w in y for w in x) / len(x) if x else 0.0


def _count(lines: List[str]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for w in WORD.findall("\n".join(lines)):
        out[w] = out.get(w, 0) + 1
    return out


def words(s: str) -> set:
    return {w for w in WORD.findall(s) if w not in COMMON and len(w) > 1}


def message_names(ev: Event) -> List[str]:
    """Names that the error itself mentions, such as the missing method or key."""
    if ev.kind in ("AssertionError", "AssertionFailedError", "ExpectationNotMetError"):
        return []                                         # these messages show data, not names from the code
    m = re.sub(r"(/[\w.-]+)+", " ", ev.message)
    m = re.sub(r"\(SQL: .*|\(Connection: .*", "", m)
    found = re.findall(r"['\"`\[]([A-Za-z_$][\w$.\\:-]*)['\"`\]]", m)
    found += re.findall(r"([A-Za-z_]\w*)\(\)", m)
    found += re.findall(r"([A-Za-z_$][\w$.]*) is not (?:a function|defined|a constructor|iterable)", m)
    found += re.findall(r"(?:undefined method|undefined: |symbol: +\w+ |variable \$?|property:? [\w\\]*::\$?|column:? |constant |Class |function |name |module )['\"`]?([A-Za-z_$][\w$.\\]*)", m)
    found += re.findall(r"\$([A-Za-z_]\w*)", m)
    if ev.kind in ("KeyError", "ReferenceError", "NameError", "NoSuchElementException"):
        found += re.findall(r"[A-Za-z_]\w*", m)[:1]
    out = []
    for f in found:
        for part in (re.split(r"[\\.:]+", f)[-1],):
            if part and part not in COMMON and len(part) > 1 and part not in out:
                out.append(part)
    return out[:5]


def definitions(repo: Repo, name: str) -> List[Tuple[str, int]]:
    n = re.escape(name).replace("\\$", "[$]")
    pat = (rf"((def|function|func|fn|class|interface|struct)[[:space:]]+(\([^)]*\)[[:space:]]*)?(self\.)?{n}([^[:alnum:]_]|$))"
           rf"|((const|let|var)[[:space:]]+{n}[[:space:]]*=[[:space:]]*(async[[:space:]]*)?(function|\(|[[:alnum:]_]+[[:space:]]*=>))"
           rf"|(^[[:space:]]*((public|private|protected|internal|static|async|final|override|virtual)[[:space:]]+)+[^=;(]*{n}[[:space:]]*\()"
           rf"|(^[[:space:]]+(async[[:space:]]+)?{n}[[:space:]]*\([^;]*\)[[:space:]]*(:[^;]*)?\{{[[:space:]]*$)"
           rf"|(^[[:space:]]*{n}:[[:space:]]*(async[[:space:]]*)?(function|\())")
    try:
        out = git(repo.root, "grep", "-nIE", pat, repo.rev, "--")
    except RuntimeError:
        return []
    got = []
    for l in out.splitlines():
        m = re.match(rf"^{re.escape(repo.rev)}:(.+?):(\d+):(.*)$", l)
        if m and not SKIP.search(m.group(1)):
            got.append((m.group(1), int(m.group(2))))
    return got


def places_of(ev: Event, repo: Repo, names: List[str]) -> Tuple[List[Place], List[str]]:
    places: List[Place] = []
    shown: List[str] = []
    calls: List[str] = []
    tested: List[str] = []
    constants: List[str] = []
    k = 0
    live = ev.time is None and repo.rev == "HEAD"        # the error comes from the files on disk
    seen = set()
    for fr in ev.frames:
        file = repo.locate(fr.file)
        if not file:
            continue
        text = repo.text(file)
        line = repo.committed_line(file, fr.line) if live and fr.line else fr.line
        if line > len(text):
            continue
        if line == 0:                                     # a template without a line number
            places.append(Place(file, 1, len(text), 0, 0.9, file))
            shown.append(file)
            continue
        a, b, found = function_at(text, line)
        if (file, a) in seen and k:
            continue
        seen.add((file, a))
        depth = [1.0, 0.6, 0.4, 0.3, 0.2][min(k, 4)]
        if TEST.search(file):
            depth *= 0.15
        if not found:
            depth *= 0.8 if not k else 0.5
        places.append(Place(file, a, b, line, depth, f"{file}:{line}"))
        shown.append(f"{file}:{fr.line}")
        if live and TEST.search(file) and k < 2:          # a failed test: look at everything it calls
            try:
                with open(f"{repo.root}/{file}", encoding="utf-8", errors="replace") as f:
                    now = f.read().split("\n")
            except OSError:
                now = text
            x, y, _ = function_at(now, fr.line)
            tested += [c for t in now[x:y] for c in CALL.findall(t) if c not in COMMON and c not in tested]
        elif k < 2:
            crash = text[line - 1]
            ids = {w for w in WORD.findall(crash) if w not in KEYWORD}
            src = [crash] + [t for t in text[a - 1:line - 1] if (m := re.match(r"^\s*(?:const |let |var |\w+ )?\$?([\w$]+)(?:\s*,\s*\w+)*\s*:?=(?!=)", t))
                             and m.group(1) in ids]
            for s in src:
                calls += [c for c in CALL.findall(s) if c not in KEYWORD and c not in calls]
                constants += [c for c in re.findall(r"\b[A-Z][A-Z0-9_]{2,}\b", s) if c not in constants]
            owner = [o for n in names for o in re.findall(rf"([A-Za-z_]\w*)\)?\s*(?:\??\.|->|&\.)\s*{re.escape(n)}\b", crash)]
            names += [o for o in owner if o not in names and o not in KEYWORD and len(o) > 1][:2]   # in a.b.c, b was empty
        k += 1
        if k == 5:
            break
    null = bool(NULLISH.search(ev.kind + " " + ev.message))
    def follow(wanted: List[str], share: float) -> List[Place]:
        """Add the functions of this project that were called, when it is clear which ones they are."""
        new = []
        for c in wanted:
            defs = [d for d in definitions(repo, c) if not TEST.search(d[0])]
            if 1 <= len(defs) <= 3:
                for file, line in defs:
                    a, b, found = function_at(repo.text(file), line)
                    if (file, a) not in seen and found:
                        seen.add((file, a))
                        w = (0.85 if null or c in names else 0.55) * share / len(defs)
                        new.append(Place(file, a, b, 0, w, f"{c}() in {file}"))
                        up, body = a - 2, repo.text(file)
                        while up >= 0 and re.match(r"^\s*@\w", body[up]):      # a decorator can change the result
                            wraps.append(re.match(r"^\s*@([\w.]+)", body[up]).group(1).split(".")[-1])
                            up -= 1
        places.extend(new)
        return new

    wraps: List[str] = []
    follow(list(dict.fromkeys(names + calls))[:8], 1.0)
    follow([w for w in dict.fromkeys(wraps)][:3], 0.9)
    for c in constants[:3]:
        try:
            hits = git(repo.root, "grep", "-nIE", rf"^[[:space:]]*((export|const|let|var|final|static|public|private)[[:space:]]+)*([A-Za-z]+[[:space:]]+)?{c}[[:space:]]*(:[^=]*)?=", repo.rev, "--").splitlines()
        except RuntimeError:
            continue
        for h in hits[:2]:
            m = re.match(rf"^{re.escape(repo.rev)}:(.+?):(\d+):", h)
            if m and not SKIP.search(m.group(1)) and not TEST.search(m.group(1)):
                places.append(Place(m.group(1), int(m.group(2)), int(m.group(2)), 0, 0.8, f"{c} in {m.group(1)}"))
    if tested:
        for p in follow(tested[:10], 1.0)[:6]:            # and one step further
            body = "\n".join(repo.text(p.file)[p.start:p.end])
            follow([c for c in dict.fromkeys(CALL.findall(body)) if c not in COMMON][:6], 0.45)
    return places, shown


def _split(diff: str) -> Tuple[List[str], List[str]]:
    minus, plus = [], []
    for l in diff.splitlines():
        if l.startswith("---") or l.startswith("+++"):
            continue
        if l.startswith("-"):
            minus.append(l[1:])
        elif l.startswith("+"):
            plus.append(l[1:])
    return minus, plus


def _history(repo: Repo, p: Place, limit: int) -> List[Tuple[Commit, str]]:
    """Every commit that changed one function, newest first, with its changes there."""
    last = len(repo.text(p.file))
    try:
        got = parse_log(git(repo.root, "log", "--no-ext-diff", "--no-textconv", f"-n{limit}", FMT,
                            "-L", f"{p.start},{min(p.end + 1, last)}:{p.file}", repo.rev))
    except (RuntimeError, subprocess.TimeoutExpired):
        return []
    if p.end < last:
        return got
    # Git does not count lines removed after the last line of a file, so look for those here
    seen = {c.sha for c, _ in got}
    try:
        for c, diff in parse_log(git(repo.root, "log", "--no-ext-diff", "--no-textconv", "-p", "-U0", f"-n{limit}", FMT,
                                     repo.rev, "--", p.file)):
            hunks = re.findall(r"^@@ -\d+(?:,\d+)? \+(\d+),0 @@.*\n((?:-.*\n?)+)", diff, re.M)
            if c.sha not in seen and hunks and int(hunks[-1][0]) >= len(git(repo.root, "show", f"{c.sha}:{p.file}").splitlines()):
                got.append((c, hunks[-1][1]))
    except (RuntimeError, subprocess.TimeoutExpired):
        pass
    return sorted(got, key=lambda x: -x[0].when)


def rank(ev: Event, repo: Repo, limit: int = 25) -> Verdict:
    names = message_names(ev)
    v = Verdict()
    places, v.places = places_of(ev, repo, names)
    if not places:
        v.note = "No file of this project appears in the error."
        return v
    board: Dict[str, Suspect] = {}
    best: Dict[Tuple[str, str], float] = {}
    why_points: Dict[str, Dict[str, float]] = {}
    null = bool(NULLISH.search(ev.kind + " " + ev.message))

    def add(c: Commit, pts: float, why: str, place: str, channel: str) -> None:
        """Keep the best evidence of each kind, and a small share of the rest."""
        s = board.setdefault(c.sha, Suspect(c, 0.0))
        old = best.get((c.sha, channel), 0.0)
        s.score += max(0.0, pts - old) + 0.15 * min(pts, old)
        if pts > old:
            best[(c.sha, channel)] = pts
            s.place = place
        said = why_points.setdefault(c.sha, {})
        said[why] = max(said.get(why, 0.0), pts)
        s.reasons = sorted(said, key=lambda w: -said[w])

    start = time.monotonic()
    for p in sorted(places, key=lambda p: -p.weight):
        if time.monotonic() - start > SECONDS:            # old, large files can take Git very long
            break
        entries = _history(repo, p, limit)
        text = repo.text(p.file)
        crash = text[p.line - 1] if p.line else ""
        ids = words(crash)
        live = 0
        for c, diff in entries:
            minus, plus = map(_code, _split(diff))
            if _flat(minus) == _flat(plus):
                continue                                  # only spacing, quotes or comments changed
            born = not minus
            before, after = _count(minus), _count(plus)
            delta = {w for w in set(before) | set(after) if before.get(w, 0) != after.get(w, 0)}
            pts, why = 0.0, ""
            if crash and any(_flat([x]) == _flat([crash]) for x in plus) and \
                    not any(_flat([x]) == _flat([crash]) for x in minus):
                twin = max((_same(crash, x) for x in minus), default=0.0)
                fresh = {w for w in WORD.findall(crash) if w not in KEYWORD and w not in before}
                if born:
                    pts, why = 1.0, "wrote the line that failed"
                elif twin < 0.5 or fresh & set(names):
                    pts, why = 2.6, "wrote the line that failed"
                elif fresh or delta & ids:
                    pts, why = 1.2, "edited the line that failed"
                else:
                    pts, why = 0.5, "edited the line that failed"
            if not born:
                gone = [x for x in minus if GUARD.search(x) and not any(_flat([x]) == _flat([y]) for y in plus)]
                kept = [x for x in plus if GUARD.search(x)]
                if gone and len(kept) < len(gone):
                    near = not crash or any({w for w in WORD.findall(x) if w not in KEYWORD} & (set(WORD.findall(crash)) | set(names)) for x in gone)
                    pts += 3.0 if near else 1.0
                    why = "removed a check that was there before"
                if p.line == 0:
                    pts += 1.6
                    why = why or "changed " + p.label
                    if null and (len(RETURN.findall("\n".join(minus))) > len(RETURN.findall("\n".join(plus)))
                                 or EMPTY.search("\n".join(plus)) or _count(minus).get("return", 0) and delta):
                        pts += 1.5
                        why = f"changed what {p.label} returns" if not why.startswith("removed") else why
                mine = {w for w in WORD.findall(crash) if w not in KEYWORD}
                moved = [x for x in minus + plus if _flat([x]) != _flat([crash])]
                sets = [w for w in mine if any(re.search(SET.replace("{}", re.escape(w)), x) for x in moved)]
                if sets and not gone:
                    pts += 1.8
                    why = f"changed how {sorted(sets, key=len)[-1]} is set"
                hit = [n for n in names if n in delta]
                if hit:
                    pts += 1.2
                    why = why or f"changed the code around {hit[0]}"
                pts += min(0.8, 0.3 * len(ids & delta)) + 0.5 + 0.8 / (1 + live)
                live += 1
            else:
                pts += 0.4
            add(c, pts * p.weight, why or ("added " if born else "changed ") + p.label, p.label, "trace")

    # the newest changes to the files involved count a little, even outside the function that failed
    files: Dict[str, float] = {}
    for p in places:
        if TEST.search(p.file):
            continue
        files[p.file] = max(files.get(p.file, 0.0), p.weight)
    for file, w in files.items():
        try:
            log = parse_log(git(repo.root, "log", "--no-ext-diff", "--no-textconv", "-p", "-U0", "-n4", FMT, repo.rev, "--", file))
        except (RuntimeError, subprocess.TimeoutExpired):
            continue
        for i, (c, diff) in enumerate(log):
            minus, plus = map(_code, _split(diff))
            if _flat(minus) == _flat(plus):
                continue
            add(c, FILE_POINTS * w / (1 + i), f"is {'the latest' if not i else 'a recent'} change to {file}", file, "file")

    # a name that the error says is missing may have been removed or renamed in any file
    for n in names:
        try:
            log = git(repo.root, "log", "--no-ext-diff", "--no-textconv", "-n12", "-p", "-U0", FMT,
                      "-G", rf"(^|[^[:alnum:]_$]){re.escape(n)}([^[:alnum:]_]|$)", repo.rev, "--")
        except (RuntimeError, subprocess.TimeoutExpired):
            continue
        first = True
        pat = re.compile(rf"(?<![\w$]){re.escape(n)}(?![\w$])")
        for c, diff in parse_log(log):
            lost = won = 0
            where = ""
            for part in re.split(r"^diff --git ", diff, flags=re.M)[1:]:
                m = re.match(r"a/(.+?) b/", part)
                f = m.group(1) if m else ""
                if SKIP.search(f) or TEST.search(f):
                    continue
                minus, plus = _split(part)
                a = sum(bool(pat.search(x)) for x in minus)
                b = sum(bool(pat.search(x)) for x in plus)
                if a > b and not where:
                    where = f
                lost += a
                won += b
            if lost > won:
                add(c, 4.2 if first else 1.5, f"removed or renamed {n}", where, "name")
                first = False
            elif won > lost:
                add(c, 0.6 if first else 0.2, f"added {n}", where, "name")

    try:
        now = int(git(repo.root, "log", "-1", "--format=%ct", repo.rev))
    except (RuntimeError, ValueError):
        now = 0
    for c in board.values():                              # code that worked for years is a weaker suspect
        c.score *= AGE ** (max(0, now - c.commit.when) / 31_557_600)
    for c in sorted(board.values(), key=lambda s: -s.score)[:12]:    # a commit in very many files is mostly style
        try:
            if len(git(repo.root, "show", "--format=", "--name-only", c.commit.sha).split()) > WIDE:
                c.score *= 0.6
        except (RuntimeError, subprocess.TimeoutExpired):
            pass
    ranked = sorted(board.values(), key=lambda s: (-s.score, -s.commit.when))
    v.suspects = ranked[:5]
    if ranked:
        second = ranked[1].score if len(ranked) > 1 else 0.0
        in_code = any(p.line and not TEST.search(p.file) for p in places)     # a failed check in a test is weaker
        v.strong = in_code and ranked[0].score >= 3 and ranked[0].score >= 1.35 * second
    else:
        v.note = "The code in this error has no commit yet."
    return v


def prove_syntax(ev: Event, repo: Repo, file: str, limit: int = 60) -> Optional[Verdict]:
    """A file that cannot be read has an exact origin: the first version that could not be read."""
    from .checks import readable
    lang = {"typescript": "javascript"}.get(ev.lang, ev.lang)
    try:
        log = parse_log(git(repo.root, "log", f"-n{limit}", FMT, repo.rev, "--", file))
        bad = None
        for c, _ in log:
            try:
                text = git(repo.root, "show", f"{c.sha}:{file}")
            except RuntimeError:
                break
            if readable(lang, file, text):
                break
            bad = c
    except (RuntimeError, LookupError, OSError, subprocess.TimeoutExpired):
        return None
    if not bad:
        return Verdict(note="The mistake is not committed yet.") if log else None
    return Verdict([Suspect(bad, 10.0, ["made the first version of this file that cannot be read"], file)], True, True, [file])
