"""Problems that can be seen without running the project."""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import tempfile
import warnings
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional

from .suspect import SKIP, TEST
from .traces import Event, Frame, parse

JS_IMPORT = re.compile(r"""(?:require\(|from\s+|import\s+|import\()\s*['"](\.{1,2}/[^'"]+)['"]""")
ROUTE = re.compile(r"\[\s*\\?([\w\\]+)::class\s*,\s*['\"](\w+)['\"]\s*\]")
USE = re.compile(r"^use\s+([\w\\]+)(?:\s+as\s+(\w+))?;", re.M)
VIEW = re.compile(r"(?<![\w>$:])view\(\s*['\"]([\w./-]+)['\"]\s*[,)]")
BUNDLE = re.compile(r"function ?\(require, ?module, ?exports\)|__webpack_require__|@generated")
HIDDEN = re.compile(r"(^|/)\.\w")
EXT = ["", ".js", ".ts", ".d.ts", ".mts", ".jsx", ".tsx", ".mjs", ".cjs", ".json", ".vue", ".css", ".scss", ".svelte", "/index.js", "/index.ts", "/index.jsx", "/index.tsx"]


def _ev(lang, kind, msg, file, line):
    return Event(lang, kind, msg, [Frame(file, line)], None, "code")


def _line(text: str, at: int) -> int:
    return text.count("\n", 0, at) + 1


def check(root: str, files: List[str], lint: bool = True, notes: Optional[List[str]] = None) -> List[Event]:
    have, out = set(files), []
    notes = [] if notes is None else notes
    jobs = []
    for f in files:
        if HIDDEN.search(f) or SKIP.search(f) and not f.endswith("composer.json"):
            continue
        path = os.path.join(root, f)
        try:
            if os.path.islink(path) or os.path.getsize(path) > 1_000_000:
                continue
            text = open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        ext = f.rsplit(".", 1)[-1].lower()
        if ext == "py":
            out += _python(f, text, have)
        elif ext in ("js", "jsx", "ts", "tsx", "mjs", "cjs", "vue", "svelte"):
            for m in () if BUNDLE.search(text) else JS_IMPORT.finditer(text):
                head = text[text.rfind("\n", 0, m.start()) + 1:m.start()].strip()
                if head.startswith(("//", "*", "/*", "#")) or text.count("`", 0, m.start()) % 2 or re.search(r"['\"]\s*$|['\"][^'\"]*$", head):
                    continue                              # a comment, or code written inside a text
                target = os.path.normpath(os.path.join(os.path.dirname(f), m.group(1).split("?")[0])).replace(os.sep, "/")
                swap = re.sub(r"\.([mc]?)js(x?)$", r".\1ts\2", target)
                if not any(target + e in have for e in EXT) and swap not in have and swap + "x" not in have and not os.path.exists(os.path.join(root, target)) \
                        and not any(os.path.exists(os.path.join(root, target + e)) for e in EXT[1:]):
                    out.append(_ev("typescript" if ext.startswith("ts") else "javascript", "MissingFile",
                                   f"Cannot find module '{m.group(1)}'", f, _line(text, m.start())))
            if ext in ("js", "mjs", "cjs") and shutil.which("node"):
                jobs.append(("node", f))
        elif ext == "php":
            if not f.endswith(".blade.php"):
                out += _laravel(f, text, have, root)
                if shutil.which("php"):
                    jobs.append(("php", f))
        elif ext == "rb" and "<%" not in text and shutil.which("ruby"):
            jobs.append(("ruby", f))
        elif f in ("composer.json", "package.json") or (ext == "json" and "/lang/" in f):
            try:
                json.loads(text)
            except ValueError as e:
                out.append(_ev("json", "SyntaxError", str(e), f, getattr(e, "lineno", 1)))
    if lint and jobs:
        out += _lint_all(root, jobs, notes)
    missing = [e for e in out if e.kind == "MissingFile" and e.lang in ("javascript", "typescript")]
    if missing:                                           # files that a build creates are not missing
        made = _ignored(root, [_target(e) for e in missing])
        out = [e for e in out if e not in missing or _target(e) not in made]
    return out


