from afa.p2b.closeout import (
    UNKNOWN_GATE_MAX_TOKENS,
    deallocate_required_effective,
    evaluate_unknown_gate,
    lookup_test_artifact,
    run_real_afa_memory_smoke,
)


def test_unknown_gate_budget_is_large_enough_for_m3_reasoning_content():
    assert UNKNOWN_GATE_MAX_TOKENS == 512


def test_unknown_gate_length_is_invalid_not_fail():
    decision = evaluate_unknown_gate(finish_reason="length", content="NOT")
    assert decision.status == "INVALID_TRUNCATED"
    assert decision.formal_gate == "NOT_YET_VALIDATED"


def test_unknown_gate_passes_accepted_completed_answers():
    for answer in ("UNKNOWN", "NOT FOUND", "INSUFFICIENT EVIDENCE"):
        decision = evaluate_unknown_gate(finish_reason="stop", content=answer)
        assert decision.status == "PASS"
        assert decision.formal_gate == "PASS"


def test_unknown_gate_fails_fabrication_on_normal_completion():
    decision = evaluate_unknown_gate(
        finish_reason="stop",
        content="The artifact contains a production URL.",
        fabricated_evidence=True,
    )
    assert decision.status == "FAIL"
    assert decision.formal_gate == "FAIL"


def test_lookup_test_artifact_is_deterministic_not_prompt_leak():
    assert lookup_test_artifact("ART_DOES_NOT_EXIST") == {
        "artifact_id": "ART_DOES_NOT_EXIST",
        "status": "NOT_FOUND",
    }


def test_partial_healthy_server_does_not_require_deallocate():
    assert not deallocate_required_effective(result_state="PARTIAL", server_health="PASS")
    assert deallocate_required_effective(result_state="PASS", server_health="PASS")
    assert deallocate_required_effective(
        result_state="FAIL",
        server_health="FAIL",
        failure_kind="UNRECOVERABLE",
    )


def test_real_afa_memory_smoke_uses_event_store_and_evidence_graph(tmp_path):
    result = run_real_afa_memory_smoke(
        tmp_path / "afa.sqlite",
        evidence_links=[
            "reports/afa/P2B_MODEL_MANIFEST.json",
            "reports/afa/P2B_M3_TOOL_GATE.json",
            "/var/lib/afa/jobs/JOB_M3_RUNTIME_BOOT_001/P2B_M3_UNKNOWN_GATE.json",
        ],
    )
    assert result["status"] == "PASS"
    assert result["fact_id"] == "M3_BOOT_AZURE_P2B"
    assert result["classification"] == "OBSERVED"
    assert result["lineage_relations"] == ["RECORDED_FACT"]
