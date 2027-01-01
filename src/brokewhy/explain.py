"""Say what an error means in plain words. Fixed rules, no language model."""
from __future__ import annotations

import re

from .traces import Event

RULES = [
    (r"Call to a member function (\w+)\(\) on (null|\w+)", "The code calls {0}() on something that is {1}. The value before the arrow was empty.", "Check where the value comes from, or test it before using it."),
    (r"(?:Attempt to read property|Undefined property)[^\w$]*([\w$:\\]+)", "The code reads {0}, but the object does not have it or is empty.", "Check the spelling, or test that the object exists."),
    (r"'NoneType' object (?:has no attribute '(\w+)'|is not (\w+))", "A value is None where the code expects an object.", "Find the function that returned None."),
    (r"(?:Cannot read propert(?:y|ies) (?:of (?:undefined|null))?.*?'?(\w+)?'?\)?$)|(?:undefined is not an object)", "The code reads a property from a value that is undefined or null.", "Check where the value is set, or use ?. when it may be empty."),
    (r"undefined method [`'](\w+[?!]?)' for nil", "The code calls {0} on nil.", "Find why the value is nil before this line."),
    (r"Cannot invoke \"?(.+?)\"? because \"?(.+?)\"? is null", "{1} is null, so Java cannot call the method.", "Find why it is null, or test it first."),
    (r"invalid memory address or nil pointer", "The code uses a pointer that is nil.", "Check the error value and the pointer before using it."),
    (r"Object reference not set", "The code uses an object that is null.", "Find which value on this line is null."),
    (r"(?:Call to undefined (?:method|function)|undefined method|has no attribute|is not a function|does not exist\.?$|cannot find symbol|undefined: )", "The code uses a name that does not exist at this place.", "Check if it was renamed or removed."),
    (r"(?:No module named|Cannot find module|cannot import name|Class \S+ (?:not found|does not exist)|uninitialized constant|cannot load such file)", "The code loads a file, class or package that cannot be found.", "Check the name and the path, or install the package."),
    (r"is not defined|undefined local variable|Undefined variable", "The code uses a variable that was never set.", "Check the spelling and where it should be set."),
    (r"Undefined (?:array key|index|offset)|^KeyError|key not found|index out of (?:range|bounds)|out of bounds|list index", "The code asks for an item that is not in the list or dictionary.", "Check the key or the size first."),
    (r"Unknown column|no such column|Base table or view not found|no such table|has no column", "The database does not have the table or column that the code uses.", "Check the migrations, and whether they were run."),
    (r"Duplicate entry|UNIQUE constraint", "The value is already saved, and the database does not allow a second one.", "Validate it before saving."),
    (r"Connection refused|ECONNREFUSED|could not connect", "The program could not reach a server.", "Check that the server is running and the address is right."),
    (r"Too few arguments|missing \d+ required|takes \d+ positional|wrong number of arguments|not enough arguments|too many arguments", "The function is called with the wrong number of values.", "Compare the call with the function definition."),
    (r"[Ss]yntax|unexpected (?:token|end|identifier)|Unexpected|unterminated|IndentationError", "The file is not valid code, so nothing in it can run.", "Look at this line and the one before it."),
    (r"division by zero|DivisionByZero|/ by zero|divide by zero|divided by 0", "A number is divided by zero.", "Handle the empty case first."),
    (r"Maximum call stack|recursion|StackOverflow|stack level too deep", "A function keeps calling itself.", "Check the condition that should stop it."),
    (r"Permission denied|EACCES", "The program is not allowed to open the file.", "Check the folder permissions."),
    (r"No such file|ENOENT|Failed to open stream", "The program opens a file that is not there.", "Check the path and the working folder."),
]


def explain(ev: Event):
    text = f"{ev.kind}: {ev.message}"
    for rx, what, todo in RULES:
        m = re.search(rx, text) or re.search(rx, ev.message)
        if m:
            g = [x or "a value" for x in (m.groups() or ())] + ["a value"] * 2
            return what.format(*g), todo
    return "", ""
