"""Read-only Windows compute observation."""

from datetime import datetime, timezone
import os
import platform
from pathlib import Path
import shutil
import socket
import subprocess

from afa.core.models import AcceleratorProfile, ComputeProfile, DiskProfile
from afa.providers.base import ComputeProbe
from afa.providers.base import ComputeProvider


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class LocalWindowsComputeProbe(ComputeProbe):
    def probe(self) -> ComputeProfile:
        evidence = ["python:platform.uname", "python:socket.gethostname"]
        cpu_physical = None
        cpu_logical = os.cpu_count()
        ram_total = None
        disks: list[DiskProfile] = []
        try:
            import psutil  # type: ignore
            cpu_physical = psutil.cpu_count(logical=False)
            cpu_logical = psutil.cpu_count(logical=True)
            ram_total = int(psutil.virtual_memory().total)
            seen: set[str] = set()
            for partition in psutil.disk_partitions(all=False):
                if partition.mountpoint in seen:
                    continue
                seen.add(partition.mountpoint)
                try:
                    usage = psutil.disk_usage(partition.mountpoint)
                except (OSError, PermissionError):
                    continue
                disks.append(DiskProfile(partition.mountpoint, int(usage.total), int(usage.free), partition.fstype or None, partition.device or None))
            evidence.append("python:psutil")
        except ImportError:
            anchor = Path.cwd().anchor or "C:\\"
            usage = shutil.disk_usage(anchor)
            disks.append(DiskProfile(anchor, usage.total, usage.free))
            evidence.append("python:shutil.disk_usage")
        return ComputeProfile(
            provider="local_windows", hostname=socket.gethostname(), os_name=platform.system(),
            os_version=platform.version(), architecture=platform.machine(), cpu_physical=cpu_physical,
            cpu_logical=cpu_logical, ram_total_bytes=ram_total, accelerators=self._probe_nvidia(),
            disks=disks, internet_status="UNKNOWN", observed_at=_utc_now(), evidence=evidence,
        )

    @staticmethod
    def _probe_nvidia() -> list[AcceleratorProfile]:
        command = ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"]
        try:
            completed = subprocess.run(command, capture_output=True, text=True, timeout=5, check=False)
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
            return [AcceleratorProfile("GPU", "NVIDIA", None, "NOT_DETECTED", evidence=[f"nvidia-smi unavailable: {type(exc).__name__}"])]
        if completed.returncode != 0 or not completed.stdout.strip():
            return [AcceleratorProfile("GPU", "NVIDIA", None, "NOT_DETECTED", evidence=[f"nvidia-smi exit_code={completed.returncode}"])]
        result = []
        for line in completed.stdout.splitlines():
            name, _, memory_mib = line.partition(",")
            try:
                memory_bytes = int(memory_mib.strip()) * 1024 * 1024
            except ValueError:
                memory_bytes = None
            result.append(AcceleratorProfile("GPU", "NVIDIA", name.strip() or None, "DETECTED", memory_bytes, ["nvidia-smi query-gpu"]))
        return result


class LocalWindowsProvider(ComputeProvider):
    def __init__(self):
        self._probe = LocalWindowsComputeProbe()

    def probe(self) -> ComputeProfile:
        return self._probe.probe()

    def plan(self, **kwargs: object) -> dict[str, object]:
        return {"status": "LOCAL_CONTROL_PLANE", "changes": []}

    def prepare(self, **kwargs: object) -> dict[str, object]:
        return {"status": "ALREADY_LOCAL", "changes": []}

    def status(self) -> dict[str, str]:
        return {"status": "AVAILABLE"}

    def evacuate(self, **kwargs: object) -> dict[str, str]:
        return {"status": "NOT_APPLICABLE"}
