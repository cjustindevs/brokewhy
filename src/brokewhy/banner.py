"""The name in big letters, for when brokewhy is opened without a command. A piece of the o breaks off."""
from __future__ import annotations

import os
import shutil
import sys
import time
from typing import Dict, List, Tuple

LETTERS = {
    "b": ["X..", "X..", "XXX", "X.X", "X.X", "X.X", "XXX"],
    "r": ["...", "...", "X.X", "XX.", "X..", "X..", "X.."],
    "o": ["...", "...", "XXp", "X.X", "X.X", "X.X", "XXX"],
    "k": ["X..", "X..", "X.X", "X.X", "XX.", "X.X", "X.X"],
    "e": ["...", "...", "XXX", "X.X", "XXX", "X..", "XXX"],
    "w": [".....", ".....", "X.X.X", "X.X.X", "X.X.X", "X.X.X", ".X.X."],
    "h": ["X..", "X..", "XXX", "X.X", "X.X", "X.X", "X.X"],
    "y": ["...", "...", "X.X", "X.X", "X.X", "XXX", "..X", "..X", "XX."],
}
FACE = [                                    # b body, d shade, p the piece, c the plaster, w and k the eyes and mouth, l the legs
    ".............pp...",
    "....bbbbb...pppp..",
    "..bbbbbbb....pppp.",
    ".bbccbbb.....ppp..",
    ".bccbbbbbb........",
    "bbbbbbbbbbbbbd....",
    "bbbwwwbbwwwbbd....",
    "bbbwkkbbwkkbdd....",
    "bbbwkkbbwkkbdd....",
    "bbbwwwbbwwwbdd....",
    ".bbbbbbbbbbbd.....",
    ".bbbbbkkbbbdd.....",
    "..bbbbkkbbdd......",
    "....bbbbddd.......",
    "....ll..ll........",
    "....lll.lll.......",
]
COLOR = {"b": 69, "d": 62, "p": 117, "c": 223, "w": 231, "k": 17, "l": 250, "X": 69, "s": 18}
HEIGHT = 20
SIZES = [(119, 3, True), (86, 2, True), (69, 2, False)]                 # room needed, width of a line, with the face


def picture(bold: int = 3, face: bool = True, out: int = 2) -> Dict[Tuple[int, int], str]:
    """Every point and its color. out: how far the piece of the o is from its place."""
    at: Dict[Tuple[int, int], str] = {}
    if face:
        for y, row in enumerate(FACE):
            for x, c in enumerate(row):
                if c != ".":
                    at[x, y + 1] = c
    front: Dict[Tuple[int, int], str] = {}
    left = 18 if face else 1
    for name in "brokewhy":
        rows = LETTERS[name]
        for r, row in enumerate(rows):
            for c, mark in enumerate(row):
                if mark != ".":
                    far = out if mark == "p" else 0
                    for dx in range(bold):
                        for dy in (0, 1):
                            front[left + c * bold + dx + far // 2, r * 2 + dy - far] = mark
        left += len(rows[0]) * bold + bold
    for x, y in front:
        at.setdefault((x + 1, y + 1), "s")
    at.update(front)
    return at


def lines(at: Dict[Tuple[int, int], str], color: bool = True) -> List[str]:
    """Two points fit in one character: the upper half and the lower half."""
    out = []
    for y in range(0, HEIGHT, 2):
        text, last = "", ""
        for x in range(max(p[0] for p in at) + 1):
            a, b = at.get((x, y)), at.get((x, y + 1))
            if not color:
                a, b = (None if c in ("s", "k") else c for c in (a, b))
                text += "█" if a and b else "▀" if a else "▄" if b else " "
                continue
            if a and b and COLOR[a] != COLOR[b]:
                style, mark = f"\033[0;38;5;{COLOR[a]};48;5;{COLOR[b]}m", "▀"
            elif a or b:
                style, mark = f"\033[0;38;5;{COLOR[a or b]}m", "█" if a and b else "▀" if a else "▄"
            else:
                style, mark = "\033[0m", " "
            text += (style if style != last else "") + mark
            last = style
        out.append(text.rstrip() + ("\033[0m" if color else ""))
    return out


def colors() -> bool:
    """Whether this terminal shows colors. The older Windows console has to be asked first."""
    if "NO_COLOR" in os.environ or not sys.stdout.isatty():
        return False
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        k, mode = ctypes.windll.kernel32, ctypes.c_ulong()
        h = k.GetStdHandle(-11)
        return bool(k.GetConsoleMode(h, ctypes.byref(mode)) and k.SetConsoleMode(h, mode.value | 4))
    except (AttributeError, OSError):
        return False


def show(version: str, color: bool) -> None:
    def c(code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if color else text
    try:
        "█▀▄".encode(sys.stdout.encoding or "ascii")
        room = shutil.get_terminal_size().columns
    except (UnicodeEncodeError, LookupError):
        room = 0
    size = next((s for s in SIZES if room >= s[0]), None)
    print()
    if size:
        frames = [0, 0, 0, 3, 2] if color and "CI" not in os.environ else [2]
        for i, out in enumerate(frames):                            # whole for a moment, then it breaks
            print(("\033[%dA" % (HEIGHT // 2) if i else "") + "\n".join(("\033[2K" if i else "") + l for l in lines(picture(*size[1:], out), color)), flush=True)
            if i < len(frames) - 1:
                time.sleep(.12)
    else:
        print(c("1;38;5;69", "  brokewhy"))
    print(f"  {c('1', 'v' + version)}  Find what broke. {c('38;5;117', 'Know the why.')}  {c('2', 'by @cjustindevs')}\n")
    print("  Open your project, then type one of these:\n")
    for command, what in (("brokewhy .", "see the results in the browser"), ("brokewhy scan", "see them here"), ("brokewhy run -- pytest", "run a command and explain its errors")):
        print(f"    {c('1;38;5;69', command.ljust(24))}{what}")
    print("\n" + c("2", "  brokewhy --help shows everything it can do."))
