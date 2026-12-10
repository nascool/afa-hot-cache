"""Stable, sortable identifiers for persistent AFA entities."""

from datetime import datetime, timezone
import secrets

SUPPORTED_KINDS = frozenset({
    "PRJ", "MIS", "TASK", "ATT", "SESS", "NODE", "BRAIN", "AGENT", "WORKER",
    "TRUN", "ART", "EXP", "CFG", "FAIL", "DEC", "DIR", "FACT", "HYP", "CP",
    "HANDOFF", "EDGE",
})


def new_id(kind: str) -> str:
    normalized = kind.strip().upper()
    if normalized not in SUPPORTED_KINDS:
        raise ValueError(f"unsupported entity kind: {kind!r}")
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    suffix = secrets.token_hex(3).upper()
    return f"{normalized}_{timestamp}_{suffix}"

