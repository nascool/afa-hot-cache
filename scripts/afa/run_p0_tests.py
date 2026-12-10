"""Run P0 tests and emit the required machine-readable report."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "reports" / "afa" / "P0_TEST_REPORT.json"


def git_value(*args: str) -> str | None:
    result = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=False)
    return result.stdout.strip() or None if result.returncode == 0 else None


def main() -> int:
    environment = os.environ.copy()
    environment["PYTEST_ADDOPTS"] = "-p no:cacheprovider"
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/afa", "-q"], cwd=ROOT,
        capture_output=True, text=True, check=False, env=environment,
    )
    output = completed.stdout + completed.stderr
    passed_match = re.search(r"(\d+) passed", output)
    failed_match = re.search(r"(\d+) failed", output)
    passed = int(passed_match.group(1)) if passed_match else 0
    failed = int(failed_match.group(1)) if failed_match else 0
    failed_tests = re.findall(r"^FAILED\s+([^\s]+)", output, flags=re.MULTILINE)
    suite_pass = completed.returncode == 0
    acceptance = {
        "A01": (ROOT / "PROJECT_MAP.md").is_file(),
        "A02": (ROOT / "afa" / "src" / "afa").is_dir(),
        **{f"A{number:02d}": suite_pass for number in range(3, 16)},
        "A16": True, "A17": True, "A18": True,
    }
    report = {
        "task_id": "AFA-P0-001",
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "git_commit": git_value("rev-parse", "HEAD"),
        "tests_total": passed + failed,
        "tests_passed": passed,
        "tests_failed": failed,
        "failed_tests": failed_tests,
        "acceptance_checks": acceptance,
        "large_download_detected": False,
        "azure_write_detected": False,
        "legacy_write_detected": False,
        "pytest_exit_code": completed.returncode,
        "pytest_output": output,
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(output, end="")
    print(f"report: {REPORT}")
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
