"""Small projects with a written history. Each step is (message, [(file, old, new), ...]).
An old text of "" creates the file, and a new text of None deletes the line. Nobody writes down the
right answer: run_history.py runs the project at every commit and sees where it stops working."""
RUN = {"py": ["python3", "main.py"], "js": ["node", "main.js"], "php": ["php", "main.php"], "rb": ["ruby", "main.rb"],
       "ts": ["node", "--experimental-strip-types", "main.ts"], "go": ["go", "run", "."], "java": ["sh", "-c", "javac -d /tmp/wb_java *.java && java -cp /tmp/wb_java Main"]}
DEV, TEST = [], []
def case(box, name, lang, *steps): box.append((name, lang, steps))

# ---------- development cases: used while writing the ranking ----------
case(DEV, "guard removed", "py",
 ("Add student lookup", [("main.py", "", "import students\n\ndef show(i):\n    s = students.find(i)\n    if s is None:\n        return 'No record'\n    return s['name'].upper()\n\nprint(show(1))\nprint(show(9))\n"), ("students.py", "", "DATA = {1: {'name': 'Ana'}}\n\ndef find(i):\n    return DATA.get(i)\n")]),
 ("Add a count", [("students.py", "def find", "def count():\n    return len(DATA)\n\ndef find")]),
 ("Simplify show", [("main.py", "    if s is None:\n        return 'No record'\n", "")]),
 ("Use title case for names", [("main.py", "s['name'].upper()", "s['name'].title()")]),
 ("Add another student", [("students.py", "{'name': 'Ana'}}", "{'name': 'Ana'}, 2: {'name': 'Ben'}}")]))
case(DEV, "helper returns None", "py",
 ("First version", [("main.py", "", "from prices import price\n\ndef total(items):\n    t = 0\n    for i in items:\n        p = price(i)\n        t += p * 2\n    return t\n\nprint(total(['pen', 'cap']))\n"), ("prices.py", "", "P = {'pen': 10}\n\ndef price(name):\n    if name in P:\n        return P[name]\n    return 0\n")]),
 ("Count two of each", [("main.py", "p * 2", "p * 3")]),
 ("Clean up price lookup", [("prices.py", "    if name in P:\n        return P[name]\n    return 0\n", "    if name in P:\n        return P[name]\n")]),
 ("Rename total variable", [("main.py", "    t = 0\n", "    t = 0  # pesos\n")]))
case(DEV, "method renamed elsewhere", "py",
 ("Add cart", [("main.py", "", "from cart import Cart\n\ndef checkout():\n    c = Cart()\n    c.add(5)\n    return c.total()\n\nprint(checkout())\n"), ("cart.py", "", "class Cart:\n    def __init__(self):\n        self.items = []\n    def add(self, n):\n        self.items.append(n)\n    def total(self):\n        return sum(self.items)\n")]),
 ("Use clearer names in cart", [("cart.py", "def total(self)", "def grand_total(self)")]),
 ("Add two items", [("main.py", "    c.add(5)\n", "    c.add(5)\n    c.add(6)\n")]))
case(DEV, "key renamed in producer", "py",
 ("Add report", [("main.py", "", "from data import rows\n\ndef report():\n    out = []\n    for r in rows():\n        out.append(r['grade'])\n    return out\n\nprint(report())\n"), ("data.py", "", "def rows():\n    return [{'name': 'Ana', 'grade': 90}]\n")]),
 ("Add second row", [("data.py", "'grade': 90}]", "'grade': 90}, {'name': 'Ben', 'grade': 85}]")]),
 ("Match the registrar names", [("data.py", "'grade': 90}", "'final_grade': 90}"), ("data.py", "'grade': 85}", "'final_grade': 85}")]),
 ("Sort the report", [("main.py", "    return out\n", "    return sorted(out)\n")]))
case(DEV, "config value removed", "py",
 ("Read settings", [("main.py", "", "import json\n\ndef port():\n    c = json.load(open('config.json'))\n    return c['port'] + 1\n\nprint(port())\n"), ("config.json", "", "{\n  \"host\": \"localhost\",\n  \"port\": 8000\n}\n")]),
 ("Remove unused settings", [("config.json", "\"localhost\",\n  \"port\": 8000\n", "\"localhost\"\n")]),
 ("Return the next port", [("main.py", "['port'] + 1", "['port'] + 2")]))
