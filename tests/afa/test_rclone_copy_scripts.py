from pathlib import Path


def test_copy_script_uses_detached_vm_job_and_verification_artifacts():
    root = Path(__file__).resolve().parents[2]
    script = (root / "scripts" / "afa" / "remote" / "azure_rclone_copy_m3.ps1").read_text(encoding="utf-8")
    assert "systemd-run --unit" in script
    assert "/afa/modelstore/MiniMax-M3" in script
    assert "AFA/modelstore/MiniMax-M3" in script
    assert "251358911328" in script
    assert "EXPECTED_FILE_COUNT" in script
    assert "source_manifest.json" in script
    assert "remote_manifest.json" in script
    assert "verification.json" in script
    assert "summary.json" in script
    assert "rclone copy" in script
    assert "rclone lsjson -R --files-only" in script
    assert "rclone check" in script


def test_copy_status_script_reads_latest_job_artifacts():
    root = Path(__file__).resolve().parents[2]
    script = (root / "scripts" / "afa" / "remote" / "azure_rclone_copy_m3_status.ps1").read_text(encoding="utf-8")
    assert "JOB_RCLONE_COPY_M3" in script
    assert "status.json" in script
    assert "summary.json" in script
    assert "verification.json" in script
    assert "rclone-copy.log" in script
    assert "rclone-check.log" in script
    assert "systemctl status" in script