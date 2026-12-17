"""Trace serialisation.

An agent run emits a flat list of events (dicts).  Events are appended to a
JSONL file as they happen (so a live frontend can tail the file), and are also
returned in the run result for direct consumption.
"""
from __future__ import annotations

import json
import time
from typing import Any, Callable

EventSink = Callable[[dict[str, Any]], None]


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


class JsonlTrace:
    """Append events to a JSONL file, one JSON object per line."""

    def __init__(self, path: str):
        self.path = path
        self._fh = open(path, "a", encoding="utf-8")

    def emit(self, event: dict[str, Any]) -> None:
        event.setdefault("ts", now_iso())
        self._fh.write(json.dumps(event, ensure_ascii=False) + "\n")
        self._fh.flush()

    def close(self) -> None:
        self._fh.close()


def load_trace(path: str) -> list[dict[str, Any]]:
    """Read a JSONL trace file, tolerating partial/empty files."""
    events: list[dict[str, Any]] = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except FileNotFoundError:
        pass
    return events
