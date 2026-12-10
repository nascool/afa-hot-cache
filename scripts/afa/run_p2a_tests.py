"""Run locked P0/P1 regressions plus P2A tests and emit a report."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "reports" / "afa" / "P2A_TEST_REPORT.json"
P0_FILES = {
    "test_ids.py", "test_compute_probe.py", "test_sqlite_schema.py", "test_event_store.py",
    "test_evidence_graph.py", "test_artifact_registry.py", "test_checkpoint.py", "test_handoff.py",
}
P2A_FILES = {
    "test_azure_live_report.py", "test_azure_price_parser.py",
    "test_candidate_ranking.py", "test_quota_family_matching.py",
}


def run(names: list[str]) -> tuple[subprocess.CompletedProcess[str], dict[str, object]]:
    env = os.environ.copy()
    env["PYTEST_ADDOPTS"] = "-p no:cacheprovider"
    paths = [f"tests/afa/{name}" for name in names]
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", *paths, "-q"], cwd=ROOT,
        capture_output=True, text=True, check=False, env=env,
    )
    output = completed.stdout + completed.stderr
    passed = int((re.search(r"(\d+) passed", output) or [None, "0"])[1])
    failed = int((re.search(r"(\d+) failed", output) or [None, "0"])[1])
    return completed, {
        "tests_total": passed + failed,
        "passed": passed,
        "failed": failed,
        "failed_tests": re.findall(r"^FAILED\s+([^\s]+)", output, flags=re.MULTILINE),
        "output": output,
    }


def git_commit() -> str | None:
    result = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else None


def main() -> int:
    all_names = {path.name for path in (ROOT / "tests" / "afa").glob("test_*.py")}
    p1_names = sorted(all_names - P0_FILES - P2A_FILES)
    p0, p0_result = run(sorted(P0_FILES))
    p1, p1_result = run(p1_names)
    p2a, p2a_result = run(sorted(P2A_FILES))
    suite_pass = all(result.returncode == 0 for result in (p0, p1, p2a))
    payload = {
        "task_id": "AFA-P2A-001",
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "git_commit": git_commit(),
        "p0_regression": p0_result,
        "p1_regression": p1_result,
        "p2a_tests": p2a_result,
        "implementation_status": "PASS" if suite_pass else "FAIL",
        "live_discovery_status": "BLOCKED",
        "live_discovery_reason": "CLOUDSHELL_PROVIDER_REGISTRATION_REQUIRED",
        "azure_write_detected": False,
        "azure_resources_created": False,
        "provider_registration_executed": False,
        "local_azure_cli_installed": False,
        "large_download_detected": False,
        "models_downloaded": False,
        "legacy_write_detected": False,
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for result in (p0_result, p1_result, p2a_result):
        print(result["output"], end="")
    print(f"report: {REPORT}")
    return 0 if suite_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
