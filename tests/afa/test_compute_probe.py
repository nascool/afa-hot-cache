from afa.providers.local_windows import LocalWindowsComputeProbe


def test_local_windows_compute_probe_returns_observed_profile():
    profile = LocalWindowsComputeProbe().probe()
    assert profile.provider == "local_windows"
    assert profile.hostname
    assert profile.os_name
    assert profile.os_version
    assert profile.architecture
    assert profile.cpu_logical is None or profile.cpu_logical > 0
    assert profile.ram_total_bytes is None or profile.ram_total_bytes > 0
    assert profile.disks
    assert all(disk.total_bytes >= disk.free_bytes >= 0 for disk in profile.disks)
    assert profile.accelerators
    assert all(accelerator.status in {"DETECTED", "NOT_DETECTED", "UNKNOWN"} for accelerator in profile.accelerators)
    assert profile.internet_status == "UNKNOWN"
    assert profile.observed_at.endswith("Z")
    assert profile.evidence

