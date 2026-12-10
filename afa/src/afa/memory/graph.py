"""Evidence-backed graph persisted in SQLite."""

from collections import deque
from datetime import datetime, timezone
import json
from typing import Any

from afa.core.ids import new_id
from .db import SQLiteStore

NODE_TYPES = frozenset({"PROJECT","MISSION","TASK","ATTEMPT","SESSION","COMPUTE","AGENT","BRAIN","WORKER","ARTIFACT","FAILURE","DECISION","DIRECTIVE","TOOL_RUN","CHECKPOINT"})
SOURCE_TYPES = frozenset({"DETERMINISTIC", "USER", "IMPORT", "LLM_INFERRED"})


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class EvidenceGraph:
    def __init__(self, db: SQLiteStore):
        self.db = db

    def add_node(self, node_id: str, node_type: str, canonical_name: str, *, classification: str | None = None, metadata: dict[str, Any] | None = None) -> None:
        if node_type not in NODE_TYPES:
            raise ValueError(f"unsupported node type: {node_type}")
        if classification == "OBSERVED" and not (metadata or {}).get("evidence"):
            raise ValueError("OBSERVED node requires evidence")
        with self.db.transaction() as connection:
            connection.execute(
                "INSERT INTO graph_nodes(node_id,node_type,canonical_name,classification,created_at,metadata_json) VALUES(?,?,?,?,?,?)",
                (node_id, node_type, canonical_name, classification, utc_now(), json.dumps(metadata or {}, sort_keys=True)),
            )

    def add_edge(self, src_node_id: str, relation: str, dst_node_id: str, *, source_type: str,
                 confidence: float, evidence: list[tuple[str, str]] | None = None,
                 metadata: dict[str, Any] | None = None, edge_id: str | None = None) -> str:
        if source_type not in SOURCE_TYPES:
            raise ValueError(f"unsupported source type: {source_type}")
        if not 0 <= confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")
        actual_id = edge_id or new_id("EDGE")
        with self.db.transaction() as connection:
            connection.execute(
                "INSERT INTO graph_edges(edge_id,src_node_id,relation,dst_node_id,source_type,confidence,created_at,metadata_json) VALUES(?,?,?,?,?,?,?,?)",
                (actual_id, src_node_id, relation, dst_node_id, source_type, confidence, utc_now(), json.dumps(metadata or {}, sort_keys=True)),
            )
            connection.executemany(
                "INSERT INTO graph_edge_evidence(edge_id,evidence_type,evidence_id) VALUES(?,?,?)",
                [(actual_id, kind, identifier) for kind, identifier in (evidence or [])],
            )
        return actual_id

    def lineage(self, start_node_id: str, target_node_id: str) -> list[dict[str, Any]]:
        queue = deque([(start_node_id, [])])
        visited = {start_node_id}
        while queue:
            current, path = queue.popleft()
            if current == target_node_id:
                return path
            rows = self.db.connection.execute(
                "SELECT * FROM graph_edges WHERE src_node_id=? ORDER BY relation,dst_node_id,edge_id", (current,)
            ).fetchall()
            for row in rows:
                edge = dict(row)
                destination = edge["dst_node_id"]
                if destination not in visited:
                    visited.add(destination)
                    queue.append((destination, path + [edge]))
        return []

    def edge_evidence(self, edge_id: str) -> list[dict[str, str]]:
        rows = self.db.connection.execute(
            "SELECT evidence_type,evidence_id FROM graph_edge_evidence WHERE edge_id=? ORDER BY evidence_type,evidence_id", (edge_id,)
        ).fetchall()
        return [dict(row) for row in rows]

