from __future__ import annotations

import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import webbrowser
from typing import List, Optional

from . import __version__, banner, report
from .build import parse_build
from .checks import check
from .group import Problem, group, sort
from .page import page
from .repo import FMT, Repo, git, parse_log
from .suspect import function_at, prove_syntax, rank
from .traces import Event, parse

LOGS = ["storage/logs/*.log", "logs/*.log", "log/*.log", "*.log", "var/log/*.log", "tmp/*.log"]
TAIL = 20_000_000
SYNTAX = ("SyntaxError", "IndentationError", "TabError", "Parse error")


def read(path: str) -> str:
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        if size > TAIL:
            f.seek(size - TAIL)
            f.readline()
        return f.read().decode("utf-8", "replace")


def events_in(text: str, source: str) -> List[Event]:
    got = parse(text, source)
    return got or parse_build(text, source)


def analyze(events: List[Event], root: Optional[str], history: bool = True, since: Optional[str] = None) -> List[Problem]:
    repo = None
    if root:
        try:
            repo = Repo(root)
        except RuntimeError:                 # a repository with no commit yet
            root = None
    problems = group(events, repo)
    if since:
        problems = [p for p in problems if not p.last or p.last[:10] >= since]
    for p in problems:
        if p.event.source == "code":
            p.found_by = "check"
        if not p.file:
            p.status = "OUTSIDE"
            continue
        if not repo or not history:
            continue
        p.fixed_by = _changed_after(repo, p)
        if p.fixed_by:
            p.status = "LIKELY FIXED"
        old = repo.at(p.first)
        p.verdict = (prove_syntax(p.event, old, p.file) if p.event.kind in SYNTAX else None) or rank(p.event, old)
    return sort(problems)


