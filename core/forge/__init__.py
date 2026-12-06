"""forge — DocForge core engine.

Unified document tool facade over vendored engines (edit2docs, readoc).
Every tool returns a dict with at least: {"ok": bool, "tool": str, ...}.
All file <-> text operations preserve Arabic/RTL document properties.
"""
__version__ = "0.1.0"

from .engine import read, search, outline, patch, validate, manifest  # noqa: F401
from .bootstrap import bootstrap  # noqa: F401
from .agents import run_pipeline  # noqa: F401