case(DEV, "wrong line written", "py",
 ("Average", [("main.py", "", "def avg(x):\n    if not x:\n        return 0\n    return sum(x) / len(x)\n\ndef show():\n    return avg([1, 2])\n\nprint(show())\n")]),
 ("Show average of passed only", [("main.py", "avg([1, 2])", "avg([g for g in (1, 2) if g > 5]) + avg(None) + len(None)")]),
 ("Add docs", [("main.py", "def avg(x):\n", "def avg(x):\n    \"\"\"Average grade.\"\"\"\n")]))
case(DEV, "reformat after the bug", "py",
 ("Add lookup", [("main.py", "", "D = {'a': 1}\n\ndef get(k):\n    return D.get(k, 0) + 1\n\nprint(get('b'))\n")]),
 ("Read keys directly", [("main.py", "D.get(k, 0) + 1", "D[k] + 1")]),
 ("Reformat", [("main.py", "    return D[k] + 1\n", "    return (\n        D[k] + 1\n    )\n")]))
case(DEV, "new argument needed", "py",
 ("Add greeting", [("main.py", "", "from lib import greet\n\ndef run():\n    return greet('Ana')\n\nprint(run())\n"), ("lib.py", "", "def greet(name):\n    return 'Hi ' + name\n")]),
 ("Support languages", [("lib.py", "def greet(name):\n    return 'Hi ' + name", "def greet(name, lang):\n    return {'en': 'Hi ', 'fil': 'Kumusta '}[lang] + name")]),
 ("Greet Ben", [("main.py", "greet('Ana')", "greet('Ben')")]))
case(DEV, "optional chaining removed", "js",
 ("Profile page", [("main.js", "", "const { user } = require('./user');\nfunction city(id) {\n  const u = user(id);\n  return u.address?.city ?? 'none';\n}\nconsole.log(city(1), city(2));\n"), ("user.js", "", "const U = { 1: { address: { city: 'Calapan' } }, 2: {} };\nexports.user = (id) => U[id];\n")]),
 ("Simplify city", [("main.js", "u.address?.city ?? 'none'", "u.address.city")]),
 ("Add user 3", [("user.js", "2: {} }", "2: {}, 3: {} }")]),
 ("Use upper case", [("main.js", "u.address.city;", "u.address.city.toUpperCase();")]))
case(DEV, "export renamed", "js",
 ("Cart", [("main.js", "", "const cart = require('./cart');\nfunction run() {\n  return cart.sum([1, 2]);\n}\nconsole.log(run());\n"), ("cart.js", "", "function sum(a) {\n  return a.reduce((x, y) => x + y, 0);\n}\nmodule.exports = { sum };\n")]),
 ("Better names", [("cart.js", "function sum(a)", "function addAll(a)"), ("cart.js", "{ sum }", "{ addAll }")]),
 ("Add a third item", [("main.js", "[1, 2]", "[1, 2, 3]")]))
case(DEV, "api shape changed", "js",
 ("List", [("main.js", "", "const { load } = require('./api');\nasync function list() {\n  const r = await load();\n  return r.items.map((i) => i.name);\n}\nlist().then((x) => console.log(x));\n"), ("api.js", "", "async function load() {\n  return { items: [{ name: 'pen' }] };\n}\nmodule.exports = { load };\n")]),
 ("Return pages from the api", [("api.js", "{ items: [{ name: 'pen' }] }", "{ data: { items: [{ name: 'pen' }] } }")]),
 ("Print names in upper case", [("main.js", "i.name)", "i.name.toUpperCase())")]))
case(DEV, "guard merged into other edit", "js",
 ("Discount", [("main.js", "", "function pay(order) {\n  let c = order.coupon;\n  if (!c) {\n    c = { off: 0 };\n  }\n  const t = order.total - c.off;\n  return t;\n}\nconsole.log(pay({ total: 10 }));\n")]),
 ("Add tax and tidy the function", [("main.js", "  let c = order.coupon;\n  if (!c) {\n    c = { off: 0 };\n  }\n  const t = order.total - c.off;\n", "  const c = order.coupon;\n  const t = (order.total - c.off) * 1.12;\n")]),
 ("Round the total", [("main.js", "return t;", "return Math.round(t);")]))

