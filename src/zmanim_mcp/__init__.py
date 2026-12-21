"""Zmanim MCP Server - Jewish prayer times for AI assistants."""
from ._version import __version__
from .server import mcp

__all__ = ["mcp", "__version__"]
