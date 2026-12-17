"""Factory for building terminal backends from a short kind string."""
from __future__ import annotations

from .base import Terminal


def make_terminal(kind: str = "local", **kwargs) -> Terminal:
    kind = (kind or "local").lower()
    if kind == "local":
        from .local import LocalBashTerminal

        return LocalBashTerminal(default_cwd=kwargs.get("cwd"))
    if kind == "docker":
        from .docker import DockerTerminal

        return DockerTerminal(
            container=kwargs["container"], workdir=kwargs.get("workdir", "/app")
        )
    if kind == "harbor":
        from .harbor import HarborTerminal

        return HarborTerminal(**kwargs)
    raise ValueError(f"unknown terminal backend kind: {kind!r}")


__all__ = ["make_terminal", "Terminal", "CommandResult"]
