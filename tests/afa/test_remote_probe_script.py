from pathlib import Path


def test_remote_azure_probe_contains_required_reads_and_no_mnt_assumption():
    root = Path(__file__).resolve().parents[2]
    script = (root / "scripts" / "afa" / "remote" / "azure_probe.sh").read_text(encoding="utf-8")
    for required in (
        "set -euo pipefail", "uname -a", "lscpu -J", "free -b", "lsblk -J -b",
        "df -B1", "nvidia-smi", '"scratch_location": scratch or "UNKNOWN"',
    ):
        assert required in script
    assert "SCRATCH_LOCATION=/mnt" not in script
