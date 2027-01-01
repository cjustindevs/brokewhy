"""Run every case at every commit, find the real origin, then ask each method for its answer."""
import json, os, subprocess, sys, tempfile, shutil
from brokewhy.cli import analyze, events_in
from brokewhy.repo import git
import cases
ENV = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GO111MODULE": "off", "NODE_NO_WARNINGS": "1"}
def sh(d, cmd, env=ENV):
    r = subprocess.run(cmd, cwd=d, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr
def one(name, lang, steps):
    d = tempfile.mkdtemp(); sh(d, ["git", "init", "-q"]); shas, res = [], []
    for i, (msg, edits) in enumerate(steps):
        for f, old, new in edits:
            p = os.path.join(d, f)
            if old == "": open(p, "w").write(new)
            else:
                t = open(p).read(); assert old in t, (name, msg, old); open(p, "w").write(t.replace(old, new, 1))
        when = f"2026-11-{i+1:02d}T09:00:00+0800"
        e = {**ENV, "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@b.c", "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@b.c", "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
        sh(d, ["git", "add", "-A"]); sh(d, ["git", "commit", "-qm", msg], e)
        shas.append(git(d, "rev-parse", "HEAD").strip())
        shutil.rmtree("/tmp/wb_java", ignore_errors=True)
        c, out = sh(d, cases.RUN[lang]); res.append((c, out))
        for x in ("__pycache__",): shutil.rmtree(os.path.join(d, x), ignore_errors=True)
    bad = [c != 0 for c, _ in res]
    assert not bad[0] and bad[-1], (name, bad, res[-1][1][:300])
    k = bad.index(True); assert all(bad[k:]), (name, bad)
    truth = shas[k]; log = res[-1][1]
    ps = [p for p in analyze(events_in(log, "run"), d) if p.file]
    row = dict(case=name, lang=lang, truth=k, read=bool(ps), top1=False, top3=False, strong=False, blame=False, last=False, newest=truth == shas[-1])
    if ps:
        p = ps[0]; s = [x.commit.sha for x in p.verdict.suspects]
        row.update(file=f"{p.file}:{p.line}", top1=s[:1] == [truth], top3=truth in s[:3], strong=p.verdict.strong, pick=shas.index(s[0]) if s else None, why=p.verdict.suspects[0].reasons[:2] if s else [],
                   blame=git(d, "blame", "-w", "--porcelain", "-L", f"{p.line},{p.line}", "HEAD", "--", p.file).split()[0] == truth,
                   last=git(d, "log", "-1", "--format=%H", "--", p.file).strip() == truth)
    shutil.rmtree(d); return row
if __name__ == "__main__":
    which = sys.argv[1]
    rows = [one(*c) for c in getattr(cases, which)]
    s = lambda k: sum(r[k] for r in rows)
    out = dict(set=which, n=len(rows), **{k: s(k) for k in ("read", "top1", "top3", "blame", "last", "newest", "strong")}, strong_right=sum(r["strong"] and r["top1"] for r in rows), rows=rows)
    json.dump(out, open(f"results/history_{which.lower()}.json", "w"), indent=1)
    print({k: v for k, v in out.items() if k != "rows"})
    for r in rows:
        if not r["top1"]: print("MISS", r)
