"""A small local memory of the user's recent tasks and stated preferences.

Python port of the macOS app's MemoryStore (app/Sources/FreefallCore/Memory.swift),
same file and format: ~/.freefall/memory.json. It leaves the computer only inside
the planner prompt, fenced as untrusted data (server.session.memory_hint).
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

MAX_TASKS = 12
MAX_PREFERENCES = 12
MAX_ENTRY_CHARS = 200
MAX_CONTEXT_CHARS = 1500

_PREFIX_REMEMBER = ("remember that ", "remember: ", "remember ")
_PREFIX_STATED = ("i prefer ", "i always ", "i never ", "i like ", "i use ", "call me ", "always ", "never ", "my name is ")
_SECRET_WORDS = ("password", "passcode", "api key", "secret", "token")


def empty() -> dict:
    return {"version": 1, "tasks": [], "preferences": []}


def load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {**empty(), **{k: data[k] for k in ("tasks", "preferences") if isinstance(data.get(k), list)}}
    except (OSError, ValueError):
        return empty()


def save(path: Path, contents: dict) -> None:
    # ponytail: no 0600/0700 checks as on macOS; Windows profile folders are already per-user
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(".memory.json.tmp")
    tmp.write_text(json.dumps(contents, indent=2, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def looks_secret(word: str) -> bool:
    core = word.strip(".,;:!?\"'()[]{}")
    return (
        len(core) >= 20
        and bool(re.fullmatch(r"[\w\-./+=]+", core))
        and any(c.isdigit() for c in core)
        and any(c.isalpha() for c in core)
    )


def clean(text: str) -> str | None:
    """One line, capped, with anything that looks like a key or password dropped."""
    if any(w in text.lower() for w in _SECRET_WORDS):
        return None
    t = " ".join(w for w in text.split() if not looks_secret(w))
    return t[:MAX_ENTRY_CHARS] or None


def stated_preference(text: str) -> str | None:
    """'Remember that I use Arc', 'I prefer dark mode', 'always reply in French'."""
    t = text.strip().rstrip(".")
    lower = t.lower()
    for p in _PREFIX_REMEMBER:
        if lower.startswith(p):
            return t[len(p):]
    return t if lower.startswith(_PREFIX_STATED) else None


def _put(entries: list, text: str, cap: int, now: str) -> list:
    entries = [e for e in entries if str(e.get("text", "")).lower() != text.lower()]
    return [{"text": text, "at": now}, *entries][:cap]


def record(contents: dict, task: str, now: datetime | None = None) -> dict:
    """Record a task the user asked for, plus the preference it states, if any."""
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    if t := clean(task):
        contents["tasks"] = _put(contents["tasks"], t, MAX_TASKS, stamp)
    if (p := stated_preference(task)) and (p := clean(p)):
        contents["preferences"] = _put(contents["preferences"], p, MAX_PREFERENCES, stamp)
    return contents


def context(contents: dict) -> str:
    """The short context the planner gets ('' when empty)."""
    lines = []
    if contents["preferences"]:
        lines.append("Stated preferences: " + " | ".join(e["text"] for e in contents["preferences"]))
    if contents["tasks"]:
        lines.append("Recent tasks (newest first): " + " | ".join(e["text"] for e in contents["tasks"]))
    return "\n".join(lines)[:MAX_CONTEXT_CHARS]
