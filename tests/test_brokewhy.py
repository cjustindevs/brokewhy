import json, os, subprocess, sys
import pytest
from brokewhy import cli, report
from brokewhy.build import parse_build
from brokewhy.explain import explain
from brokewhy.group import group, shape
from brokewhy.repo import Repo
from brokewhy.traces import Event, parse

HERE = os.path.dirname(__file__)
SAMPLES = json.load(open(os.path.join(HERE, "..", "eval", "results", "trace_texts.json")))
ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@b.c", "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@b.c"}


@pytest.fixture
def proj(tmp_path):
    class P:
        root = str(tmp_path)
        day = 0
        def git(self, *a, **e): return subprocess.run(["git", "-C", self.root, *a], check=True, capture_output=True, text=True, env={**ENV, **e}).stdout.strip()
        def write(self, f, t):
            p = tmp_path / f; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t, encoding="utf-8")
        def commit(self, msg):
            self.day += 1; d = f"2026-11-{self.day:02d}T09:00:00+0000"
            self.git("add", "-A"); self.git("commit", "-qm", msg, GIT_AUTHOR_DATE=d, GIT_COMMITTER_DATE=d); return self.git("rev-parse", "HEAD")
    p = P(); p.git("init", "-q"); return p


def py_trace(path, line, func, err): return f'Traceback (most recent call last):\n  File "{path}", line {line}, in {func}\n    x\n{err}\n'


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_reads_every_language(name):
    d = SAMPLES[name]
    ev = cli.events_in(d["text"], "x")
    assert len(ev) == 1 and ev[0].kind == d["kind"]
    assert any(os.path.basename(f.file) == d["file"] and f.line == d["line"] for f in ev[0].frames)


def test_laravel_log_keeps_the_real_error_inside_a_view():
    log = ('[2026-12-28 19:12:01] local.ERROR: boom (View: /app/resources/views/a.blade.php) {"exception":"[object] (Illuminate\\\\View\\\\ViewException(code: 0): boom (View: /app/resources/views/a.blade.php) at /app/storage/framework/views/1.php:3)\n[stacktrace]\n#0 /app/vendor/x.php(3): y()\n\n'
           '[previous exception] [object] (ErrorException(code: 0): boom at /app/app/Models/A.php:9)\n[stacktrace]\n#0 /app/app/B.php(4): z()\n"}\n')
    e = parse(log)[0]
    assert (e.kind, e.time) == ("ErrorException", "2026-12-28 19:12:01")
    assert [f.file for f in e.frames][:2] == ["/app/resources/views/a.blade.php", "/app/app/Models/A.php"]


def test_same_error_is_counted_once(proj):
    proj.write("a.py", "x = 1\n"); proj.commit("one")
    t = "".join(f"2026-12-0{d} 10:00:00 ERROR\n" + py_trace("/srv/app/a.py", 1, "f", f"ValueError: bad id {d}") for d in (1, 2, 3))
    p = cli.analyze(parse(t), proj.root, history=False)
    assert len(p) == 1 and p[0].count == 3 and p[0].file == "a.py"
    assert (p[0].first[:10], p[0].last[:10]) == ("2026-12-01", "2026-12-03")


def test_finds_the_commit_that_removed_a_check(proj):
    proj.write("a.py", "def f(u):\n    if u is None:\n        return ''\n    return u.name\n"); proj.commit("Add f")
    proj.write("a.py", "def f(u):\n    return u.name\n"); bad = proj.commit("Simplify")
    proj.write("a.py", "def f(u):\n    return u.name.upper()\n"); proj.commit("Use capitals")
    p = cli.analyze(parse(py_trace("a.py", 2, "f", "AttributeError: 'NoneType' object has no attribute 'name'")), proj.root)[0]
    assert p.verdict.suspects[0].commit.sha == bad and "removed a check" in p.verdict.suspects[0].reasons[0]


def test_finds_a_rename_in_another_file(proj):
    proj.write("a.js", "const c = require('./c');\nfunction go() {\n  return c.sum();\n}\n"); proj.write("c.js", "exports.sum = function () {\n  return 1;\n};\n"); proj.commit("Add")
    proj.write("c.js", "exports.addAll = function () {\n  return 1;\n};\n"); bad = proj.commit("Better names")
    t = "TypeError: c.sum is not a function\n    at go (/x/y/a.js:3:12)\n"
    assert cli.analyze(parse(t), proj.root)[0].verdict.suspects[0].commit.sha == bad


