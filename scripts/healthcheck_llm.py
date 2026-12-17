"""Check the configured LLM endpoint is reachable and returns a response."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.llm import LLMClient  # noqa: E402


def main() -> int:
    client = LLMClient()
    print(f"base_url = {client.base_url}")
    print(f"model    = {client.model}")
    resp = client.complete("You are concise.", [{"role": "user", "content": "Reply with exactly: PONG"}])
    print(f"reply    = {resp.text.strip()[:80]}")
    print(f"tokens   = in {resp.input_tokens} / out {resp.output_tokens} / total {resp.total_tokens}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
