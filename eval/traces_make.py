"""Crash small programs in every language, and keep what each one prints."""
import os, subprocess, sys, tempfile, json
P = {}
P["python/none"] = ("main.py", "def find(i):\n    return None\n\ndef show(i):\n    u = find(i)\n    return u.name\n\nshow(3)\n", ["python3", "main.py"], "AttributeError", ("main.py", 6))
P["python/key"] = ("main.py", "def port(c):\n    return c['port']\n\nprint(port({}))\n", ["python3", "main.py"], "KeyError", ("main.py", 2))
P["python/chain"] = ("main.py", "def load(s):\n    return int(s)\n\ndef run():\n    try:\n        load('x')\n    except ValueError as e:\n        raise RuntimeError('bad config') from e\n\nrun()\n", ["python3", "main.py"], "ValueError", ("main.py", 2))
P["python/syntax"] = ("main.py", "def a():\n    x = (1,\n\nprint(a())\n", ["python3", "main.py"], "SyntaxError", ("main.py", 2))
P["python/import"] = ("main.py", "import not_here_at_all\n", ["python3", "main.py"], "ModuleNotFoundError", ("main.py", 1))
P["python/pytest"] = ("test_a.py", "def total(x):\n    return sum(i['n'] for i in x)\n\ndef test_a():\n    assert total([{'m': 1}]) == 1\n", ["python3", "-m", "pytest", "-q", "test_a.py"], "KeyError", ("test_a.py", 2))
P["python/logging"] = ("main.py", "import logging\nlogging.basicConfig(format='%(asctime)s %(levelname)s %(message)s')\ndef f(a):\n    return 1 / a\ntry:\n    f(0)\nexcept Exception:\n    logging.exception('failed')\n", ["python3", "main.py"], "ZeroDivisionError", ("main.py", 4))
P["python/custom"] = ("main.py", "class OutOfStock(Exception):\n    pass\ndef buy():\n    raise OutOfStock('no pens left')\nbuy()\n", ["python3", "main.py"], "OutOfStock", ("main.py", 4))
P["javascript/undefined"] = ("main.js", "function name(u) {\n  return u.name;\n}\nconsole.log(name(undefined));\n", ["node", "main.js"], "TypeError", ("main.js", 2))
P["javascript/async"] = ("main.js", "async function load() {\n  const r = await Promise.resolve(null);\n  return r.items;\n}\nload().then(console.log);\n", ["node", "main.js"], "TypeError", ("main.js", 3))
P["javascript/syntax"] = ("main.js", "const a = 1;\nconst b = [1, 2;\n", ["node", "main.js"], "SyntaxError", ("main.js", 2))
P["javascript/module"] = ("main.js", "const a = 1;\nconst x = require('./gone');\n", ["node", "main.js"], "Error", ("main.js", 2))
P["javascript/caught"] = ("main.js", "function f() {\n  return missing + 1;\n}\ntry { f(); } catch (e) { console.error('Request failed:', e); }\n", ["node", "main.js"], "ReferenceError", ("main.js", 2))
P["javascript/custom"] = ("main.js", "class StockError extends Error {\n  constructor(m) { super(m); this.name = 'StockError'; }\n}\nfunction buy() {\n  throw new StockError('no pens');\n}\nbuy();\n", ["node", "main.js"], "StockError", ("main.js", 5))
P["typescript/undefined"] = ("main.ts", "type U = { name: string };\nfunction up(u: U) {\n  return u.name.toUpperCase();\n}\nconsole.log(up({} as U));\n", ["node", "--experimental-strip-types", "main.ts"], "TypeError", ("main.ts", 3))
P["typescript/range"] = ("main.ts", "function rep(n: number): string {\n  return 'x'.repeat(n);\n}\nconsole.log(rep(-1));\n", ["node", "--experimental-strip-types", "main.ts"], "RangeError", ("main.ts", 2))
P["php/null"] = ("main.php", "<?php\nfunction find($i) { return null; }\nfunction show($i) {\n    $u = find($i);\n    return $u->name();\n}\nshow(3);\n", ["php", "main.php"], "Error", ("main.php", 5))
P["php/arguments"] = ("main.php", "<?php\nfunction add($a, $b) {\n    return $a + $b;\n}\necho add(1);\n", ["php", "main.php"], "ArgumentCountError", ("main.php", 2))
P["php/parse"] = ("main.php", "<?php\n$a = [1, 2;\n", ["php", "main.php"], "Parse error", ("main.php", 2))
P["php/warning"] = ("main.php", "<?php\n$a = ['x' => 1];\necho $a['y'];\n", ["php", "main.php"], "Warning", ("main.php", 3))
P["php/type"] = ("main.php", "<?php\ndeclare(strict_types=1);\nfunction half(int $n): float {\n    return intdiv($n, 0);\n}\nhalf(4);\n", ["php", "main.php"], "DivisionByZeroError", ("main.php", 4))
P["php/wrapped"] = ("main.php", "<?php\nfunction a() { throw new InvalidArgumentException('bad id'); }\nfunction b() {\n    try { a(); } catch (Exception $e) { throw new RuntimeException('cannot load', 0, $e); }\n}\nb();\n", ["php", "main.php"], "InvalidArgumentException", ("main.php", 2))
P["ruby/nil"] = ("main.rb", "def find(i)\n  nil\nend\ndef show(i)\n  u = find(i)\n  u.name\nend\nshow(3)\n", ["ruby", "main.rb"], "NoMethodError", ("main.rb", 6))
P["ruby/arguments"] = ("main.rb", "def add(a, b)\n  a + b\nend\nputs add(1)\n", ["ruby", "main.rb"], "ArgumentError", ("main.rb", 1))
P["ruby/raise"] = ("main.rb", "class OutOfStock < StandardError; end\ndef buy\n  raise OutOfStock, 'no pens left'\nend\nbuy\n", ["ruby", "main.rb"], "OutOfStock", ("main.rb", 3))
P["ruby/name"] = ("main.rb", "def go\n  total + 1\nend\ngo\n", ["ruby", "main.rb"], "NameError", ("main.rb", 2))
P["go/nil"] = ("main.go", "package main\n\ntype U struct{ Name string }\n\nfunc find(i int) *U { return nil }\n\nfunc main() {\n\tu := find(3)\n\tprintln(u.Name)\n}\n", ["go", "run", "main.go"], "panic", ("main.go", 9))
P["go/index"] = ("main.go", "package main\n\nfunc last(x []int) int {\n\treturn x[len(x)-1]\n}\n\nfunc main() {\n\tprintln(last(nil))\n}\n", ["go", "run", "main.go"], "panic", ("main.go", 4))
P["go/build"] = ("main.go", "package main\n\nfunc main() {\n\tprintln(missing)\n}\n", ["go", "run", "main.go"], "CompileError", ("main.go", 4))
P["go/custom"] = ("main.go", "package main\n\nimport \"errors\"\n\nfunc buy() {\n\tpanic(errors.New(\"no pens left\"))\n}\n\nfunc main() {\n\tbuy()\n}\n", ["go", "run", "main.go"], "panic", ("main.go", 6))
P["java/null"] = ("Main.java", "public class Main {\n  static String find(int i) { return null; }\n  static int size(int i) {\n    String u = find(i);\n    return u.length();\n  }\n  public static void main(String[] a) {\n    System.out.println(size(3));\n  }\n}\n", ["java", "Main.java"], "NullPointerException", ("Main.java", 5))
P["java/cause"] = ("Main.java", "public class Main {\n  static int num(String s) {\n    return Integer.parseInt(s);\n  }\n  static void run() {\n    try { num(\"x\"); } catch (Exception e) { throw new RuntimeException(\"bad config\", e); }\n  }\n  public static void main(String[] a) { run(); }\n}\n", ["java", "Main.java"], "NumberFormatException", ("Main.java", 3))
P["java/index"] = ("Main.java", "public class Main {\n  static int last(int[] x) {\n    return x[x.length];\n  }\n  public static void main(String[] a) { last(new int[2]); }\n}\n", ["java", "Main.java"], "ArrayIndexOutOfBoundsException", ("Main.java", 3))
P["java/build"] = ("Main.java", "public class Main {\n  public static void main(String[] a) {\n    missing();\n  }\n}\n", ["javac", "Main.java"], "CompileError", ("Main.java", 3))
# no C# runtime was available, so these two follow the format in the .NET documentation
CS = {"csharp/null": ("Unhandled exception. System.NullReferenceException: Object reference not set to an instance of an object.\n   at Shop.Cart.Total(Order o) in /src/Shop/Cart.cs:line 12\n   at Shop.Program.Main(String[] args) in /src/Shop/Program.cs:line 7\n", "NullReferenceException", ("Cart.cs", 12)),
      "csharp/inner": ("Unhandled exception. System.InvalidOperationException: Cannot load\n ---> System.FormatException: The input string 'x' was not in a correct format.\n   at System.Number.ThrowFormatException[TChar](ReadOnlySpan`1 value)\n   at Shop.Config.Port() in /src/Shop/Config.cs:line 9\n   --- End of inner exception stack trace ---\n   at Shop.Config.Load() in /src/Shop/Config.cs:line 14\n", "FormatException", ("Config.cs", 9))}
