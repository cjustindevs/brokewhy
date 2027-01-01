"""Ask brokewhy and three simpler methods for the origin of every mined regression."""
from split import side
import json, glob, os, re, subprocess, sys, time, shutil
from brokewhy.cli import analyze, events_in
from brokewhy.repo import Repo, git
from brokewhy.suspect import TEST
def score(c, src="/tmp/gt"):
    d = f"/tmp/gs/{c['project']}"
    if not os.path.isdir(d): os.makedirs("/tmp/gs", exist_ok=True); subprocess.run(["git", "clone", "-q", f"{src}/{c['project']}", d], check=True)
    for a in (["reset", "-q", "--hard"], ["clean", "-fdq"], ["checkout", "-q", "-f", c["before"]], ["checkout", "-q", c["fix"], "--", *c["files"]], ["reset", "-q"]): subprocess.run(["git", "-C", d, *a], check=True, capture_output=True)
    t = time.time(); ev = events_in(re.sub(r"/tmp/gw2?/" + re.escape(c['project']) + "/", "", c["trace"]), "run"); ps = analyze(ev, d); dt = time.time() - t
    row = dict(project=c["project"], origin=c["origin"][:10], subject=c["subject"], behind=c["behind"], kind=ev[0].kind if ev else "", secs=round(dt, 2), crash=False, top1=False, top3=False, top5=False, strong=False, blame=False, blame_new=False, last=False, newest=c["behind"] == 0)
    ps = [p for p in ps if p.file]
    if not ps: return row
    p = ps[0]; repo = Repo(d); ss = [s.commit.sha for s in p.verdict.suspects]
    row.update(file=f"{p.file}:{p.line}", crash=not TEST.search(p.file), message=p.event.message[:100], top1=ss[:1] == [c["origin"]], top3=c["origin"] in ss[:3], top5=c["origin"] in ss, rank=ss.index(c["origin"]) + 1 if c["origin"] in ss else 0, strong=p.verdict.strong,
               picks=[(s.commit.sha[:10], round(s.score, 2), s.commit.subject[:60], s.reasons[:2]) for s in p.verdict.suspects[:3]])
    fr = []
    for f in p.event.frames:
        x = repo.locate(f.file)
        if x and not TEST.search(x):
            try:
                b = git(d, "blame", "-w", "--porcelain", "-L", f"{f.line},{f.line}", "HEAD", "--", x).split()[0]; fr.append((int(git(d, "log", "-1", "--format=%ct", b)), b, x))
            except RuntimeError: pass
    if fr:
        row["blame"] = fr[0][1] == c["origin"]; row["blame_new"] = max(fr)[1] == c["origin"]
        row["last"] = git(d, "log", "-1", "--format=%H", "--", fr[0][2]).strip() == c["origin"]
    return row
if __name__ == "__main__":
    which, out = sys.argv[2], sys.argv[1]; rows = []
    for f in sorted(glob.glob(os.environ.get("WB_CASES", "/tmp/gr") + "/*.json")):
        n = os.path.basename(f)[:-5]
        if which != "all" and side(n) != which: continue
        rows += [score(c) for c in json.load(open(f))["cases"]]
    def tot(r): return {k: sum(x[k] for x in r) for k in ("top1", "top3", "top5", "blame", "blame_new", "last", "newest", "strong")} | dict(n=len(r), strong_right=sum(x["strong"] and x["top1"] for x in r))
    res = dict(all=tot(rows), crash=tot([r for r in rows if r["crash"]]), test_only=tot([r for r in rows if not r["crash"]]), rows=rows); json.dump(res, open(out, "w"), indent=1)
    for k in ("all", "crash", "test_only"): print(k, res[k])
    if "-v" in sys.argv or os.environ.get("V"):
        for r in rows:
            if not r["top1"]: print(json.dumps(r)[:900], "\n")
