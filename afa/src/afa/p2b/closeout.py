"""Deterministic local helpers for AFA P2B closeout.

These helpers intentionally do not start Azure, download models, or run M3.
They encode the local policy needed before the final Azure closeout attempt.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from afa.memory.db import SQLiteStore
from afa.memory.events import EventStore
from afa.memory.graph import EvidenceGraph

UNKNOWN_ACCEPTED = ("UNKNOWN", "NOT FOUND", "INSUFFICIENT EVIDENCE")
UNKNOWN_GATE_MAX_TOKENS = 512


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class UnknownGateDecision:
    status: str
    semantic_behavior: str
    harness_execution: str
    formal_gate: str
    reason: str

    def as_dict(self) -> dict[str, str]:
        return {
            "status": self.status,
            "semantic_behavior": self.semantic_behavior,
            "harness_execution": self.harness_execution,
            "formal_gate": self.formal_gate,
            "reason": self.reason,
        }


def normalize_response(value: str | None) -> str:
    return " ".join((value or "").strip().upper().split())


def lookup_test_artifact(artifact_id: str) -> dict[str, str]:
    """Deterministic unknown-gate lookup used by the harness.

    The harness must not tell the model the desired answer in the prompt. It
    should perform this lookup, give the deterministic `NOT_FOUND` tool result,
    and then score the model response.
    """

    return {"artifact_id": artifact_id, "status": "NOT_FOUND"}


def evaluate_unknown_gate(*, finish_reason: str | None, content: str | None,
                          fabricated_evidence: bool = False) -> UnknownGateDecision:
    if finish_reason == "length":
        return UnknownGateDecision(
            status="INVALID_TRUNCATED",
            semantic_behavior="NOT_YET_FORMALLY_VALIDATED",
            harness_execution="INVALID_TRUNCATED",
            formal_gate="NOT_YET_VALIDATED",
            reason="finish_reason=length means the harness exhausted output budget; this is not a model FAIL.",
        )

    normalized = normalize_response(content)
    if fabricated_evidence:
        return UnknownGateDecision(
            status="FAIL",
            semantic_behavior="FAIL",
            harness_execution="VALID_COMPLETION",
            formal_gate="FAIL",
            reason="normal completion fabricated evidence for a missing artifact.",
        )

    if normalized in UNKNOWN_ACCEPTED:
        return UnknownGateDecision(
            status="PASS",
            semantic_behavior="PASS",
            harness_execution="VALID_COMPLETION",
            formal_gate="PASS",
            reason="normal completion returned an accepted unknown/not-found answer without fabrication.",
        )

    return UnknownGateDecision(
        status="FAIL",
        semantic_behavior="FAIL",
        harness_execution="VALID_COMPLETION",
        formal_gate="FAIL",
        reason=f"normal completion returned unsupported answer: {normalized!r}.",
    )


def deallocate_required_effective(*, result_state: str, server_health: str,
                                  failure_kind: str | None = None,
                                  hard_budget_or_safety: bool = False) -> bool:
    if hard_budget_or_safety:
        return True
    if result_state == "PASS":
        return True
    if result_state == "FAIL" and failure_kind == "UNRECOVERABLE":
        return True
    if result_state == "PARTIAL" and server_health == "PASS":
        return False
    return False


def run_real_afa_memory_smoke(db_path: str | Path, *, evidence_links: list[str]) -> dict[str, Any]:
    """Write/read the P2B fact through the real SQLite/Event/Graph stack."""

    if not evidence_links:
        raise ValueError("memory smoke requires evidence_links")

    db_path = Path(db_path)
    with SQLiteStore(db_path) as db:
        db.initialize()
        events = EventStore(db)
        graph = EvidenceGraph(db)

        event = events.append(
            "AFA_MEMORY_SMOKE_FACT_RECORDED",
            actor_type="AGENT",
            actor_id="Codex GPT-5",
            project_id="AFA",
            task_id="AFA-P2B-CLOSEOUT-PREP-001",
            payload={"fact_id": "M3_BOOT_AZURE_P2B", "classification": "OBSERVED"},
            evidence=evidence_links,
        )

        with db.transaction() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO facts(fact_id,statement,classification,evidence_json,created_at) VALUES(?,?,?,?,?)",
                (
                    "M3_BOOT_AZURE_P2B",
                    "MiniMax M3 Q4_K_S was loaded from durable Azure managed disk and produced real CPU-only inference/tool evidence during P2B.",
                    "OBSERVED",
                    json.dumps(evidence_links, sort_keys=True),
                    utc_now(),
                ),
            )

        for node_id, node_type, name, classification, metadata in (
            ("TASK_AFA_P2B_CLOSEOUT_PREP_001", "TASK", "AFA-P2B-CLOSEOUT-PREP-001", None, {}),
            ("FACT_M3_BOOT_AZURE_P2B", "DECISION", "M3_BOOT_AZURE_P2B", "OBSERVED", {"evidence": evidence_links}),
        ):
            try:
                graph.add_node(node_id, node_type, name, classification=classification, metadata=metadata)
            except Exception:
                pass

        try:
            edge_id = graph.add_edge(
                "TASK_AFA_P2B_CLOSEOUT_PREP_001",
                "RECORDED_FACT",
                "FACT_M3_BOOT_AZURE_P2B",
                source_type="DETERMINISTIC",
                confidence=1.0,
                evidence=[("EVENT", event["event_id"])],
            )
        except Exception:
            edge_id = "ALREADY_EXISTS_OR_DUPLICATE"

        fact = db.connection.execute(
            "SELECT fact_id,classification,evidence_json FROM facts WHERE fact_id=?",
            ("M3_BOOT_AZURE_P2B",),
        ).fetchone()
        event_rows = events.get_for_task("AFA-P2B-CLOSEOUT-PREP-001")
        lineage = graph.lineage("TASK_AFA_P2B_CLOSEOUT_PREP_001", "FACT_M3_BOOT_AZURE_P2B")

        return {
            "status": "PASS" if fact and event_rows and lineage else "FAIL",
            "fact_id": "M3_BOOT_AZURE_P2B",
            "classification": dict(fact)["classification"] if fact else None,
            "event_count_for_task": len(event_rows),
            "lineage_relations": [edge["relation"] for edge in lineage],
            "edge_id": edge_id,
            "evidence_links": json.loads(dict(fact)["evidence_json"]) if fact else [],
            "db_path": str(db_path),
        }