# ---------- test cases: written after the ranking was frozen ----------
case(TEST, "null check removed", "php",
 ("Add session page", [("main.php", "", "<?php\nrequire 'repo.php';\nfunction helperName(int $id) {\n    $s = findSession($id);\n    if (! $s || ! $s->helper) {\n        return 'Unassigned';\n    }\n    return $s->helper->name();\n}\necho helperName(1), helperName(2);\n"), ("repo.php", "", "<?php\nclass Helper { public function name() { return 'Lea'; } }\nclass Session { public $helper; }\nfunction findSession(int $id) {\n    $s = new Session();\n    if ($id === 1) { $s->helper = new Helper(); }\n    return $s;\n}\n")]),
 ("Refactor matching", [("main.php", "    if (! $s || ! $s->helper) {\n        return 'Unassigned';\n    }\n", "")]),
 ("Show helper in capitals", [("main.php", "->name();\n}", "->name() . ' ';\n}")]),
 ("Add session 3", [("repo.php", "$id === 1", "$id === 1 || $id === 3")]))
case(TEST, "controller method renamed", "php",
 ("Add report export", [("main.php", "", "<?php\nrequire 'Report.php';\nfunction export() {\n    $r = new Report();\n    return $r->export('pdf');\n}\necho export();\n"), ("Report.php", "", "<?php\nclass Report {\n    public function export($type) {\n        return 'report.' . $type;\n    }\n}\n")]),
 ("Rename report methods", [("Report.php", "function export($type)", "function download($type)")]),
 ("Export as csv", [("main.php", "'pdf'", "'csv'")]))
case(TEST, "array key renamed", "php",
 ("Add dashboard", [("main.php", "", "<?php\nset_error_handler(function ($n, $m, $f, $l) { throw new ErrorException($m, 0, $n, $f, $l); });\nrequire 'stats.php';\nfunction show() {\n    $s = stats();\n    return 'Total ' . $s['total'];\n}\necho show();\n"), ("stats.php", "", "<?php\nfunction stats() {\n    return [\n        'total' => 4,\n        'done' => 1,\n    ];\n}\n")]),
 ("Use the names from the design", [("stats.php", "'total' => 4", "'total_sessions' => 4")]),
 ("Count two done", [("stats.php", "'done' => 1", "'done' => 2")]))
case(TEST, "extra argument", "php",
 ("Add notices", [("main.php", "", "<?php\nrequire 'notify.php';\nfunction run() {\n    return notify('Ana');\n}\necho run();\n"), ("notify.php", "", "<?php\nfunction notify($name) {\n    return 'Hi ' . $name;\n}\n")]),
 ("Let notices have a channel", [("notify.php", "notify($name)", "notify($name, $channel)"), ("notify.php", "'Hi ' . $name", "$channel . ': Hi ' . $name")]),
 ("Notify Ben", [("main.php", "notify('Ana')", "notify('Ben')")]))
case(TEST, "missing include", "php",
 ("Split helpers", [("main.php", "", "<?php\nrequire_once 'format.php';\nfunction page() {\n    $n = 5;\n    return money($n);\n}\necho page();\n"), ("format.php", "", "<?php\nfunction money($n) { return 'P' . number_format($n, 2); }\n")]),
 ("Remove unused lines", [("main.php", "require_once 'format.php';\n", "")]),
 ("Show a bigger amount", [("main.php", "$n = 5;", "$n = 500;")]))
case(TEST, "default removed then reformatted", "php",
 ("Read filters", [("main.php", "", "<?php\nset_error_handler(function ($n, $m, $f, $l) { throw new ErrorException($m, 0, $n, $f, $l); });\nfunction filter(array $q) {\n    $page = $q['page'] ?? 1;\n    return $page * 10;\n}\necho filter([]);\n")]),
 ("Clean the filter", [("main.php", "$q['page'] ?? 1", "$q['page']")]),
 ("Run the formatter", [("main.php", "    $page = $q['page'];\n", "    $page   =   $q[ 'page' ];\n")]),
 ("Show twenty rows", [("main.php", "* 10", "* 20")]))
