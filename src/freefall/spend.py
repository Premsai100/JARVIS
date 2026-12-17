"""What the AI cost today: one small ledger (spend.json in the data folder) shared by every lane.

Prices are list prices per million tokens; cached-token discounts and unknown models count as
list price / zero, so the figure is an estimate (good enough for "how much today?" and a daily cap).
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

# (input, output) US$ per million tokens
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-opus-5": (5.0, 25.0),
    "claude-haiku-4-5": (1.0, 5.0),
}


def price(model: str | None, input_tokens: int | None, output_tokens: int | None) -> float:
    """US$ for one call; 0.0 for a model not in the table."""
    name = (model or "").split(":")[-1]
    p_in, p_out = PRICES.get(name, (0.0, 0.0))
    return ((input_tokens or 0) * p_in + (output_tokens or 0) * p_out) / 1e6


def _path(data_dir) -> Path:
    return Path(data_dir) / "spend.json"


def today(data_dir) -> float:
    try:
        return float(json.loads(_path(data_dir).read_text(encoding="utf-8")).get(time.strftime("%Y-%m-%d"), 0.0))
    except (OSError, ValueError, AttributeError):
        return 0.0


def add(data_dir, usd: float) -> float:
    """Add to today's total (keeps the last 60 days); returns the new total."""
    if usd <= 0:
        return today(data_dir)
    path = _path(data_dir)
    try:
        book = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(book, dict):
            book = {}
    except (OSError, ValueError):
        book = {}
    day = time.strftime("%Y-%m-%d")
    book[day] = round(float(book.get(day, 0.0)) + usd, 6)
    book = dict(sorted(book.items())[-60:])
    path.parent.mkdir(parents=True, exist_ok=True)
    # ponytail: no lock; two lanes adding in the same millisecond can lose one call's cents
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(book), encoding="utf-8")
    os.replace(tmp, path)
    return book[day]


def spoken_total(data_dir, limit: float = 0.0) -> str:
    usd = today(data_dir)
    text = f"About ${usd:.2f} today." if usd >= 0.01 else "Less than a cent today."
    if limit > 0:
        text += f" Your daily limit is ${limit:.2f}."
    return text
