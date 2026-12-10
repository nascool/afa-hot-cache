"""Compute-specific storage safety policies."""

from dataclasses import dataclass
from enum import StrEnum


class StorageEnvironment(StrEnum):
    LAPTOP = "LAPTOP"
    AZURE = "AZURE"
    KAGGLE = "KAGGLE"
    GENERIC_GPU = "GENERIC_GPU"


@dataclass(frozen=True, slots=True)
class StoragePolicy:
    environment: StorageEnvironment
    models_allowed: bool
    large_artifacts_allowed: bool
    max_external_download_bytes: int | None = None


@dataclass(frozen=True, slots=True)
class LaptopStoragePolicy:
    allow_large_model_download: bool = False
    max_external_download_bytes: int = 52_428_800
    models_allowed: bool = False
    large_artifacts_allowed: bool = False

    def permits_external_download(self, size_bytes: int, *, is_model: bool = False) -> bool:
        if size_bytes < 0:
            raise ValueError("size_bytes must be non-negative")
        if is_model and not self.models_allowed:
            return False
        return size_bytes <= self.max_external_download_bytes


STORAGE_POLICIES = {
    StorageEnvironment.LAPTOP: StoragePolicy(StorageEnvironment.LAPTOP, False, False, 52_428_800),
    StorageEnvironment.AZURE: StoragePolicy(StorageEnvironment.AZURE, True, True),
    StorageEnvironment.KAGGLE: StoragePolicy(StorageEnvironment.KAGGLE, True, True),
    StorageEnvironment.GENERIC_GPU: StoragePolicy(StorageEnvironment.GENERIC_GPU, True, True),
}