def test_spacing_changes_are_never_blamed(proj):
    proj.write("a.py", "def f(d):\n    return d.get('k', 0) + 1\n"); proj.commit("Add f")
    proj.write("a.py", "def f(d):\n    return d['k'] + 1\n"); bad = proj.commit("Read directly")
    proj.write("a.py", "def f(d):\n    return (\n        d['k'] + 1\n    )\n"); fmt = proj.commit("Reformat")
    v = cli.analyze(parse(py_trace("a.py", 3, "f", "KeyError: 'k'")), proj.root)[0].verdict
    assert v.suspects[0].commit.sha == bad and fmt not in [s.commit.sha for s in v.suspects]


def test_syntax_error_origin_is_proved(proj):
    proj.write("a.py", "x = [1]\n"); proj.commit("Good")
    proj.write("a.py", "x = [1\n"); bad = proj.commit("Oops")
    proj.write("a.py", "x = [1\ny = 2\n"); proj.commit("More work")
    from brokewhy.checks import check
    p = cli.analyze(check(proj.root, ["a.py"]), proj.root)[0]
    assert p.verdict.proved and p.verdict.suspects[0].commit.sha == bad


def test_error_before_a_later_change_is_likely_fixed(proj):
    proj.write("a.py", "def f(n):\n    return 1 / n\n"); proj.commit("Add f")
    t = "2026-11-01 23:30:00 ERROR\n" + py_trace("a.py", 2, "f", "ZeroDivisionError: division by zero")
    assert cli.analyze(parse(t), proj.root)[0].status == "FIX NOW"
    proj.write("a.py", "def f(n):\n    return 1 / n if n else 0\n"); fix = proj.commit("Handle zero")
    p = cli.analyze(parse(t), proj.root)[0]
    assert p.status == "LIKELY FIXED" and p.fixed_by.sha == fix


def test_edits_that_are_not_committed_do_not_shift_the_line(proj):
    proj.write("a.py", "def f(u):\n    return u.name\n"); first = proj.commit("Add f")
    proj.write("a.py", "# one\n# two\n\ndef f(u):\n    return u.name\n")
    p = cli.analyze(parse(py_trace("a.py", 5, "f", "AttributeError: 'NoneType' object has no attribute 'name'")), proj.root)[0]
    assert p.line == 5 and p.verdict.suspects[0].commit.sha == first


def test_paths_from_another_computer(proj):
    proj.write("app/Models/User.php", "<?php\n"); proj.write("User.php", "<?php\n"); proj.commit("one"); r = Repo(proj.root)
    assert r.locate("/var/www/site/app/Models/User.php") == "app/Models/User.php"
    assert r.locate("C:\\xampp\\htdocs\\site\\app\\Models\\User.php") == "app/Models/User.php"
    assert r.locate("/var/www/site/vendor/x/User.php") is None


def test_library_errors_are_outside(proj):
    proj.write("a.py", "x\n"); proj.commit("one")
    assert cli.analyze(parse(py_trace("/usr/lib/python3/json.py", 3, "f", "ValueError: no")), proj.root)[0].status == "OUTSIDE"


def test_laravel_route_to_a_missing_method(proj):
    proj.write("app/Http/Controllers/AController.php", "<?php\nnamespace App\\Http\\Controllers;\nclass AController extends Controller\n{\n    public function show() {}\n}\n")
    proj.write("app/Http/Controllers/Controller.php", "<?php\nnamespace App\\Http\\Controllers;\nabstract class Controller\n{\n}\n")
    proj.write("routes/web.php", "<?php\nuse App\\Http\\Controllers\\AController;\nRoute::get('/a', [AController::class, 'show']);\nRoute::get('/b', [AController::class, 'gone']);\n")
    from brokewhy.checks import check
    got = check(proj.root, ["routes/web.php", "app/Http/Controllers/AController.php"], lint=False)
    assert [(e.kind, e.frames[0].line) for e in got] == [("MissingMethod", 4)]


