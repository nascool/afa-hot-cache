"""Generic Linux bootstrap contract without remote execution in P1."""

from typing import Any

from afa.providers.base import ComputeProvider


class GenericLinuxProvider(ComputeProvider):
    def __init__(self, observed_profile: dict[str, Any] | None = None):
        self.observed_profile = observed_profile

    def probe(self) -> dict[str, Any]:
        return self.observed_profile or {"status": "UNKNOWN", "reason": "runtime probe required"}

    def plan(self, **kwargs: Any) -> dict[str, Any]:
        return {"status": "PLAN_ONLY", "bootstrap": "REMOTE_PROBE_REQUIRED"}

    def prepare(self, **kwargs: Any) -> None:
        raise PermissionError("remote preparation is forbidden in P1")

    def status(self) -> dict[str, str]:
        return {"status": "UNKNOWN" if self.observed_profile is None else "OBSERVED"}

    def evacuate(self, **kwargs: Any) -> dict[str, str]:
        return {"status": "PROVIDER_SPECIFIC_ACTION_REQUIRED"}
