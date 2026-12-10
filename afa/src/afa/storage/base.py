"""Provider-independent durable storage interface."""

from abc import ABC, abstractmethod
from pathlib import Path


class DurableStore(ABC):
    @abstractmethod
    def put(self, key: str, source: bytes | Path) -> str: ...

    @abstractmethod
    def get(self, key: str, destination: Path | None = None) -> bytes | Path: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def verify(self, key: str, expected_sha256: str) -> bool: ...

    @abstractmethod
    def list(self, prefix: str = "") -> list[str]: ...