case(TEST, "nil guard removed", "rb",
 ("Add orders", [("main.rb", "", "require_relative 'orders'\ndef label(id)\n  o = Orders.find(id)\n  return 'none' if o.nil?\n  o.fetch(:name).upcase\nend\nputs label(1), label(5)\n"), ("orders.rb", "", "module Orders\n  ALL = { 1 => { name: 'pen' } }\n  def self.find(id)\n    ALL[id]\n  end\nend\n")]),
 ("Shorten label", [("main.rb", "  return 'none' if o.nil?\n", "")]),
 ("Use capitals only at the start", [("main.rb", ".upcase", ".capitalize")]))
case(TEST, "method removed in cleanup", "rb",
 ("Add money helper", [("main.rb", "", "require_relative 'money'\ndef bill\n  m = Money.new(5)\n  m.to_pesos\nend\nputs bill\n"), ("money.rb", "", "class Money\n  def initialize(n)\n    @n = n\n  end\n  def to_pesos\n    \"P#{@n}\"\n  end\n  def zero?\n    @n == 0\n  end\nend\n")]),
 ("Remove dead code", [("money.rb", "  def to_pesos\n    \"P#{@n}\"\n  end\n", "")]),
 ("Bill for six", [("main.rb", "Money.new(5)", "Money.new(6)")]))
case(TEST, "helper returns nil", "rb",
 ("Add rates", [("main.rb", "", "require_relative 'rates'\ndef cost(kind)\n  r = rate(kind)\n  r * 2\nend\nputs cost('air')\n"), ("rates.rb", "", "def rate(kind)\n  case kind\n  when 'sea' then 3\n  else 5\n  end\nend\n")]),
 ("List the rates we support", [("rates.rb", "  else 5\n", "")]),
 ("Charge three units", [("main.rb", "r * 2", "r * 3")]))
case(TEST, "wrong constant", "rb",
 ("Add limits", [("main.rb", "", "LIMIT = 5\ndef left(n)\n  LIMIT - n\nend\nputs left(2)\n")]),
 ("Move limit to settings", [("main.rb", "  LIMIT - n\n", "  Settings::LIMIT - n\n")]),
 ("Ask for three", [("main.rb", "left(2)", "left(3)")]))
case(TEST, "fewer arguments", "rb",
 ("Add tax", [("main.rb", "", "require_relative 'tax'\ndef total\n  with_tax(100, 0.12)\nend\nputs total\n"), ("tax.rb", "", "def with_tax(amount, rate)\n  amount * (1 + rate)\nend\n")]),
 ("Use one rate for everyone", [("tax.rb", "with_tax(amount, rate)\n  amount * (1 + rate)", "with_tax(amount)\n  amount * 1.12")]),
 ("Bill 200", [("main.rb", "100, 0.12", "200, 0.12")]))
case(TEST, "nil pointer from finder", "go",
 ("Add accounts", [("main.go", "", "package main\n\nimport \"fmt\"\n\nfunc show(id int) string {\n\ta := find(id)\n\treturn a.Name\n}\n\nfunc main() {\n\tfmt.Println(show(1), show(2))\n}\n"), ("find.go", "", "package main\n\ntype Account struct{ Name string }\n\nvar all = map[int]*Account{1: {\"Ana\"}}\n\nfunc find(id int) *Account {\n\tif a, ok := all[id]; ok {\n\t\treturn a\n\t}\n\treturn &Account{}\n}\n")]),
 ("Simplify find", [("find.go", "\tif a, ok := all[id]; ok {\n\t\treturn a\n\t}\n\treturn &Account{}\n", "\treturn all[id]\n")]),
 ("Show a label", [("main.go", "return a.Name", "return \"Name: \" + a.Name")]))
case(TEST, "length check removed", "go",
 ("Add last", [("main.go", "", "package main\n\nimport \"fmt\"\n\nfunc last(x []int) int {\n\tif len(x) == 0 {\n\t\treturn 0\n\t}\n\treturn x[len(x)-1]\n}\n\nfunc main() {\n\tfmt.Println(last(nil))\n}\n")]),
 ("Tidy last", [("main.go", "\tif len(x) == 0 {\n\t\treturn 0\n\t}\n", "")]),
 ("Double the result", [("main.go", "return x[len(x)-1]", "return x[len(x)-1] * 2")]))