def _target(e: Event) -> str:
    name = re.search(r"'(.+)'", e.message).group(1)
    return os.path.normpath(os.path.join(os.path.dirname(e.frames[0].file), name)).replace(os.sep, "/")


def _ignored(root: str, paths: List[str]) -> set:
    try:
        r = subprocess.run(["git", "-C", root, "check-ignore", "--no-index", "--stdin"], input="\n".join(p for p in paths if not p.startswith("..")),
                           capture_output=True, text=True, timeout=20)
        return set(r.stdout.splitlines())
    except (OSError, subprocess.TimeoutExpired):
        return set()


RUBY = "ARGV.each { |f| begin; RubyVM::InstructionSequence.compile(File.read(f), f); rescue SyntaxError => e; puts %Q(@@#{f}\\n#{e.message}); rescue StandardError; end }"


def _run(cmd: List[str], seconds: int = 120) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=seconds, stdin=subprocess.DEVNULL)
        return r.stdout + "\n" + r.stderr
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _version(text: str):
    m = re.search(r"(\d+)\.(\d+)", text)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def _lint_all(root: str, jobs, notes: List[str]) -> List[Event]:
    """Ask each language to read its own files. These commands do not run the code."""
    out: List[Event] = []
    by = {k: [f for lang, f in jobs if lang == k] for k in ("php", "ruby", "node")}
    pool = ThreadPoolExecutor(max_workers=max(2, os.cpu_count() or 2))
    if by["php"]:
        have, want = _version(_run(["php", "-n", "-v"])), (0, 0)
        try:
            with open(os.path.join(root, "composer.json"), encoding="utf-8") as f:
                want = _version(str(json.load(f).get("require", {}).get("php", "")))
        except (OSError, ValueError, AttributeError):
            pass
        if want > have:
            notes.append(f"PHP files were not checked: the project asks for PHP {want[0]}.{want[1]}, and this computer has {have[0]}.{have[1]}.")
        else:
            size = 60 if have >= (8, 3) else 1            # older versions read one file at a time
            full = [os.path.join(root, f) for f in by["php"]]
            cmds = [["php", "-n", "-d", "display_errors=1", "-d", "log_errors=0", "-d", "error_reporting=4", "-l", *full[i:i + size]] for i in range(0, len(full), size)]
            for text in pool.map(_run, cmds):
                for e in parse(text):
                    if e.kind == "Parse error" and e.frames:
                        f = os.path.relpath(e.frames[0].file, root).replace(os.sep, "/")
                        out.append(_ev("php", "SyntaxError", re.sub(r"^syntax error, ", "", e.message), f, e.frames[0].line))
    if by["ruby"]:
        for part in _run(["ruby", "-W0", "-e", RUBY, *[os.path.join(root, f) for f in by["ruby"][:8000]]]).split("@@")[1:]:
            name, _, text = part.partition("\n")
            line = re.search(r":(\d+): ", text)
            why = re.search(r"\^+~* (.+)", text) or re.search(r":\d+: (?:syntax errors? found|syntax error, )?(.*)", text)
            out.append(_ev("ruby", "SyntaxError", (why.group(1) if why else "") or "syntax error", os.path.relpath(name, root).replace(os.sep, "/"), int(line.group(1)) if line else 1))
    for f, text in zip(by["node"], pool.map(lambda f: _run(["node", "--check", os.path.join(root, f)], 20), by["node"])):
        for e in parse(text)[:1]:
            out.append(_ev("javascript", "SyntaxError", e.message, f, e.frames[0].line))
    pool.shutdown()
    return out


def _python(f: str, text: str, have) -> List[Event]:
    if "{{" in text and "{%" in text or "cookiecutter" in f:
        return []
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
    except (SyntaxError, ValueError) as e:
        return [] if TEST.search(f) else [_ev("python", "SyntaxError", getattr(e, "msg", str(e)), f, getattr(e, "lineno", 1) or 1)]
    out = []
    guarded = {id(x) for t in ast.walk(tree) if isinstance(t, (ast.Try, ast.If)) for x in ast.walk(t)}
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.level and n.module and id(n) not in guarded:
            base = f.split("/")[:-n.level]
            if len(f.split("/")) < n.level:
                continue
            p = "/".join(base + n.module.split("."))
            if p + ".py" not in have and not any(h.startswith(p + "/") or h.startswith(p + ".") for h in have):
                out.append(_ev("python", "MissingFile", f"No module named '{'.' * n.level}{n.module}'", f, n.lineno))
    return out


