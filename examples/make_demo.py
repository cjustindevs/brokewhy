"""Build a small tutoring project with a history, real errors and a log, ready for `brokewhy scan`.
Usage: python make_demo.py FOLDER        (needs Git and PHP)"""
import os, subprocess, sys
D = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "brokewhy-demo")
os.makedirs(D)
ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "Student", "GIT_AUTHOR_EMAIL": "student@example.com", "GIT_COMMITTER_NAME": "Student", "GIT_COMMITTER_EMAIL": "student@example.com"}
def write(f, t):
    p = os.path.join(D, f); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w", encoding="utf-8").write(t)
def edit(f, a, b):
    p = os.path.join(D, f); t = open(p, encoding="utf-8").read(); assert a in t, a; open(p, "w", encoding="utf-8").write(t.replace(a, b, 1))
def commit(msg, day):
    e = {**ENV, "GIT_AUTHOR_DATE": day, "GIT_COMMITTER_DATE": day}
    subprocess.run(["git", "-C", D, "add", "-A"], check=True, env=e); subprocess.run(["git", "-C", D, "commit", "-qm", msg], check=True, env=e)
def visit(page, arg, when, times=1):
    for i in range(times):
        subprocess.run(["php", "index.php", page, str(arg), f"{when[:-2]}{int(when[-2:]) + i:02d}"], cwd=D, capture_output=True)
subprocess.run(["git", "init", "-q", "-b", "main", D], check=True)
write(".gitignore", "storage/\n")
write("index.php", """<?php
foreach (['Helper', 'Session', 'Repo'] as $c) { require __DIR__ . "/app/Models/$c.php"; }
foreach (['SessionController', 'ReportController'] as $c) { require __DIR__ . "/app/Http/Controllers/$c.php"; }
[, $page, $arg, $when] = $argv + [1 => 'session', 2 => '1', 3 => date('Y-m-d H:i:s')];
try {
    echo $page === 'report' ? (new App\\Http\\Controllers\\ReportController())->average((int) $arg) : (new App\\Http\\Controllers\\SessionController())->show((int) $arg);
} catch (Throwable $e) {
    @mkdir(__DIR__ . '/storage/logs', 0777, true);
    $text = "[$when] local.ERROR: {$e->getMessage()} {\\"exception\\":\\"[object] (" . get_class($e) . "(code: 0): {$e->getMessage()} at {$e->getFile()}:{$e->getLine()})\\n[stacktrace]\\n{$e->getTraceAsString()}\\n\\"}\\n";
    file_put_contents(__DIR__ . '/storage/logs/laravel.log', $text, FILE_APPEND);
    exit(1);
}
""")
write("app/Models/Helper.php", "<?php\n\nnamespace App\\Models;\n\nclass Helper\n{\n    public function __construct(public string $name)\n    {\n    }\n\n    public function label(): string\n    {\n        return 'Helper: ' . $this->name;\n    }\n}\n")
write("app/Models/Session.php", "<?php\n\nnamespace App\\Models;\n\nclass Session\n{\n    public ?Helper $helper = null;\n    public array $ratings = [];\n}\n")
write("app/Models/Repo.php", "<?php\n\nnamespace App\\Models;\n\nclass Repo\n{\n    public static function session(int $id): Session\n    {\n        $s = new Session();\n        if ($id === 1) {\n            $s->helper = new Helper('Lea');\n            $s->ratings = [4, 5];\n        }\n        return $s;\n    }\n}\n")
write("app/Http/Controllers/SessionController.php", "<?php\n\nnamespace App\\Http\\Controllers;\n\nuse App\\Models\\Repo;\n\nclass SessionController\n{\n    public function show(int $id): string\n    {\n        $session = Repo::session($id);\n\n        if ($session->helper === null) {\n            return 'No helper yet';\n        }\n\n        return $session->helper->label();\n    }\n}\n")
write("app/Http/Controllers/ReportController.php", "<?php\n\nnamespace App\\Http\\Controllers;\n\nuse App\\Models\\Repo;\n\nclass ReportController\n{\n    public function average(int $id): string\n    {\n        $r = Repo::session($id)->ratings;\n\n        return (string) intdiv(array_sum($r), count($r));\n    }\n\n    public function export(): string\n    {\n        return 'report.pdf';\n    }\n}\n")
write("routes/web.php", "<?php\n\nuse App\\Http\\Controllers\\ReportController;\nuse App\\Http\\Controllers\\SessionController;\nuse Illuminate\\Support\\Facades\\Route;\n\nRoute::get('/sessions/{id}', [SessionController::class, 'show']);\nRoute::get('/reports/{id}', [ReportController::class, 'average']);\nRoute::get('/reports/export', [ReportController::class, 'export']);\n")
commit("Add sessions and reports", "2026-12-01T09:00:00+0800")
visit("report", 2, "2026-12-03 10:15:02", 3)
edit("app/Http/Controllers/ReportController.php", "        return (string) intdiv", "        if ($r === []) {\n            return 'No ratings yet';\n        }\n\n        return (string) intdiv")
commit("Fix report when there are no ratings", "2026-12-04T14:00:00+0800")
edit("app/Http/Controllers/SessionController.php", "        if ($session->helper === null) {\n            return 'No helper yet';\n        }\n\n", "")
commit("Refactor matching", "2026-12-28T16:20:00+0800")
edit("app/Http/Controllers/SessionController.php", "        return $session->helper->label();", "        return strtoupper($session->helper->label());")
commit("Show names in capitals", "2026-12-29T09:10:00+0800")
visit("session", 2, "2026-12-29 11:02:10", 9); visit("session", 7, "2026-12-30 19:12:31", 5)
edit("app/Http/Controllers/ReportController.php", "function export()", "function download()")
commit("Use one word for downloads", "2026-12-30T20:00:00+0800")
write("app/Http/Controllers/ProfileController.php", "<?php\n\nnamespace App\\Http\\Controllers;\n\nclass ProfileController\n{\n    public function edit(): array\n    {\n        return [\n            'name' => 'Ana',\n            'year' => 3,\n        ;\n    }\n}\n")
commit("Start the profile page", "2026-12-31T08:30:00+0800")
print("Demo ready. Try:  cd", D, " then  brokewhy scan")