case(TEST, "function renamed", "go",
 ("Add area", [("main.go", "", "package main\n\nimport \"fmt\"\n\nfunc main() {\n\tfmt.Println(area(2, 3))\n}\n"), ("shape.go", "", "package main\n\nfunc area(a, b int) int {\n\treturn a * b\n}\n")]),
 ("Say what the function returns", [("shape.go", "func area(", "func areaOf(")]),
 ("Use a bigger shape", [("main.go", "2, 3", "4, 3")]))
case(TEST, "map not created", "go",
 ("Count words", [("main.go", "", "package main\n\nimport \"fmt\"\n\nfunc count(w []string) map[string]int {\n\tm := map[string]int{}\n\tfor _, x := range w {\n\t\tm[x]++\n\t}\n\treturn m\n}\n\nfunc main() {\n\tfmt.Println(count([]string{\"a\", \"b\"}))\n}\n")]),
 ("Declare variables the same way everywhere", [("main.go", "\tm := map[string]int{}\n", "\tvar m map[string]int\n")]),
 ("Count one more word", [("main.go", "\"b\"}", "\"b\", \"c\"}")]))
case(TEST, "null from map", "java",
 ("Add prices", [("Main.java", "", "public class Main {\n  static int cost(String n) {\n    Integer p = Prices.of(n);\n    return p * 2;\n  }\n  public static void main(String[] a) {\n    System.out.println(cost(\"pen\") + cost(\"cap\"));\n  }\n}\n"), ("Prices.java", "", "import java.util.*;\n\npublic class Prices {\n  static Map<String, Integer> all = Map.of(\"pen\", 10);\n  static Integer of(String n) {\n    return all.getOrDefault(n, 0);\n  }\n}\n")]),
 ("Shorten the lookup", [("Prices.java", "all.getOrDefault(n, 0)", "all.get(n)")]),
 ("Buy three", [("Main.java", "p * 2", "p * 3")]))
case(TEST, "null check removed", "java",
 ("Add names", [("Main.java", "", "public class Main {\n  static String find(int i) { return i == 1 ? \"Ana\" : null; }\n  static int size(int i) {\n    String s = find(i);\n    if (s == null) {\n      return 0;\n    }\n    return s.length();\n  }\n  public static void main(String[] a) {\n    System.out.println(size(1) + size(2));\n  }\n}\n")]),
 ("Clean up size", [("Main.java", "    if (s == null) {\n      return 0;\n    }\n", "")]),
 ("Trim names", [("Main.java", "s.length()", "s.trim().length()")]))
case(TEST, "method renamed", "java",
 ("Add shape", [("Main.java", "", "public class Main {\n  public static void main(String[] a) {\n    System.out.println(new Shape().area(2));\n  }\n}\n"), ("Shape.java", "", "public class Shape {\n  public int area(int n) {\n    return n * n;\n  }\n}\n")]),
 ("Follow the naming rules", [("Shape.java", "int area(", "int getArea(")]),
 ("Use a bigger shape", [("Main.java", "area(2)", "area(4)")]))
case(TEST, "bad index written", "java",
 ("Add last", [("Main.java", "", "public class Main {\n  static int last(int[] x) {\n    return x[x.length - 1];\n  }\n  public static void main(String[] a) {\n    System.out.println(last(new int[]{1, 2}));\n  }\n}\n")]),
 ("Use the size of the list", [("Main.java", "x[x.length - 1]", "x[x.length]")]),
 ("Add a number", [("Main.java", "{1, 2}", "{1, 2, 3}")]))
case(TEST, "optional field removed", "ts",
 ("Add profile", [("main.ts", "", "import { find } from './store.ts';\nfunction city(id: number): string {\n  const u = find(id);\n  return u.address.city;\n}\nconsole.log(city(1), city(2));\n"), ("store.ts", "", "const blank = { address: { city: 'none' } };\nconst all: any = { 1: { address: { city: 'Calapan' } }, 2: {} };\nexport function find(id: number): any {\n  return { ...blank, ...all[id] };\n}\n")]),
 ("Return the stored record", [("store.ts", "{ ...blank, ...all[id] }", "all[id]")]),
 ("Show city in capitals", [("main.ts", "u.address.city;", "u.address.city.toUpperCase();")]))
case(TEST, "guard removed", "ts",
 ("Add search", [("main.ts", "", "type Row = { name?: string };\nfunction match(r: Row, q: string): boolean {\n  if (!r.name) return false;\n  return r.name.includes(q);\n}\nconsole.log([{ name: 'pen' }, {}].filter((r) => match(r, 'p')));\n")]),
 ("Make search shorter", [("main.ts", "  if (!r.name) return false;\n", "")]),
 ("Ignore capitals", [("main.ts", "r.name.includes(q)", "r.name.toLowerCase().includes(q)")]))