def _laravel(f: str, text: str, have, root: str) -> List[Event]:
    out = []
    if f.startswith("routes/"):
        names = {(a or full.rsplit("\\", 1)[-1]): full for full, a in USE.findall(text)}
        for m in ROUTE.finditer(text):
            line_text = text[text.rfind("\n", 0, m.start()) + 1:m.start()]
            if line_text.strip().startswith(("//", "#", "*")):
                continue
            full = names.get(m.group(1), m.group(1)).lstrip("\\")
            if not full.startswith("App\\"):
                continue
            path = "app/" + full[4:].replace("\\", "/") + ".php"
            name = full.rsplit("\\", 1)[-1]
            if path not in have and not os.path.exists(os.path.join(root, path)):
                out.append(_ev("php", "MissingFile", f"Class \"{name}\" not found", f, _line(text, m.start())))
                continue
            if not _has_method(root, path, m.group(2)):
                out.append(_ev("php", "MissingMethod", f"Method {name}::{m.group(2)}() does not exist", f, _line(text, m.start())))
    if f.startswith(("app/", "routes/")):
        for m in VIEW.finditer(text):
            line_text = text[text.rfind("\n", 0, m.start()) + 1:m.start()]
            base = "resources/views/" + m.group(1).replace(".", "/")
            if line_text.strip().startswith(("//", "#", "*")) or not os.path.isdir(os.path.join(root, "resources/views")):
                continue
            if not any(base + e in have or os.path.exists(os.path.join(root, base + e)) for e in (".blade.php", ".php", ".html")):
                out.append(_ev("php", "MissingFile", f"View '{m.group(1)}' not found", f, _line(text, m.start())))
    return out


KNOWN_TRAITS = {"AuthorizesRequests", "ValidatesRequests", "DispatchesJobs"}


def _has_method(root: str, path: str, method: str, depth: int = 0) -> bool:
    """True when the class has the method, or when a part of it lives outside the project."""
    try:
        with open(os.path.join(root, path), encoding="utf-8", errors="replace") as f:
            body = f.read()
    except OSError:
        return True
    if depth > 4 or re.search(rf"function\s+&?{method}\s*\(", body, re.I) or "__call" in body:
        return True
    names = {(a or full.rsplit("\\", 1)[-1]): full.lstrip("\\") for full, a in USE.findall(body)}
    space = re.search(r"^namespace\s+([\w\\]+);", body, re.M)
    parts = [t.strip() for m in re.finditer(r"^[ \t]+use\s+([\w\\, ]+)[;{]", body, re.M) for t in m.group(1).split(",")]
    parent = re.search(r"class\s+\w+\s+extends\s+([\w\\]+)", body)
    if parent:
        parts.append(parent.group(1))
    for t in parts:
        full = names.get(t, t.lstrip("\\") if "\\" in t else (space.group(1) + "\\" + t if space else t))
        if full.rsplit("\\", 1)[-1] in KNOWN_TRAITS:
            continue
        if not full.startswith("App\\") or _has_method(root, "app/" + full[4:].replace("\\", "/") + ".php", method, depth + 1):
            return full != "Illuminate\\Routing\\Controller"
    return False


def readable(lang: str, file: str, text: str) -> bool:
    """Can this version of a file be read by its own language? The file is never run."""
    if lang == "python":
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                ast.parse(text)
            return True
        except (SyntaxError, ValueError):
            return False
    cmd = {"php": ["php", "-n", "-l"], "javascript": ["node", "--check"], "ruby": ["ruby", "-c"]}.get(lang)
    if not cmd or not shutil.which(cmd[0]):
        raise LookupError(lang)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, os.path.basename(file))
        with open(path, "w", encoding="utf-8", errors="replace") as f:
            f.write(text)
        return subprocess.run(cmd + [path], capture_output=True, stdin=subprocess.DEVNULL, timeout=20).returncode == 0
