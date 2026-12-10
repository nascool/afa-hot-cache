import inspect

import pytest

from afa.providers.azure import AzureProvider, PolicyViolation
from afa.providers.base import ComputeProvider
from afa.providers.generic_linux import GenericLinuxProvider
from afa.providers.kaggle import KaggleProfileProvider
from afa.providers.local_windows import LocalWindowsProvider


def test_provider_contract_has_required_lifecycle_methods():
    assert set(ComputeProvider.__abstractmethods__) == {"probe", "plan", "prepare", "status", "evacuate"}
    for provider in (LocalWindowsProvider(), GenericLinuxProvider(), KaggleProfileProvider("KAGGLE_CPU")):
        assert isinstance(provider, ComputeProvider)
        assert provider.plan()["status"] in {"LOCAL_CONTROL_PLANE", "PLAN_ONLY"}


def test_p1_providers_refuse_mutating_prepare():
    with pytest.raises(PermissionError):
        GenericLinuxProvider().prepare()
    with pytest.raises(PermissionError):
        KaggleProfileProvider("KAGGLE_CPU").prepare()
    with pytest.raises(PolicyViolation):
        AzureProvider().prepare()

