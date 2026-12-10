from pathlib import Path


def test_final_v3_script_is_detached_and_does_not_repeat_expensive_work():
    root = Path(__file__).resolve().parents[2]
    script = (root / "scripts" / "afa" / "azure_p2b_final_v3_cloudshell.sh").read_text(encoding="utf-8")
    assert "JOB_M3_P2B_FINAL_V3_001" in script
    assert "systemctl start --no-block" in script
    assert "set -o pipefail" not in script
    assert "set -Eeuo pipefail" not in script
    assert "hf download" not in script
    assert "hf cache verify" not in script
    assert "git clone" not in script
    assert "cmake --build" not in script
    assert "PASS_REUSED_PRIOR_EVIDENCE" in script
    assert "PASS_REUSED_LOCAL_EVIDENCE" in script


def test_final_v3_unknown_policy_is_fixed():
    root = Path(__file__).resolve().parents[2]
    script = (root / "scripts" / "afa" / "azure_p2b_final_v3_cloudshell.sh").read_text(encoding="utf-8")
    assert '"max_tokens": 512' in script
    assert 'finish_reason == "length"' in script
    assert 'gate = "INVALID_TRUNCATED"' in script
    assert '"UNKNOWN", "NOT FOUND", "INSUFFICIENT EVIDENCE"' in script
    assert '"tool_lookup": "NOT_FOUND"' in script


def test_final_v3_checks_durable_model_identity():
    root = Path(__file__).resolve().parents[2]
    script = (root / "scripts" / "afa" / "azure_p2b_final_v3_cloudshell.sh").read_text(encoding="utf-8")
    assert "681283d6-45f2-4031-8c20-ff4a54d80384" in script
    assert "251358911328" in script
    assert "/afa/modelstore/MiniMax-M3" in script
    assert "MiniMax-M3-Q4_K_S-00001-of-00007.gguf" in script