def test_output_hides_personal_data_and_terminal_codes():
    s = report.clean("Duplicate entry 'ana.cruz@example.com' \x1b[31m password=hunter2 09171234567")
    assert "ana.cruz" not in s and "hunter2" not in s and "\x1b" not in s and "0917" not in s


def test_page_escapes_what_it_shows(proj):
    from brokewhy.page import page
    proj.write("a.py", "x = '<script>'\n"); proj.commit("one")
    h = page(cli.analyze(parse(py_trace("a.py", 1, "f", "ValueError: <script>alert(1)</script>")), proj.root), proj.root)
    assert "<script>" not in h and "&lt;script&gt;" in h


def test_run_command_and_formats(proj, capsys):
    proj.write("m.py", "def f():\n    return {}['k']\nf()\n"); proj.commit("one")
    assert cli.main(["run", "--path", proj.root, "--format", "json", "--", sys.executable, "m.py"]) == 1
    d = json.loads(capsys.readouterr().out)["problems"][0]
    assert (d["kind"], d["file"], d["line"]) == ("KeyError", "m.py", 2)
    assert cli.main(["run", "--path", proj.root, "--format", "sarif", "--", sys.executable, "m.py"]) == 1
    assert json.loads(capsys.readouterr().out)["runs"][0]["results"][0]["level"] == "error"


def test_folder_without_git_still_works(tmp_path, capsys):
    (tmp_path / "a.py").write_text("x = [\n")
    assert cli.main(["scan", str(tmp_path)]) == 1 and "not a Git repository" in capsys.readouterr().out


def test_clean_project_returns_zero(proj, capsys):
    proj.write("a.py", "x = 1\n"); proj.commit("one")
    assert cli.main(["scan", proj.root]) == 0 and "No errors found" in capsys.readouterr().out


def test_plain_words():
    assert "null" in explain(Event("php", "Error", "Call to a member function name() on null"))[0]
    assert explain(Event("python", "Strange", "???")) == ("", "")
    assert shape("User 12 a@b.co") == shape("User 99 z@y.co")


def test_separator_characters_inside_files_do_no_harm(proj):
    proj.write("a.py", "S = '\x1e\x1f'\ndef f(u):\n    return u.name  # \x1e\x1f\n"); proj.commit("one")
    p = cli.analyze(parse(py_trace("a.py", 3, "f", "AttributeError: 'NoneType' object has no attribute 'name'")), proj.root)[0]
    assert p.verdict.suspects


def test_attribute_renamed_where_it_is_set(proj):
    proj.write("a.py", "class A:\n    def __init__(self, tags):\n        self.tags = tags\n\n    def show(self):\n        return self.tags\n"); proj.commit("Add A")
    proj.write("a.py", "class A:\n    def __init__(self, tags):\n        self.tags_list = tags\n\n    def show(self):\n        return self.tags\n"); bad = proj.commit("Cleanup")
    proj.write("a.py", "class A:\n    def __init__(self, tags):\n        self.tags_list = tags\n\n    def show(self):\n        # all tags\n        return self.tags\n"); proj.commit("Comment")
    p = cli.analyze(parse(py_trace("a.py", 7, "show", "AttributeError: 'A' object has no attribute 'tags'")), proj.root)[0]
    assert p.verdict.suspects[0].commit.sha == bad


# ---------- the name in big letters ----------
def test_the_name_fits_in_the_terminal():
    from brokewhy import banner
    for room, bold, face in banner.SIZES:
        for out in (0, 2, 3):
            at = banner.picture(bold, face, out)
            assert min(y for _, y in at) >= 0 and max(y for _, y in at) < banner.HEIGHT
            assert all("\033" not in l and len(l) < room for l in banner.lines(at, False))


@pytest.mark.parametrize("columns,big", [(120, True), (80, True), (50, False)])
def test_no_command_shows_the_name_and_what_to_type(monkeypatch, capsys, columns, big):
    monkeypatch.setenv("COLUMNS", str(columns))
    assert cli.main([]) == 0
    out = capsys.readouterr().out
    assert ("█" in out) is big and "brokewhy scan" in out and "\033" not in out
    assert all(len(l) < max(columns, 70) for l in out.splitlines())