case(TEST, "event renamed", "ts",
 ("Add bus", [("main.ts", "", "import { bus } from './bus.ts';\nfunction start() {\n  bus.emit('ready');\n  return 'ok';\n}\nconsole.log(start());\n"), ("bus.ts", "", "export const bus = {\n  emit(n: string) {\n    console.log(n);\n  },\n};\n")]),
 ("Use the word publish", [("bus.ts", "  emit(n", "  publish(n")]),
 ("Return a longer word", [("main.ts", "'ok'", "'started'")]))
case(TEST, "number became text", "js",
 ("Add price tag", [("main.js", "", "const { price } = require('./price');\nfunction tag(n) {\n  const p = price(n);\n  return p.toFixed(2);\n}\nconsole.log(tag('pen'));\n"), ("price.js", "", "const P = { pen: 10 };\nfunction price(n) {\n  return P[n];\n}\nmodule.exports = { price };\n")]),
 ("Show the currency", [("price.js", "return P[n];", "return 'P' + P[n];")]),
 ("Show three decimals", [("main.js", "toFixed(2)", "toFixed(3)")]))
case(TEST, "await removed", "js",
 ("Load rows", [("main.js", "", "async function rows() {\n  return [3, 4];\n}\nasync function first() {\n  const r = await rows();\n  return r.map((x) => x + 1);\n}\nfirst().then((x) => console.log(x));\n")]),
 ("Remove extra words", [("main.js", "const r = await rows();", "const r = rows();")]),
 ("Add two to each", [("main.js", "x + 1", "x + 2")]))
case(TEST, "data file changed", "js",
 ("Read menu", [("main.js", "", "const menu = require('./menu.json');\nfunction names() {\n  return menu.dishes.map((d) => d.name);\n}\nconsole.log(names());\n"), ("menu.json", "", "{\n  \"dishes\": [{ \"name\": \"adobo\" }]\n}\n")]),
 ("Translate the menu file", [("menu.json", "\"dishes\"", "\"ulam\"")]),
 ("Print lengths", [("main.js", "d.name)", "d.name.length)")]))
case(TEST, "circular call", "py",
 ("Add tree size", [("main.py", "", "def size(n):\n    if n == 0:\n        return 0\n    return 1 + size(n - 1)\n\nprint(size(3))\n")]),
 ("Simplify the tree", [("main.py", "    if n == 0:\n        return 0\n", "")]),
 ("Count from four", [("main.py", "size(3)", "size(4)")]))
case(TEST, "type changed in settings", "py",
 ("Add limits", [("main.py", "", "import settings\n\ndef left(n):\n    limit = settings.LIMIT\n    return limit - n\n\nprint(left(2))\n"), ("settings.py", "", "NAME = 'shop'\nLIMIT = 5\n")]),
 ("Read limits from the environment", [("settings.py", "LIMIT = 5", "import os\nLIMIT = os.environ.get('SHOP_LIMIT', '5')")]),
 ("Ask for three", [("main.py", "left(2)", "left(3)")]))
case(TEST, "decorator loses result", "py",
 ("Add timing", [("main.py", "", "from tools import timed\n\n@timed\ndef load():\n    return [1, 2]\n\ndef run():\n    rows = load()\n    return len(rows)\n\nprint(run())\n"), ("tools.py", "", "def timed(f):\n    def inner(*a):\n        out = f(*a)\n        return out\n    return inner\n")]),
 ("Simplify timing", [("tools.py", "        out = f(*a)\n        return out\n", "        f(*a)\n")]),
 ("Load three rows", [("main.py", "[1, 2]", "[1, 2, 3]")]))
case(TEST, "merge of two lists", "py",
 ("Add roster", [("main.py", "", "def roster(a, b):\n    b = b or []\n    return a + b\n\ndef run():\n    return roster(['Ana'], None)\n\nprint(run())\n")]),
 ("Remove a line that does nothing", [("main.py", "    b = b or []\n", "")]),
 ("Add Ben", [("main.py", "['Ana']", "['Ana', 'Ben']")]))
