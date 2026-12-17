"""Thin Anthropic-Messages-format LLM client (no SDK dependency).

The environment exposes an Anthropic-compatible gateway
(``ANTHROPIC_BASE_URL`` + ``ANTHROPIC_AUTH_TOKEN``) that proxies several models
(kimi-k2.6, MiniMax-M2.7, deepseek-v4-pro, ...).  We speak the Anthropic
Messages API over plain HTTP with ``httpx`` so the agent has no dependency on a
specific vendor SDK and works against any Anthropic-compatible endpoint.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass

import httpx


@dataclass
class LLMResponse:
    text: str
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


def _extract_text(content) -> str:
    """Handle both list-of-blocks and plain-string content shapes."""
    if isinstance(content, str):
        return content
    parts: list[str] = []
    for block in content or []:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text", ""))
        elif isinstance(block, str):
            parts.append(block)
    return "".join(parts)


class LLMClient:
    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float = 0.0,
        timeout: float = 600.0,
        max_retries: int = 2,
        api_path: str = "/v1/messages",
    ):
        self.base_url = (base_url or os.environ.get("ANTHROPIC_BASE_URL", "")).rstrip("/")
        self.api_key = api_key or os.environ.get("ANTHROPIC_AUTH_TOKEN", "")
        self.model = model or os.environ.get("ANTHROPIC_DEFAULT_HAIKU_MODEL", "deepseek-v4-pro")
        # Reasoning models (e.g. deepseek-v4-pro) spend output tokens on internal
        # thinking before emitting the visible text block. A too-small budget
        # truncates the response to an empty text block (the "empty response"
        # failure mode), so default high; override with ANTHROPIC_MAX_TOKENS.
        self.max_tokens = (
            max_tokens
            if max_tokens is not None
            else int(os.environ.get("ANTHROPIC_MAX_TOKENS", "32768"))
        )
        self.temperature = temperature
        self.timeout = timeout
        self.max_retries = max_retries
        self.api_path = api_path
        if not self.base_url:
            raise ValueError("LLM base URL is not configured (set ANTHROPIC_BASE_URL)")

    def complete(
        self,
        system: str,
        messages: list[dict],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        """Call the model, retrying transient network/timeout errors.

        Reasoning models can take a long time on a large prompt; a single
        ``ReadTimeout`` should not abort the whole task, so we retry with a
        short backoff before giving up.
        """
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            if attempt:
                time.sleep(2.0 * attempt)  # 2s, 4s, ... backoff
            try:
                return self._complete_once(system, messages, temperature, max_tokens)
            except (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError) as e:
                # Transient transport error — worth retrying.
                last_exc = e
            except RuntimeError:
                # HTTP 4xx/5xx — retrying with the same body won't help.
                raise
        raise last_exc  # type: ignore[misc]

    def _complete_once(
        self,
        system: str,
        messages: list[dict],
        temperature: float | None,
        max_tokens: int | None,
    ) -> LLMResponse:
        url = self.base_url + self.api_path
        body: dict = {
            "model": self.model,
            "max_tokens": max_tokens or self.max_tokens,
            "messages": messages,
        }
        if system:
            body["system"] = system
        t = self.temperature if temperature is None else temperature
        if t is not None:
            body["temperature"] = t

        headers = {
            "content-type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }
        resp = httpx.post(url, json=body, headers=headers, timeout=self.timeout)
        if resp.status_code >= 400:
            detail = resp.text[:1000]
            raise RuntimeError(
                f"LLM request failed ({resp.status_code}) for model={self.model}: {detail}"
            )
        data = resp.json()
        usage = data.get("usage") or {}
        return LLMResponse(
            text=_extract_text(data.get("content")),
            model=data.get("model", self.model),
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
            cache_read_tokens=int(usage.get("cache_read_input_tokens", 0)),
            cache_creation_tokens=int(usage.get("cache_creation_input_tokens", 0)),
        )


def default_client(model: str | None = None, **kwargs) -> LLMClient:
    return LLMClient(model=model, **kwargs)
