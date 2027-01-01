"""Mine real regressions from public Python projects.
With WB_CODE=1 it takes any message about a fix, and keeps only tests whose error is raised inside the code of the project.
For a commit whose message says that something worked before, and that adds a test: run the new test on the version before the fix, keep the error,
then let `git bisect run` find the commit where that test first began to fail. Nobody labels anything by hand."""
import glob, json, os, re, subprocess, sys, tempfile, time, shutil
SRC = "/tmp/gt"
TESTF = re.compile(r"(^|/)(tests?|testing)/.*\.py$|(^|/)test_[^/]*\.py$|_test\.py$")
WORDS = r"regress|broke |broken by|broken in|since (v|version )?[0-9]|no longer work|used to work|introduced (in|by)|bisect"   # the message says it worked before
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONWARNINGS": "ignore", "PY_COLORS": "0", "NO_COLOR": "1", "COLUMNS": "160", "GIT_CONFIG_GLOBAL": "/dev/null"}
PY = "/tmp/wbenv/bin/python"
CODE = os.environ.get("WB_CODE"); OUT = "/tmp/gr2" if CODE else "/tmp/gr"; WORK = "/tmp/gw2" if CODE else "/tmp/gw"
if CODE: WORDS = r"fix|bug|crash|error|exception|issue|broke|wrong|#[0-9]"
OLD = {c["origin"] for f in glob.glob("/tmp/gr/*.json") for c in json.load(open(f))["cases"]} | {c["fix"] for f in glob.glob("/tmp/gr/*.json") for c in json.load(open(f))["cases"]} if CODE else set()
def in_code(o):
    m = re.findall(r"^(\S+\.py):\d+: \w+", o, re.M)
    return bool(m) and not TESTF.search(m[-1]) and not m[-1].startswith(("/", ".."))
def g(d, *a, ok=False):
    r = subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, errors="replace", env=ENV)
    if r.returncode and not ok: raise RuntimeError(r.stderr[:300])
    return r.stdout
def test(d, ids, t=40):
    env = {**ENV, "PYTHONPATH": f"{d}/src:{d}/lib:{d}"}
    try:
        r = subprocess.run([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:randomly", "-o", "addopts=", "-rf", "--no-header", "--maxfail=8", *ids], cwd=d, capture_output=True, text=True, errors="replace", timeout=t, env=env)
        return r.returncode, r.stdout
    except subprocess.TimeoutExpired: return 99, ""
def overlay(d, fix, files): g(d, "checkout", "-q", fix, "--", *files)
def clean(d, rev): g(d, "reset", "-q", "--hard"); g(d, "clean", "-fdq"); g(d, "checkout", "-q", "-f", rev)
def mine(name, budget=int(os.environ.get("WB_TIME", 170)), cap=6):
    t0 = time.time(); src = f"{SRC}/{name}"; d = f"{WORK}/{name}"; shutil.rmtree(d, ignore_errors=True); os.makedirs(WORK, exist_ok=True)
    subprocess.run(["git", "clone", "-q", src, d], check=True, env=ENV); out, stats = [], dict(tried=0, failing=0, never=0, unclear=0)
    log = g(d, "log", "--no-merges", "--since=2016-01-01", "-i", "-E", f"--grep={WORDS}", "--name-only", "--format=\x1e%H\x1f%s\x1f")
    for chunk in log.split("\x1e")[1:]:
        if time.time() - t0 > budget or len(out) >= cap: break
        fix, subj, names = chunk.split("\x1f"); files = names.split()
        tests = [f for f in files if TESTF.search(f)]; code = [f for f in files if f.endswith(".py") and not TESTF.search(f) and not re.search(r"^(docs?|examples?|setup|bench)", f)]
        if not tests or not code or len(code) > 6: continue
        try:
            par = g(d, "rev-parse", f"{fix}^").strip(); clean(d, par); overlay(d, fix, tests); stats["tried"] += 1
            runs = [t for t in tests if os.path.exists(f"{d}/{t}") and "conftest" not in t and "__init__" not in t]
            if not runs: continue
            if fix in OLD: continue
            c, o = test(d, runs)
            if c != 1: continue
            ids = []
            for m in re.finditer(r"^FAILED (\S+?::[^\n]+?)(?: - .*)?$", o, re.M):
                fn = m.group(1).split("[")[0]
                if fn not in [x.split("[")[0] for x in ids]: ids.append(m.group(1))
            if not ids: continue
            if CODE: ids = [i for i in ids[:5] if in_code(test(d, [i])[1])][:2]
            clean(d, fix); ids = [i for i in ids[:4] if test(d, [i])[0] == 0][:1]
            if not ids: continue
            stats["failing"] += 1; tid = ids[0]
            clean(d, par); overlay(d, fix, tests); c, trace = test(d, [tid])
            if c != 1: continue
            good = None
            for k in (8, 30, 100, 300, 800, 2000):
                rev = g(d, "rev-parse", "-q", "--verify", f"{par}~{k}", ok=True).strip()
                if not rev: break
                clean(d, rev); overlay(d, fix, tests)
                if test(d, [tid])[0] == 0: good = rev; break
            if not good: stats["never"] += 1; continue
            clean(d, par); sc = tempfile.mktemp(suffix=".sh")
            open(sc, "w").write(f"""#!/bin/bash
git checkout -q {fix} -- {' '.join(tests)} || exit 125
PYTHONPATH={d}/src:{d}/lib:{d} timeout 40 {PY} -m pytest -q -p no:cacheprovider -p no:randomly -o addopts= --no-header "$WB_ID" >/dev/null 2>&1; c=$?
git reset -q --hard; git clean -fdq
[ $c = 0 ] && exit 0; [ $c = 1 ] && exit 1; exit 125
""")
            g(d, "bisect", "start", par, good)
            r = subprocess.run(["git", "bisect", "run", "bash", sc], cwd=d, capture_output=True, text=True, env={**ENV, "WB_ID": tid}, timeout=600)
            m = re.search(r"^([0-9a-f]{40}) is the first bad commit", r.stdout, re.M); g(d, "bisect", "reset", ok=True)
            if not m: stats["unclear"] += 1; continue
            org = m.group(1)
            if len(g(d, "rev-list", "--parents", "-n1", org).split()) > 2: stats["unclear"] += 1; continue
            if org in OLD or any(x["origin"] == org for x in out): stats["same"] = stats.get("same", 0) + 1; continue
            out.append(dict(project=name, fix=fix, before=par, origin=org, test=tid, files=tests, trace=trace,
                            subject=g(d, "log", "-1", "--format=%s", org).strip(), behind=int(g(d, "rev-list", "--count", f"{org}..{par}")), dates=[g(d, "log", "-1", "--format=%cs", x).strip() for x in (org, fix)]))
            print(name, "FOUND", org[:8], "->", fix[:8], tid[-60:], flush=True)
        except Exception as e:
            g(d, "bisect", "reset", ok=True); print(name, "ERR", str(e)[:120].replace("\n", " "), flush=True)
    json.dump(dict(stats=stats, cases=out), open(f"{OUT}/{name}.json", "w")); print(name, stats, len(out), round(time.time() - t0), flush=True); shutil.rmtree(d, ignore_errors=True)
if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for n in sys.argv[1:]:
        try: mine(n)
        except Exception as e: print(n, "FAILED", e, flush=True)
