"""SQLite schema version 1 for operational state and evidence."""

SCHEMA_VERSION = 1

SCHEMA_SQL = r"""
CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY, status TEXT NOT NULL, created_at TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS compute_nodes (
    node_id TEXT PRIMARY KEY, provider TEXT NOT NULL, profile_json TEXT NOT NULL, observed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS projects (
    project_id TEXT PRIMARY KEY, name TEXT NOT NULL, status TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS missions (
    mission_id TEXT PRIMARY KEY, project_id TEXT, objective TEXT NOT NULL, status TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}', FOREIGN KEY(project_id) REFERENCES projects(project_id)
);
CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY, mission_id TEXT, objective TEXT NOT NULL, status TEXT NOT NULL,
    requested_by TEXT, assigned_to TEXT, metadata_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY(mission_id) REFERENCES missions(mission_id)
);
CREATE TABLE IF NOT EXISTS task_attempts (
    attempt_id TEXT PRIMARY KEY, task_id TEXT NOT NULL, status TEXT NOT NULL, started_at TEXT,
    ended_at TEXT, metadata_json TEXT NOT NULL DEFAULT '{}', FOREIGN KEY(task_id) REFERENCES tasks(task_id)
);

CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,
    timestamp_utc TEXT NOT NULL,
    event_type TEXT NOT NULL,
    project_id TEXT, mission_id TEXT, task_id TEXT, attempt_id TEXT, session_id TEXT,
    actor_type TEXT NOT NULL, actor_id TEXT,
    payload_json TEXT NOT NULL, evidence_json TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;

CREATE TABLE IF NOT EXISTS directives (
    directive_id TEXT PRIMARY KEY, statement TEXT NOT NULL, status TEXT NOT NULL,
    evidence_json TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    decision_id TEXT PRIMARY KEY, question TEXT, decision TEXT NOT NULL, rationale TEXT,
    confidence REAL, evidence_json TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS facts (
    fact_id TEXT PRIMARY KEY, statement TEXT NOT NULL, classification TEXT NOT NULL,
    evidence_json TEXT NOT NULL, created_at TEXT NOT NULL,
    CHECK(classification IN ('OBSERVED','INFERRED')),
    CHECK(classification != 'OBSERVED' OR evidence_json != '[]')
);
CREATE TABLE IF NOT EXISTS hypotheses (
    hypothesis_id TEXT PRIMARY KEY, statement TEXT NOT NULL, evidence_json TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS unknowns (
    unknown_id TEXT PRIMARY KEY, statement TEXT NOT NULL, evidence_json TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS failures (
    failure_id TEXT PRIMARY KEY, normalized_signature TEXT NOT NULL, component TEXT,
    occurrence_count INTEGER NOT NULL DEFAULT 1, metadata_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS artifacts (
    artifact_id TEXT PRIMARY KEY, artifact_type TEXT NOT NULL, logical_role TEXT NOT NULL,
    uri TEXT NOT NULL, sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL, created_at TEXT NOT NULL,
    producer_type TEXT NOT NULL, producer_id TEXT, task_id TEXT, attempt_id TEXT,
    validation_status TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS tool_runs (
    tool_run_id TEXT PRIMARY KEY, tool_name TEXT NOT NULL, arguments_hash TEXT,
    started_at TEXT NOT NULL, ended_at TEXT, exit_code INTEGER, metadata_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS checkpoints (
    checkpoint_id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, created_at TEXT NOT NULL,
    event_seq INTEGER NOT NULL, previous_checkpoint TEXT, schema_version INTEGER NOT NULL,
    storage_key TEXT NOT NULL, manifest_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS handoffs (
    handoff_id TEXT PRIMARY KEY, phase TEXT NOT NULL, created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL, payload_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS graph_nodes (
    node_id TEXT PRIMARY KEY, node_type TEXT NOT NULL, canonical_name TEXT NOT NULL,
    classification TEXT, created_at TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS graph_edges (
    edge_id TEXT PRIMARY KEY, src_node_id TEXT NOT NULL, relation TEXT NOT NULL,
    dst_node_id TEXT NOT NULL, source_type TEXT NOT NULL, confidence REAL NOT NULL,
    created_at TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY(src_node_id) REFERENCES graph_nodes(node_id),
    FOREIGN KEY(dst_node_id) REFERENCES graph_nodes(node_id),
    CHECK(source_type IN ('DETERMINISTIC','USER','IMPORT','LLM_INFERRED'))
);
CREATE TABLE IF NOT EXISTS graph_edge_evidence (
    edge_id TEXT NOT NULL, evidence_type TEXT NOT NULL, evidence_id TEXT NOT NULL,
    PRIMARY KEY(edge_id, evidence_type, evidence_id),
    FOREIGN KEY(edge_id) REFERENCES graph_edges(edge_id) ON DELETE CASCADE
);
"""

REQUIRED_TABLES = frozenset({
    "schema_meta", "sessions", "compute_nodes", "projects", "missions", "tasks",
    "task_attempts", "events", "directives", "decisions", "facts", "hypotheses",
    "unknowns", "failures", "artifacts", "tool_runs", "checkpoints", "handoffs",
    "graph_nodes", "graph_edges", "graph_edge_evidence",
})

