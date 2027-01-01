"""Plant one bug inside a real commit of a real project, replay the real commits that came after it, and run the tests.
The origin is known because the script made it. Sites and kinds of bugs are chosen at random with a fixed seed."""
import ast, glob, json, os, random, re, shutil, subprocess, sys, time
from run_real import ENV, PY, SRC, TESTF, g
W = "/tmp/gp"; K = 20
def run(d, args, t):
    env = {**ENV, "PYTHONPATH": f"{d}/src:{d}/lib:{d}"}
    try: return subprocess.run([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:randomly", "-o", "addopts=", "-rf", "--no-header", *args], cwd=d, capture_output=True, text=True, errors="replace", timeout=t, env=env).stdout
    except subprocess.TimeoutExpired: return None
def in_code(o):
    m = re.findall(r"^(\S+\.py):\d+: \w+", o, re.M)
    return bool(m) and not TESTF.search(m[-1]) and not m[-1].startswith(("/", ".."))
def seg(lines, a, b): return "\n".join(lines[a - 1:b]) + "\n"
def sites(text):
    """Every place where one small, believable mistake can be made: (kind, old lines, new lines)."""
    L, out = text.split("\n"), []
    for n in ast.walk(ast.parse(text)):
        if isinstance(n, ast.If) and not n.orelse and len(n.body) <= 2 and n.end_lineno - n.lineno <= 4 and any(isinstance(b, (ast.Return, ast.Assign, ast.Continue)) for b in n.body) and not L[n.lineno - 1].lstrip().startswith("elif"):
            out.append(("check removed", n.lineno, n.end_lineno, ""))
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("__") and len(n.body) > 1:
            l = L[n.lineno - 1]; out.append(("function renamed", n.lineno, n.lineno, l.replace("def " + n.name, "def " + n.name + "_value", 1) + "\n"))
            if isinstance(n.body[-1], ast.Return) and n.body[-1].value is not None and n.body[-1].lineno == n.body[-1].end_lineno:
                l = L[n.body[-1].lineno - 1]; out.append(("return lost", n.body[-1].lineno, n.body[-1].lineno, l.replace("return ", "", 1) + "\n"))
            if n.args.args and n.lineno == n.body[0].lineno - 1 and not n.args.defaults and not n.args.vararg and not n.args.kwarg and not n.args.kwonlyargs and re.search(r"\)\s*(->.*)?:\s*$", L[n.lineno - 1]):
                l = L[n.lineno - 1]; out.append(("argument added", n.lineno, n.lineno, re.sub(r"\)(\s*(?:->.*)?:\s*)$", r", mode)\1", l) + "\n"))
            if n.name == "__init__": pass
        if isinstance(n, ast.FunctionDef) and n.name == "__init__":
            for b in n.body:
                if isinstance(b, ast.Assign) and b.lineno == b.end_lineno and isinstance(b.targets[0], ast.Attribute):
                    a = b.targets[0].attr; l = L[b.lineno - 1]; out.append(("attribute renamed", b.lineno, b.lineno, l.replace("self." + a, "self." + a + "_list", 1) + "\n"))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" and len(n.args) == 2 and n.lineno == n.end_lineno:
            l = L[n.lineno - 1]; s = l.encode()[n.col_offset:n.end_col_offset].decode(); f = ast.get_source_segment(text, n.func.value); k = ast.get_source_segment(text, n.args[0])
            if f and k and s in l: out.append(("default removed", n.lineno, n.lineno, l.replace(s, f"{f}[{k}]", 1) + "\n"))
    return [(k, seg(L, a, b), new) for k, a, b, new in out]
def plant(name, want=4, budget=240):
    t0 = time.time(); rnd = random.Random("brokewhy" + name); d = f"{W}/{name}"; shutil.rmtree(d, ignore_errors=True); os.makedirs(W, exist_ok=True)
    subprocess.run(["git", "clone", "-q", f"{SRC}/{name}", d], check=True, env=ENV); tip = g(d, "rev-parse", "HEAD").strip()
    t = time.time(); base = run(d, [], 75)
    if base is None or " passed" not in base: return print(name, "skip: tests do not run or are slow", flush=True)
    dt = time.time() - t; badids = set(re.findall(r"^(?:FAILED|ERROR) (\S+)", base, re.M))
    if len(badids) > 40: return print(name, "skip: many tests fail already", flush=True)
    chain = g(d, "rev-list", "--first-parent", f"-n{K + 1}", "HEAD").split()[::-1]
    files = [f for f in g(d, "ls-files", "*.py").split() if not TESTF.search(f) and not re.search(r"(^|/)(docs?|examples?|bench\w*|scripts?|tools|setup)[/.]|conftest|noxfile|_version|vendor", f)]
    pool = []
    for f in files:
        try: x = open(f"{d}/{f}").read(); pool += [(f, *s) for s in sites(x) if x.count(s[1]) == 1]
        except (SyntaxError, UnicodeDecodeError, RecursionError): pass
    kinds = sorted({p[1] for p in pool}); out, tries = [], 0
    while len(out) < want and tries < 40 and time.time() - t0 < budget and kinds:
        tries += 1; kind = rnd.choice(kinds); f, _, old, new = rnd.choice([p for p in pool if p[1] == kind]); at = rnd.randint(1, K)
        try:
            g(d, "checkout", "-q", "-f", tip); x = open(f"{d}/{f}").read(); y = x.replace(old, new); ast.parse(y)
        except (SyntaxError, RuntimeError): continue
        open(f"{d}/{f}", "w").write(y); o = run(d, ["-x", *[z for b in badids for z in ("--deselect", b)]], min(90, dt * 2 + 15)); g(d, "checkout", "-q", "-f", tip)
        if not o: continue
        m = re.search(r"^FAILED (\S+?::[^\n]+?)(?: - .*)?$", o, re.M)
        if not m or not in_code(o): continue
        # write the history again from the chosen commit on, with the mistake inside that commit
        par, origin, good = g(d, "rev-parse", f"{chain[at]}^").strip(), None, True
        for c in chain[at:]:
            g(d, "checkout", "-q", "-f", "--detach", c)
            try: x = open(f"{d}/{f}").read()
            except OSError: good = False; break
            if x.count(old) != 1: good = False; break
            open(f"{d}/{f}", "w").write(x.replace(old, new)); g(d, "add", "-A"); tree = g(d, "write-tree").strip()
            an, ae, ad, cd, msg = g(d, "log", "-1", "--format=%an%x1f%ae%x1f%aI%x1f%cI%x1f%B", c).split("\x1f", 4)
            r = subprocess.run(["git", "-C", d, "commit-tree", tree, "-p", par, "-F", "-"], input=msg, capture_output=True, text=True, env={**ENV, "GIT_AUTHOR_NAME": an, "GIT_AUTHOR_EMAIL": ae, "GIT_AUTHOR_DATE": ad, "GIT_COMMITTER_NAME": "x", "GIT_COMMITTER_EMAIL": "x@x", "GIT_COMMITTER_DATE": cd}); par = r.stdout.strip(); origin = origin or par; g(d, "reset", "-q", "--hard")
        if not good: continue
        ref = f"refs/heads/wb{len(out)}"; g(d, "update-ref", ref, par)
        out.append(dict(project=name, kind=kind, file=f, origin=origin, tip=par, ref=ref, behind=K - at, test=m.group(1), trace=o.replace(d + "/", "")))
        print(name, "PLANTED", kind, f, f"{K - at} commits ago", flush=True)
    g(d, "checkout", "-q", "-f", tip)
    os.makedirs("/tmp/gpr", exist_ok=True); json.dump(out, open(f"/tmp/gpr/{name}.json", "w")); print(name, len(out), "of", tries, "tries", round(time.time() - t0), flush=True)
def score(out_file):
    from brokewhy.cli import analyze, events_in
    from brokewhy.repo import Repo, git
    from brokewhy.suspect import TEST
    rows = []
    for f in sorted(glob.glob("/tmp/gpr/*.json")):
        for c in json.load(open(f)):
            d = f"{W}/{c['project']}"; g(d, "checkout", "-q", "-f", c["tip"]); t = time.time(); ps = [p for p in analyze(events_in(c["trace"], "run"), d) if p.file]; dt = time.time() - t
            row = {k: c[k] for k in ("project", "kind", "file", "behind", "test")} | dict(origin=c["origin"][:10], secs=round(dt, 1), rank=0, strong=False, blame=False, blame_new=False, last=False, newest=c["behind"] == 0)
            if ps:
                p = ps[0]; ss = [s.commit.sha for s in p.verdict.suspects]; repo = Repo(d)
                row.update(error=p.event.kind, at=f"{p.file}:{p.line}", message=p.event.message[:100], rank=ss.index(c["origin"]) + 1 if c["origin"] in ss else 0, strong=p.verdict.strong, pick=[(s.commit.subject[:50], round(s.score, 2), s.reasons[:2]) for s in p.verdict.suspects[:2]], same_file=p.file == c["file"])
                fr = []
                for x in p.event.frames:
                    y = repo.locate(x.file)
                    if y and not TEST.search(y):
                        try: b = git(d, "blame", "-w", "--porcelain", "-L", f"{x.line},{x.line}", "HEAD", "--", y).split()[0]; fr.append((int(git(d, "log", "-1", "--format=%ct", b)), b, y))
                        except RuntimeError: pass
                if fr: row.update(blame=fr[0][1] == c["origin"], blame_new=max(fr)[1] == c["origin"], last=git(d, "log", "-1", "--format=%H", "--", fr[0][2]).strip() == c["origin"])
            rows.append(row)
    tot = dict(n=len(rows), projects=len({r["project"] for r in rows}), top1=sum(r["rank"] == 1 for r in rows), top3=sum(0 < r["rank"] <= 3 for r in rows), top5=sum(r["rank"] > 0 for r in rows), strong=sum(r["strong"] for r in rows), strong_right=sum(r["strong"] and r["rank"] == 1 for r in rows), **{k: sum(r[k] for r in rows) for k in ("blame", "blame_new", "last", "newest")})
    json.dump(dict(total=tot, rows=rows), open(out_file, "w"), indent=1); print(tot)
    for k in sorted({r["kind"] for r in rows}): x = [r for r in rows if r["kind"] == k]; print(k, len(x), "first", sum(r["rank"] == 1 for r in x), "top3", sum(0 < r["rank"] <= 3 for r in x), "blame", sum(r["blame"] for r in x), "newest blame", sum(r["blame_new"] for r in x))
if __name__ == "__main__":
    if sys.argv[1] == "score": score(sys.argv[2])
    else:
        for n in sys.argv[1:]:
            try: plant(n)
            except Exception as e: print(n, "ERR", repr(e)[:160], flush=True)
