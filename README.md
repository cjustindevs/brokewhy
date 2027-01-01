<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/logo-mascot-dark.svg">
    <img src="docs/brand/logo-mascot-light.svg" alt="brokewhy" width="440">
  </picture>
</h1>

<p align="center"><b>Find the broken file, and the commit behind the error.</b></p>

<p align="center"><img src="docs/page.png" width="720" alt="The brokewhy page: three files that need fixing, with the failing line and the commit where each problem began"></p>

An error message tells you where your program stopped. It does not tell you what changed. `brokewhy` reads your logs, finds the project file that needs attention, and looks through your Git history for the commit that most likely started the problem.

```
1. FIX NOW  app/Http/Controllers/SessionController.php:13
   error    Error: Call to a member function label() on null
   meaning  The code calls label() on something that is null. The value before the arrow was empty.
   seen     14 times, first 2026-12-29 11:02, last 2026-12-30 19:12
   origin   393801a  2026-12-28  "Refactor matching"
   because  it removed a check that was there before
   next     Check where the value comes from, or test it before using it.
```

`git blame` would name the next day's commit, which only changed letters to capitals. The real cause was a deleted `if`, and a deleted line has no blame.

## Install

**With Python 3.10 or newer**

```
pip install git+https://github.com/cjustindevs/brokewhy
```

**Windows, without Python:** download `brokewhy-setup.exe` from [Releases](https://github.com/cjustindevs/brokewhy/releases). It works in Command Prompt, PowerShell and the VS Code terminal. Windows may warn about an unknown publisher, because the file is not signed.

## Use

| Command | What it does |
| --- | --- |
| `brokewhy .` | Scan this folder and open the results in the browser |
| `brokewhy scan` | Scan and print the results |
| `brokewhy scan --log server.log` | Read a log copied from a server |
| `brokewhy run -- pytest` | Run a command and explain the errors it prints |
| `brokewhy scan --format json` | Results for another program (also `sarif`) |

In VS Code, hold Ctrl and click a place such as `SessionController.php:13` to open that line.

## What it reads

| Errors and stack traces | File checks, without running your code |
| --- | --- |
| PHP and Laravel, Python, JavaScript, TypeScript, Java, C#, Ruby, Go | Syntax errors, missing imports, Laravel routes and views that point to nothing |

## How well it works

Every answer key was made by running the code, not by hand.

| Test | brokewhy, first answer | In its top 3 | git blame |
| --- | --- | --- | --- |
| 29 small projects it had never seen (v0.1.0) | 17 | 24 | 4 |
| 16 real bugs, mostly failed tests (v0.2.0) | 2 | 5 | 0 |
| 82 bugs planted in the real history of 21 open-source projects (v0.3.0) | 53 | 70 | 14 |

It is good at errors raised inside your code, and weak when the only clue is a failed test. Treat the commit as a strong hint, not as proof. When it says `maybe`, check the second commit too.

On 14 large public projects the file checks found 15 real mistakes, with 2 false alarms.

## Privacy

Everything runs on your computer. A scan never runs your project or changes its files. Emails, passwords, tokens and long numbers are hidden in the output.

## Try the demo

```
python examples/make_demo.py demo
cd demo
brokewhy .
```

It builds a small project that really fails (needs Git and PHP).

## More

- [Documentation (PDF)](docs/brokewhy-documentation.pdf): how the ranking works, the full evaluation and its limits
- Sister project: [leakwhy](https://github.com/cjustindevs/leakwhy), which finds personal data leaks and the reason they were added

Made by [Carl Justin Lumanglas](https://github.com/cjustindevs). MIT License.
