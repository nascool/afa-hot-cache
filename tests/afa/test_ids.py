import re

import pytest

from afa.core.config import LaptopStoragePolicy, STORAGE_POLICIES, StorageEnvironment
from afa.core.ids import SUPPORTED_KINDS, new_id


def test_ids_are_unique_prefixed_and_utc_sortable():
    identifiers = [new_id("TASK") for _ in range(100)]
    assert len(set(identifiers)) == 100
    assert all(re.fullmatch(r"TASK_\d{8}T\d{12}Z_[0-9A-F]{6}", value) for value in identifiers)
    assert all(value.startswith("TASK_") for value in identifiers)


def test_all_supported_kinds_and_invalid_kind():
    assert all(new_id(kind).startswith(f"{kind}_") for kind in SUPPORTED_KINDS)
    with pytest.raises(ValueError):
        new_id("NOPE")


def test_laptop_storage_guard_blocks_models_and_large_downloads():
    policy = LaptopStoragePolicy()
    assert policy.allow_large_model_download is False
    assert policy.max_external_download_bytes == 52_428_800
    assert policy.permits_external_download(1024) is True
    assert policy.permits_external_download(52_428_801) is False
    assert policy.permits_external_download(1024, is_model=True) is False
    assert STORAGE_POLICIES[StorageEnvironment.LAPTOP].models_allowed is False
    assert STORAGE_POLICIES[StorageEnvironment.AZURE].models_allowed is True

