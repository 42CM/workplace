"""Numbers that work/place adds to a note while somebody has the same note open in the editor.

A new task line gets its number after half a minute of rest (tasks_note.read). The editor still holds the text from before, and saving it would be
refused as „inzwischen geändert“ or would drop the numbers. This module remembers the last steps work/place took itself and repeats them in the
text of the editor. Changes by anybody else are not known here and stay a conflict. Nothing of this is stored, it is gone after a restart.
"""
import difflib
import re
import threading

import aufgaben

KEEP = 8                # steps per note
NUMBER = re.compile(r"🆔\s*(A-\d+)(?!\w)")
TASK = re.compile(r"\s*[-*+]\s+\[.\]\s")
_steps, _lock = {}, threading.Lock()


def remember(path, stamp, before, after, now):
    """before and after are the lines of the note, as many in both. stamp: the state the editor knows, now: the state on the disk after the step."""
    with _lock:
        L = _steps.setdefault(str(path), [])
        L.append((stamp, list(before), list(after), now))
        del L[:-KEEP]


def _repeat(before, after, lines):
    out = list(lines)
    for op, a, b, x, y in difflib.SequenceMatcher(None, before, lines, False).get_opcodes():
        if op == "equal":
            out[x:y] = after[a:b]
        elif op == "replace":           # the line was edited meanwhile: it keeps its new wording and gets the number
            free = [j for j in range(x, y) if TASK.match(lines[j]) and not NUMBER.search(lines[j])]
            for i in range(a, b):
                m = NUMBER.search(after[i])
                if not m or NUMBER.search(before[i]) or not free:
                    continue
                near = {j: difflib.SequenceMatcher(None, before[i], lines[j], False).ratio() for j in free}
                j = max(near, key=near.get)
                if near[j] >= 0.5:
                    out[j] = aufgaben._add_tid(lines[j], m.group(1))
                    free.remove(j)
    return out


def carry(path, stamp, now, lines):
    """The lines of the editor with all steps since stamp. None when somebody else changed the note."""
    if abs(stamp - now) <= 0.01:
        return list(lines)
    with _lock:
        L = list(_steps.get(str(path), ()))
    for was, before, after, then in L:
        if abs(was - stamp) <= 0.01:
            lines, stamp = _repeat(before, after, lines), then
    return lines if abs(stamp - now) <= 0.01 else None
