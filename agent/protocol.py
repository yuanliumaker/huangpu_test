"""Prompt construction and response parsing for the ReAct terminal agent.

The agent uses a compact JSON protocol so any model (including models that do
not support native tool-calling) can drive a terminal loop deterministically:

    {"thought": "...", "action": "run",     "command": "ls -la"}
    {"thought": "...", "action": "finish",  "summary": "..."}

Parsing is deliberately tolerant: if the model wraps the JSON in markdown or
prose, we locate the first balanced ``{ ... }`` object.
"""
from __future__ import annotations

import json
import re
from typing import Any

SYSTEM_PROMPT = """\
You are an autonomous terminal agent solving a single task inside a Linux shell \
environment. You accomplish the task by running shell commands and observing \
their output. You cannot ask the user for help.

Rules:
- Your shell is already in the task's working directory; do not ``cd`` to a \
different absolute location unless a command requires it.
- Use only non-interactive commands. Never use editors (vim/nano) or anything \
that opens an interactive prompt. Use flags such as ``-y``/``--yes`` or pipe \
input to avoid prompts.
- Read files and check your work before finishing. Verify your solution \
actually satisfies the task.
- The task's acceptance tests are mounted under ``/tests/`` (``test.sh``, \
``test_outputs.py``, and any golden/reference files next to them). Before you \
finish, READ them to learn the EXACT expected output file paths, filenames, \
field names, formats, placeholder strings, and constraints — then check your \
work against them. A single-character placeholder difference, a missing field, \
or a wrong output filename fails the whole task, so match the expected values \
exactly. (Reading the tests to understand the acceptance criteria is fine; do \
not copy a reference file over a file you are supposed to generate.)
- Be efficient: prefer a small number of meaningful commands over many guesses.

Environment: a Linux-like shell (Git Bash) with Python 3 (available as both \
``python`` and ``python3``), ``git``, ``node``, and standard Unix coreutils \
(``ls``/``cat``/``grep``/``sed``/``awk``/``jq``/``xxd``/``sqlite3``). Prefer a \
single language per script; do not waste steps probing for interpreters.

Respond with EXACTLY one JSON object and nothing else, using one of these two \
shapes:

To run a command:
{"thought": "<one short sentence of reasoning>", "action": "run", "command": "<the exact shell command>"}

When the task is complete:
{"thought": "<why it is done>", "action": "finish", "summary": "<what you did and the final result>"}

The "command" string is executed verbatim in bash. Do not include newlines in \
the command unless you genuinely need a multi-line shell snippet.
"""


def initial_user_message(instruction: str) -> str:
    return (
        f"Your task:\n\n{instruction.strip()}\n\n"
        "Start by inspecting the current directory and understanding the task. "
        "Then work step by step. Respond with a JSON object per turn."
    )


def observation_message(command: str, output: str, exit_code: int) -> str:
    marker = " (timed out)" if exit_code == 124 else ""
    return (
        f"Command:\n{command}\n\n"
        f"Output (exit code {exit_code}){marker}:\n{output}"
    )


def nudge_message() -> str:
    return (
        "You must respond with a JSON object. Use action \"run\" to execute a "
        "command or \"finish\" to signal completion."
    )


def parse_response(text: str) -> dict[str, Any]:
    """Extract the action dict from a model reply, tolerating markdown fences."""
    if not text:
        return {"action": "error", "thought": "empty response"}

    # Fast path: whole text is JSON.
    try:
        obj = json.loads(text.strip())
        if isinstance(obj, dict):
            return obj
    except (json.JSONDecodeError, ValueError):
        pass

    # Locate a fenced json block if present.
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidate = m.group(1) if m else None

    # Fall back to first balanced { ... } span.
    if candidate is None:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            candidate = text[start : end + 1]

    if candidate:
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                return obj
        except (json.JSONDecodeError, ValueError):
            pass

    return {"action": "error", "thought": text[:300], "raw": text}


def is_finish(obj: dict[str, Any]) -> bool:
    return obj.get("action") == "finish"
