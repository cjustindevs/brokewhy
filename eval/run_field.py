"""Run the file checks on large public projects. Each finding was then opened and judged by hand (see FIELD in results)."""
import json, os, subprocess, sys, time
rows = []
for d in sys.argv[2:]:
    n = len([f for f in subprocess.run(["git", "-C", d, "ls-files"], capture_output=True, text=True).stdout.splitlines() if f.rsplit(".", 1)[-1] in "py js mjs cjs ts tsx jsx php rb vue".split()])
    t = time.time(); r = json.loads(subprocess.run(["brokewhy", "scan", d, "--no-history", "--format", "json"], capture_output=True, text=True).stdout)
    rows.append(dict(project=os.path.basename(d.rstrip("/")), commit=subprocess.run(["git", "-C", d, "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip(), files=n, secs=round(time.time() - t, 1), notes=r["notes"][1:], found=[dict(file=p["file"], line=p["line"], kind=p["kind"], message=p["message"]) for p in r["problems"]]))
    print(rows[-1]["project"], n, rows[-1]["secs"], len(rows[-1]["found"]))
json.dump(rows, open(sys.argv[1], "w"), indent=1)
print(sum(r["files"] for r in rows), "files", sum(len(r["found"]) for r in rows), "found")
