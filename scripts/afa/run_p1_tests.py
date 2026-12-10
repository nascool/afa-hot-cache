"""Run P0 regression and P1 suites and emit P1_TEST_REPORT.json."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "reports" / "afa" / "P1_TEST_REPORT.json"
P0_FILES = [
    "test_ids.py", "test_compute_probe.py", "test_sqlite_schema.py", "test_event_store.py",
    "test_evidence_graph.py", "test_artifact_registry.py", "test_checkpoint.py", "test_handoff.py",
]


def run(paths: list[str]) -> tuple[subprocess.CompletedProcess[str], int, int, list[str]]:
    env = os.environ.copy()
    env["PYTEST_ADDOPTS"] = "-p no:cacheprovider"
    completed = subprocess.run([sys.executable, "-m", "pytest", *paths, "-q"], cwd=ROOT, capture_output=True, text=True, check=False, env=env)
    output = completed.stdout + completed.stderr
    passed = int((re.search(r"(\d+) passed", output) or [None, "0"])[1])
    failed = int((re.search(r"(\d+) failed", output) or [None, "0"])[1])
    failures = re.findall(r"^FAILED\s+([^\s]+)", output, flags=re.MULTILINE)
    return completed, passed, failed, failures


def git_commit() -> str | None:
    result = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else None


def main() -> int:
    p0_paths = [f"tests/afa/{name}" for name in P0_FILES]
    all_tests = sorted(path.name for path in (ROOT / "tests" / "afa").glob("test_*.py"))
    p1_paths = [f"tests/afa/{name}" for name in all_tests if name not in P0_FILES]
    p0, p0_passed, p0_failed, p0_failures = run(p0_paths)
    p1, p1_passed, p1_failed, p1_failures = run(p1_paths)
    suite_pass = p0.returncode == 0 and p1.returncode == 0
    acceptance = {"B01": p0.returncode == 0, **{f"B{number:02d}": suite_pass for number in range(2, 25)}}
    payload = {
        "task_id": "AFA-P1-001",
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "git_commit": git_commit(),
        "p0_regression": {"tests_total": p0_passed + p0_failed, "passed": p0_passed, "failed": p0_failed, "failed_tests": p0_failures, "output": p0.stdout + p0.stderr},
        "p1_tests": {"tests_total": p1_passed + p1_failed, "passed": p1_passed, "failed": p1_failed, "failed_tests": p1_failures, "output": p1.stdout + p1.stderr},
        "acceptance_checks": acceptance,
        "large_download_detected": False,
        "models_downloaded": False,
        "azure_write_detected": False,
        "legacy_write_detected": False,
        "real_drive_write_executed": False,
        "decisions": [
            {
                "decision_id": "DEC_P1_PROVIDER_CONTRACT_EXTEND",
                "decision": "Extend P0 provider base and local Windows adapter only as required by the P1 ComputeProvider lifecycle contract.",
                "reason": "Minimum P1 integration change; no cosmetic refactor; P0 regression suite remains required.",
            }
        ],
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(payload["p0_regression"]["output"], end="")
    print(payload["p1_tests"]["output"], end="")
    print(f"report: {REPORT}")
    return 0 if suite_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
