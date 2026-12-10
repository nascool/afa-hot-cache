"""Generic compute-probe contract."""

from abc import ABC, abstractmethod
from typing import Any
from afa.core.models import ComputeProfile


class ComputeProbe(ABC):
    @abstractmethod
    def probe(self) -> ComputeProfile:
        """Observe a compute host without changing it."""


class ComputeProvider(ABC):
    """Provider lifecycle boundary consumed by the provider-neutral core."""

    @abstractmethod
    def probe(self) -> Any: ...

    @abstractmethod
    def plan(self, **kwargs: Any) -> Any: ...

    @abstractmethod
    def prepare(self, **kwargs: Any) -> Any: ...

    @abstractmethod
    def status(self) -> Any: ...

    @abstractmethod
    def evacuate(self, **kwargs: Any) -> Any: ...
