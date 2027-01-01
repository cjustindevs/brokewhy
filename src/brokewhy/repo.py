"""Small, read-only helpers around Git, and the mapping from a stack frame to a project file."""
from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

GIT = ["git", "--no-pager", "-c", "core.fsmonitor=false", "-c", "core.quotepath=false",
       "-c", "log.showSignature=false", "-c", "color.ui=false"]
OUTSIDE = re.compile(r"(^|/)(vendor|node_modules|site-packages|dist-packages|bower_components|\.venv|venv|gems|"
                     r"\.git|__pycache__|dist|build|target|storage/framework)/|^<|^/usr/(lib|local/(lib|go))/|^internal/")


@dataclass
class Commit:
    sha: str
    when: int
    date: str
    subject: str
    body: str = ""


SEP = "\x1e<brokewhy>\x1e"      # must not appear in any file of the project
FMT = f"--format={SEP}%H%x1f%ct%x1f%cs%x1f%s%x1f%b%x1f"


def git(root: str, *args: str, timeout: int = 60) -> str:
    r = subprocess.run(GIT + ["-C", root, *args], capture_output=True, encoding="utf-8", errors="replace",
                       timeout=timeout, stdin=subprocess.DEVNULL)
    if r.returncode:
        raise RuntimeError(r.stderr.strip().splitlines()[0] if r.stderr.strip() else "git failed")
    return r.stdout


def parse_log(text: str) -> List[Tuple[Commit, str]]:
    out = []
    for chunk in text.split(SEP)[1:]:
        sha, when, date, subject, body, rest = chunk.split("\x1f", 5)
        out.append((Commit(sha, int(when), date, subject.strip(), body.strip()), rest))
    return out


class Repo:
    """One project at one version. `rev` is the version that was live when the error happened."""

    def __init__(self, root: str, rev: str = "HEAD"):
        self.root, self.rev = root, rev
        self.files = git(root, "ls-tree", "-r", "--name-only", "-z", rev).split("\0")[:-1]
        self._set = set(self.files)
        self._by_name: Dict[str, List[str]] = {}
        for f in self.files:
            self._by_name.setdefault(f.rsplit("/", 1)[-1].lower(), []).append(f)
        self.text = lru_cache(maxsize=256)(self._text)

    @staticmethod
    def find(path: str) -> Optional[str]:
        start = path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path))
        try:
            return git(start, "rev-parse", "--show-toplevel").strip()
        except (RuntimeError, FileNotFoundError, subprocess.TimeoutExpired):
            return None

    def at(self, when: Optional[str]) -> "Repo":
        """The same project as it was at a moment written in a log."""
        if not when:
            return self
        try:
            sha = git(self.root, "rev-list", "-1", f"--before={when}", self.rev).strip()
        except RuntimeError:
            return self
        head = git(self.root, "rev-parse", self.rev).strip()
        return self if not sha or sha == head else Repo(self.root, sha)

    def committed_line(self, file: str, line: int) -> int:
        """The line number in the last commit, when the file has edits that are not committed yet."""
        try:
            with open(os.path.join(self.root, file), encoding="utf-8", errors="replace") as f:
                now = f.read().rstrip("\n").split("\n")
        except OSError:
            return line
        old = self.text(file)
        if now == old or line > len(now):
            return line
        near = 0
        for a, b, size in SequenceMatcher(None, old, now, autojunk=False).get_matching_blocks():
            if size and b < line <= b + size:
                return a + line - b
            if size and b + size < line:
                near = a + size
        return max(1, near)

    def _text(self, file: str) -> List[str]:
        try:
            body = git(self.root, "show", f"{self.rev}:{file}")
            return (body[:-1] if body.endswith("\n") else body).split("\n")
        except RuntimeError:
            return []

    def locate(self, path: str) -> Optional[str]:
        """Turn a path from a log, often from another computer, into a file of this project."""
        p = path.replace("\\", "/")
        root = os.path.realpath(self.root).replace("\\", "/") + "/"
        inside = p.startswith(root) or p.startswith(self.root.rstrip("/") + "/")
        if inside:
            p = p[len(root):] if p.startswith(root) else p[len(self.root.rstrip("/")) + 1:]
        p = re.sub(r"^\./", "", p)
        while p.startswith("../"):
            p = p[3:]
        if OUTSIDE.search(p):
            return None
        if p in self._set:
            return p
        if inside:
            return None
        best = None
        for f in self._by_name.get(p.rsplit("/", 1)[-1].lower(), []):
            lf, lp = f.lower(), p.lower()
            whole = lp.endswith("/" + lf)                            # /var/www/app/ + the full project path
            part = not p.startswith("/") and ":" not in p and lf.endswith("/" + lp)
            if (whole or part) and (best is None or len(f) > len(best)):
                best = f
        return best
