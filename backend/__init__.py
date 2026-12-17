"""Pluggable terminal backends for the terminal-bench agent."""
from .base import CommandResult, Terminal
from .factory import make_terminal

__all__ = ["CommandResult", "Terminal", "make_terminal"]
