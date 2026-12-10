"""Compute observation providers."""

from .base import ComputeProbe, ComputeProvider
from .azure_mcp import AzureMcpAdapter, AzureMcpHealth, AzureMcpPolicy, StdioMcpClient
from .local_windows import LocalWindowsComputeProbe, LocalWindowsProvider

__all__ = [
    "AzureMcpAdapter", "AzureMcpHealth", "AzureMcpPolicy", "StdioMcpClient",
    "ComputeProbe", "ComputeProvider", "LocalWindowsComputeProbe", "LocalWindowsProvider",
]
