"""Authoritative machine handoff and generated human rendering."""

from .models import HandoffState
from .writer import HandoffManager

__all__ = ["HandoffState", "HandoffManager"]

