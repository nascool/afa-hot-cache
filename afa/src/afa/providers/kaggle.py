"""Profile-only Kaggle provider. P1 never starts Kaggle compute."""

from typing import Any

from afa.providers.base import ComputeProvider
from .profiles import kaggle_profiles


class KaggleProfileProvider(ComputeProvider):
    def __init__(self, profile_name: str):
        profiles = kaggle_profiles()
        if profile_name not in profiles:
            raise KeyError(profile_name)
        self.profile_name = profile_name
        self.profile = profiles[profile_name]

    def probe(self) -> dict[str, Any]:
        return {"status": "PROFILE_METADATA_ONLY", "profile": self.profile, "runtime_reprobe_required": True}

    def plan(self, **kwargs: Any) -> dict[str, Any]:
        return {"status": "PLAN_ONLY", "profile_name": self.profile_name, "compute_start": False}

    def prepare(self, **kwargs: Any) -> None:
        raise PermissionError("Kaggle compute start is forbidden in P1")

    def status(self) -> dict[str, str]:
        return {"status": "NOT_STARTED"}

    def evacuate(self, **kwargs: Any) -> dict[str, str]:
        return {"status": "NOT_RUNNING"}