def _changed_after(repo: Repo, p: Problem):
    """A commit that changed the failing function after the last time the error was seen."""
    if not p.last:
        return None
    old = repo.at(p.last)
    if old is repo:
        return None
    text = old.text(p.file)
    if not text or p.line > len(text):
        return None
    a, b, _ = function_at(text, p.line or 1) if p.line else (1, len(text), True)
    now = repo.text(p.file)
    if not now:
        last = parse_log(git(repo.root, "log", "-n1", FMT, f"{old.rev}..{repo.rev}", "--", p.file))
        return last[0][0] if last else None
    body = "\n" + "\n".join(text[a - 1:b]) + "\n"         # whole lines only
    if body in "\n" + "\n".join(now) + "\n":
        return None
    later = parse_log(git(repo.root, "log", "-n60", FMT, f"{old.rev}..{repo.rev}", "--", p.file))
    for c, _ in reversed(later):                          # the first commit that changed this function
        try:
            if body not in "\n" + git(repo.root, "show", f"{c.sha}:{p.file}") + "\n":
                return c
        except RuntimeError:
            return c
    return later[0][0] if later else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="brokewhy", description="Find the broken file, and the commit behind the error.")
    ap.add_argument("--version", action="version", version=f"brokewhy {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan", help="read the logs of a project and check its files")
    s.add_argument("path", nargs="?", default=".")
    s.add_argument("--log", action="append", metavar="FILE", help="read this log, or - for standard input (can be repeated)")
    s.add_argument("--since", metavar="YYYY-MM-DD", help="skip errors last seen before this day")
    s.add_argument("--no-checks", action="store_true", help="only read logs")
    r = sub.add_parser("run", help="run a command and explain the errors it prints")
    r.add_argument("--path", default=".")
    for x in (s, r):
        x.add_argument("--format", choices=("text", "json", "sarif"), default="text")
        x.add_argument("--open", action="store_true", help="show the results as a page in the browser")
        x.add_argument("--html", metavar="FILE", help="save that page to a file")
        x.add_argument("--no-history", action="store_true", help="do not look at Git")
        x.add_argument("--all", action="store_true", help="also list errors that are likely fixed or outside the project")
    r.add_argument("command", nargs=argparse.REMAINDER, help="for example: brokewhy run -- pytest")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")              # old Windows terminals lack some characters
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        banner.show(__version__, banner.colors())
        return 0
    if argv and argv[0] not in ("scan", "run") and os.path.isdir(argv[0]):
        argv = ["scan", "--open", *argv]                  # "brokewhy ." works like "code ."
    a = ap.parse_args(argv)

    if not os.path.isdir(a.path):
        print(f"brokewhy: no such folder: {a.path}", file=sys.stderr)
        return 2
    base = os.path.abspath(a.path)
    root = Repo.find(base)
    notes: List[str] = []
    events: List[Event] = []
    code = 0
    if a.cmd == "run":
        cmd = a.command[1:] if a.command[:1] == ["--"] else a.command
        if not cmd:
            print("brokewhy: give a command after --, for example: brokewhy run -- pytest", file=sys.stderr)
            return 2
        try:
            p = subprocess.run([shutil.which(cmd[0]) or cmd[0], *cmd[1:]], cwd=base, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        except OSError as e:
            print(f"brokewhy: cannot run {cmd[0]}: {e.strerror}", file=sys.stderr)
            return 2
        code = p.returncode
        events = events_in(p.stdout, "command")
        for e in events:
            e.time = None
        if not events and code:
            notes.append(f"The command failed with code {code}, but no known error format was found in its output.")
    else:
        logs = a.log or sorted({f for g in LOGS for f in glob.glob(os.path.join(base, g))})
        for f in logs:
            try:
                txt = sys.stdin.read() if f == "-" else read(f)
            except OSError as e:
                print(f"brokewhy: cannot read {f}: {e.strerror}", file=sys.stderr)
                return 2
            events += events_in(txt, f if f == "-" else os.path.relpath(f, base))
        notes.append(f"Read {len(logs)} log file{'s' if len(logs) != 1 else ''}." if logs else
                     "No log files found. Use --log FILE, or brokewhy run -- COMMAND.")
        if not a.no_checks:
            top = root or base
            files = git(top, "ls-files", "-z").split("\0")[:-1] if root else \
                [os.path.relpath(os.path.join(d, f), base).replace(os.sep, "/") for d, ds, fs in os.walk(base)
                 if not ds.__setitem__(slice(None), [x for x in ds if x not in ("node_modules", "vendor", ".git", ".venv", "venv")]) for f in fs]
            if root and os.path.realpath(base) != os.path.realpath(root):
                inner = os.path.relpath(os.path.realpath(base), os.path.realpath(root)).replace(os.sep, "/") + "/"
                files = [f for f in files if f.startswith(inner)]
            events += check(top, [f for f in files if os.path.exists(os.path.join(top, f))], notes=notes)
    if not root:
        notes.append("This folder is not a Git repository, so the origin of errors cannot be found.")
    problems = analyze(events, root, not a.no_history, getattr(a, "since", None))
    hidden = [p for p in problems if p.status in ("LIKELY FIXED", "OUTSIDE")]
    shown = problems if a.all else [p for p in problems if p not in hidden] or []
    if hidden and not a.all:
        notes.append(f"{len(hidden)} more hidden (likely fixed, or outside this project). Use --all to see them.")
    if a.open or a.html:
        out = os.path.abspath(a.html) if a.html else os.path.join(tempfile.mkdtemp(prefix="brokewhy-"), "report.html")
        with open(out, "w", encoding="utf-8") as f:
            f.write(page(shown, root or base, notes))
        notes.append(f"Page saved to {out}")
        if a.open:
            webbrowser.open("file://" + out.replace(os.sep, "/"))
    if a.format == "json":
        print(report.as_json(problems, notes))
    elif a.format == "sarif":
        print(report.as_sarif(problems))
    else:
        print(report.text(shown, banner.colors(), notes))
    return int(any(p.status == "FIX NOW" for p in problems) or bool(code))
