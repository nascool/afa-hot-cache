import pytest

from afa.core.models import KnowledgeRecord, KnowledgeType
from afa.memory.db import SQLiteStore
from afa.memory.graph import EvidenceGraph


def test_observed_requires_evidence():
    with pytest.raises(ValueError, match="requires"):
        KnowledgeRecord(KnowledgeType.OBSERVED, "M3 works")
    valid = KnowledgeRecord(KnowledgeType.OBSERVED, "health check passed", ["TRUN_1"])
    assert valid.evidence == ["TRUN_1"]


def test_task_lineage_traces_deterministically_to_artifact(tmp_path):
    with SQLiteStore(tmp_path / "state.sqlite") as db:
        db.initialize()
        graph = EvidenceGraph(db)
        for node_id, node_type in (
            ("TASK_A", "TASK"), ("ATT_A1", "ATTEMPT"), ("FAIL_X", "FAILURE"),
            ("DEC_Y", "DECISION"), ("ART_LOG", "ARTIFACT"),
        ):
            graph.add_node(node_id, node_type, node_id)
        edges = [
            graph.add_edge("TASK_A", "HAS_ATTEMPT", "ATT_A1", source_type="DETERMINISTIC", confidence=1.0, evidence=[("TOOL_RUN", "TRUN_1")]),
            graph.add_edge("ATT_A1", "FAILED_WITH", "FAIL_X", source_type="DETERMINISTIC", confidence=1.0),
            graph.add_edge("FAIL_X", "RESOLVED_BY", "DEC_Y", source_type="USER", confidence=1.0),
            graph.add_edge("DEC_Y", "BASED_ON", "ART_LOG", source_type="DETERMINISTIC", confidence=1.0),
        ]
        lineage = graph.lineage("TASK_A", "ART_LOG")
        assert [edge["relation"] for edge in lineage] == ["HAS_ATTEMPT", "FAILED_WITH", "RESOLVED_BY", "BASED_ON"]
        assert graph.edge_evidence(edges[0]) == [{"evidence_type": "TOOL_RUN", "evidence_id": "TRUN_1"}]


def test_llm_inferred_source_stays_explicit(tmp_path):
    with SQLiteStore(tmp_path / "state.sqlite") as db:
        db.initialize()
        graph = EvidenceGraph(db)
        graph.add_node("TASK_A", "TASK", "A")
        graph.add_node("TASK_B", "TASK", "B")
        edge_id = graph.add_edge("TASK_A", "DEPENDS_ON", "TASK_B", source_type="LLM_INFERRED", confidence=0.4)
        row = db.connection.execute("SELECT source_type FROM graph_edges WHERE edge_id=?", (edge_id,)).fetchone()
        assert row[0] == "LLM_INFERRED"