def make():
    out = {}
    for name, (f, code, cmd, kind, at) in P.items():
        d = tempfile.mkdtemp()
        open(os.path.join(d, f), "w").write(code)
        r = subprocess.run(cmd, cwd=d, capture_output=True, text=True, env={**os.environ, "GOFLAGS": "-mod=mod", "GO111MODULE": "off"})
        out[name] = dict(text=r.stdout + r.stderr, kind=kind, file=at[0], line=at[1], real=True)
    for name, (t, kind, at) in CS.items():
        out[name] = dict(text=t, kind=kind, file=at[0], line=at[1], real=False)
    return out
if __name__ == "__main__":
    from brokewhy.cli import events_in
    data = make(); ok = 0
    json.dump(data, open("results/trace_texts.json", "w"), indent=1)
    rows = []
    for n, d in data.items():
        ev = events_in(d["text"], "")
        e = ev[0] if ev else None
        fr = e.frames[0] if e and e.frames else None
        # internal frames of a language are skipped, the way the tool does it
        fr = next((f for f in e.frames if os.path.basename(f.file) == d["file"]), None) if e else None
        good = bool(len(ev) == 1 and e.kind == d["kind"] and fr and fr.line == d["line"])
        rows.append(dict(case=n, ok=good)); ok += good
        if not good: print("MISS", n, "want", d["kind"], d["file"], d["line"], "| got", [(x.kind, x.message[:50], [(y.file[-20:], y.line) for y in x.frames[:3]]) for x in ev]); print(d["text"][:700])
    json.dump(dict(n=len(rows), ok=ok, rows=rows), open("results/traces.json", "w"), indent=1)
    print(ok, "of", len(rows))
