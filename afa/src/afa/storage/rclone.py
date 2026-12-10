"""Verified rclone-backed DurableStore without FUSE mounts."""

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any, Sequence

from .base import DurableStore
from .secrets import rclone_config_from_environment, redact_secrets


class RcloneError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class RcloneResult:
    returncode: int
    stdout: str
    stderr: str


class RcloneRunner:
    def run(self, command: Sequence[str]) -> RcloneResult:
        completed = subprocess.run(list(command), capture_output=True, text=True, timeout=300, check=False)
        return RcloneResult(completed.returncode, completed.stdout, completed.stderr)


def detect_rclone() -> dict[str, Any]:
    executable = shutil.which("rclone")
    if not executable:
        return {"status": "RCLONE_NOT_INSTALLED", "executable": None}
    completed = subprocess.run([executable, "version"], capture_output=True, text=True, timeout=10, check=False)
    return {
        "status": "AVAILABLE" if completed.returncode == 0 else "ERROR",
        "executable": executable,
        "diagnostic": redact_secrets(completed.stderr),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class RcloneDurableStore(DurableStore):
    def __init__(self, remote: str, root: str, *, runner: RcloneRunner | Any | None = None,
                 environment: dict[str, str] | None = None, executable: str = "rclone"):
        if not remote or ":" in remote:
            raise ValueError("remote must be a configured rclone remote name without ':'")
        self.remote = remote
        self.root = root.strip("/\\")
        self.runner = runner or RcloneRunner()
        self.environment = environment
        self.executable = executable

    def _remote_path(self, key: str) -> str:
        normalized = key.replace("\\", "/").strip("/")
        if not normalized or any(part in {"", ".", ".."} for part in normalized.split("/")):
            raise ValueError("invalid durable-store key")
        prefix = f"{self.root}/" if self.root else ""
        return f"{self.remote}:{prefix}{normalized}"

    def _run(self, arguments: list[str]) -> RcloneResult:
        with rclone_config_from_environment(self.environment) as config:
            command = [self.executable, *arguments]
            if config is not None:
                command.extend(["--config", str(config)])
            result = self.runner.run(command)
        if result.returncode != 0:
            raise RcloneError(redact_secrets(result.stderr))
        return result

    def put(self, key: str, source: bytes | Path) -> str:
        with tempfile.TemporaryDirectory(prefix="afa-rclone-put-") as temporary_dir:
            if isinstance(source, bytes):
                local = Path(temporary_dir) / "payload"
                local.write_bytes(source)
            else:
                local = Path(source)
            expected_hash = _sha256(local)
            self._run(["copyto", str(local), self._remote_path(key)])
            if not self.verify(key, expected_hash):
                raise RcloneError("remote verification failed after copyto")
        return key

    def get(self, key: str, destination: Path | None = None) -> bytes | Path:
        if destination is not None:
            destination.parent.mkdir(parents=True, exist_ok=True)
            self._run(["copyto", self._remote_path(key), str(destination)])
            return destination
        with tempfile.TemporaryDirectory(prefix="afa-rclone-get-") as temporary_dir:
            local = Path(temporary_dir) / "payload"
            self._run(["copyto", self._remote_path(key), str(local)])
            return local.read_bytes()

    def exists(self, key: str) -> bool:
        try:
            result = self._run(["lsjson", self._remote_path(key)])
        except RcloneError:
            return False
        payload = json.loads(result.stdout or "[]")
        return bool(payload) if isinstance(payload, list) else bool(payload)

    def verify(self, key: str, expected_sha256: str) -> bool:
        try:
            result = self._run(["hashsum", "SHA-256", self._remote_path(key)])
        except RcloneError:
            return False
        first = (result.stdout.strip().split() or [""])[0].lower()
        return first == expected_sha256.lower()

    def list(self, prefix: str = "") -> list[str]:
        target = self._remote_path(prefix) if prefix else f"{self.remote}:{self.root}"
        result = self._run(["lsjson", target, "--recursive", "--files-only"])
        payload = json.loads(result.stdout or "[]")
        return sorted(item["Path"] for item in payload if item.get("Path"))
