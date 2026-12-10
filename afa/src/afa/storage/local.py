"""Atomic local-filesystem DurableStore for P0 tests."""

import hashlib
import os
from pathlib import Path
import shutil
import tempfile

from .base import DurableStore


class LocalDurableStore(DurableStore):
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        candidate = (self.root / key.replace("/", os.sep)).resolve()
        if candidate != self.root and self.root not in candidate.parents:
            raise ValueError("storage key escapes root")
        return candidate

    def put(self, key: str, source: bytes | Path) -> str:
        destination = self._path(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(prefix=f".{destination.name}.", dir=destination.parent)
        os.close(fd)
        temporary = Path(temporary_name)
        try:
            if isinstance(source, bytes):
                temporary.write_bytes(source)
            else:
                shutil.copyfile(Path(source), temporary)
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
        return key

    def get(self, key: str, destination: Path | None = None) -> bytes | Path:
        source = self._path(key)
        if not source.is_file():
            raise KeyError(key)
        if destination is None:
            return source.read_bytes()
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        return destination

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def verify(self, key: str, expected_sha256: str) -> bool:
        path = self._path(key)
        if not path.is_file():
            return False
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest() == expected_sha256.lower()

    def list(self, prefix: str = "") -> list[str]:
        base = self._path(prefix)
        if base.is_file():
            return [prefix.replace("\\", "/")]
        if not base.exists():
            return []
        return sorted(path.relative_to(self.root).as_posix() for path in base.rglob("*") if path.is_file())

