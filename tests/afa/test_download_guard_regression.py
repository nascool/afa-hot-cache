from afa.core.config import LaptopStoragePolicy


def test_laptop_denies_251_gb_model_and_allows_1_mb_metadata():
    policy = LaptopStoragePolicy()
    assert policy.permits_external_download(251 * 1024 ** 3, is_model=True) is False
    assert policy.permits_external_download(1 * 1024 ** 2, is_model=False) is True
