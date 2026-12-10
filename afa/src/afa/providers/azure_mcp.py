"""Official Azure MCP transport with fail-closed read-only AFA policy."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
import hashlib
import json
import os
import queue
import subprocess
import threading
from typing import Any, Callable, Iterable, Mapping, Sequence

from afa.core.ids import new_id
from afa.storage.secrets import redact_secrets

OFFICIAL_SERVER = "official-azure-mcp"
OFFICIAL_PACKAGE = "@azure/mcp"
COMPACT_CAPABILITIES = {
    "azure.subscription.inspect": "subscription",
    "azure.quota.inspect": "quota",
    "azure.compute.inspect": "compute",
    "azure.price.inspect": "pricing",
    "azure.resource.inspect": "group",
}


class AzureMcpHealth(StrEnum):
    AVAILABLE_AUTHENTICATED = "AVAILABLE_AUTHENTICATED"
    AVAILABLE_UNAUTHENTICATED = "AVAILABLE_UNAUTHENTICATED"
    SERVER_UNAVAILABLE = "SERVER_UNAVAILABLE"
    AUTHORIZATION_FAILED = "AUTHORIZATION_FAILED"
    DEGRADED = "DEGRADED"


class AzureMcpPolicyError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def schema_hash(tools: Iterable[Mapping[str, Any]]) -> str:
    canonical = json.dumps(list(tools), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def namespace_for(tool: Mapping[str, Any]) -> str:
    name = str(tool.get("name", ""))
    for prefix in ("azmcp_", "azure_"):
        if name.startswith(prefix):
            name = name[len(prefix):]
            break
    return name.split("_", 1)[0] if name else "unknown"


def inventory_entry(tool: Mapping[str, Any]) -> dict[str, Any]:
    annotations = dict(tool.get("annotations") or {})
    schema = dict(tool.get("inputSchema") or {})
    properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    return {
        "tool_name": tool.get("name"),
        "namespace": namespace_for(tool),
        "read_only_annotation": annotations.get("readOnlyHint"),
        "destructive_annotation": annotations.get("destructiveHint"),
        "secret_annotation": annotations.get("secretHint", annotations.get("sensitiveHint")),
        "parameters": sorted(properties),
        "required_parameters": sorted(schema.get("required") or []),
        "available": True,
    }


class AzureMcpPolicy:
    """Second read-only layer independent from the server's --read-only flag."""

    def __init__(self, tools: Iterable[Mapping[str, Any]], allowed_tools: Iterable[str] = ()):
        self.tools = {str(tool["name"]): dict(tool) for tool in tools if tool.get("name")}
        self.allowed_tools = frozenset(str(name) for name in allowed_tools)

    def validate(self, tool_name: str, arguments: Mapping[str, Any] | None = None) -> None:
        tool = self.tools.get(tool_name)
        if tool is None:
            raise AzureMcpPolicyError("TOOL_NOT_FOUND", f"MCP tool not advertised: {tool_name}")
        if tool_name not in self.allowed_tools:
            raise AzureMcpPolicyError("DENIED_BEFORE_CALL", f"Tool is outside the AFA allowlist: {tool_name}")
        arguments = dict(arguments or {})
        if arguments.get("learn") is True and set(arguments) <= {"intent", "learn"}:
            return
        annotations = tool.get("annotations") or {}
        if annotations.get("destructiveHint") is True or annotations.get("readOnlyHint") is not True:
            raise AzureMcpPolicyError("DENIED_BEFORE_CALL", f"Tool is not explicitly read-only: {tool_name}")


class StdioMcpClient:
    """Minimal newline-delimited JSON-RPC client for deterministic MCP discovery."""

    def __init__(self, command: Sequence[str], environment: Mapping[str, str] | None = None, timeout: float = 30):
        self.command = tuple(command)
        self.environment = dict(environment or {})
        self.timeout = timeout
        self._next_id = 1
        self._responses: queue.Queue[dict[str, Any]] = queue.Queue()
        self._stderr: list[str] = []
        self._process: subprocess.Popen[str] | None = None

    @property
    def diagnostic(self) -> str:
        return str(redact_secrets("".join(self._stderr)))[-4000:]

    def start(self) -> dict[str, Any]:
        env = os.environ.copy()
        env.update(self.environment)
        self._process = subprocess.Popen(
            list(self.command), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", bufsize=1, env=env,
        )
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()
        result = self.request("initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "afa-azure-mcp-discovery", "version": "1.0.0"},
        })
        self.notify("notifications/initialized", {})
        return result

    def _read_stdout(self) -> None:
        assert self._process and self._process.stdout
        for line in self._process.stdout:
            line = line.strip()
            if line.startswith("{"):
                try:
                    self._responses.put(json.loads(line))
                except json.JSONDecodeError:
                    pass

    def _read_stderr(self) -> None:
        assert self._process and self._process.stderr
        for line in self._process.stderr:
            self._stderr.append(line)

    def _send(self, payload: Mapping[str, Any]) -> None:
        if not self._process or not self._process.stdin:
            raise RuntimeError("MCP server is not started")
        self._process.stdin.write(json.dumps(payload, separators=(",", ":")) + "\n")
        self._process.stdin.flush()

    def notify(self, method: str, params: Mapping[str, Any]) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": dict(params)})

    def request(self, method: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        request_id = self._next_id
        self._next_id += 1
        self._send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": dict(params or {})})
        deadline = datetime.now().timestamp() + self.timeout
        while datetime.now().timestamp() < deadline:
            try:
                message = self._responses.get(timeout=max(0.05, deadline - datetime.now().timestamp()))
            except queue.Empty as exc:
                raise TimeoutError(f"MCP request timed out: {method}") from exc
            if message.get("id") != request_id:
                continue
            if "error" in message:
                raise RuntimeError(str(redact_secrets(message["error"])))
            return dict(message.get("result") or {})
        raise TimeoutError(f"MCP request timed out: {method}")

    def list_tools(self) -> list[dict[str, Any]]:
        tools: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            result = self.request("tools/list", {"cursor": cursor} if cursor else {})
            tools.extend(dict(tool) for tool in result.get("tools", []))
            cursor = result.get("nextCursor")
            if not cursor:
                return tools

    def call_tool(self, name: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        return self.request("tools/call", {"name": name, "arguments": dict(arguments)})

    def close(self) -> None:
        if self._process and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()


@dataclass(slots=True)
class AzureMcpAdapter:
    client: Any
    policy: AzureMcpPolicy
    normalizers: Mapping[str, Callable[[Any], dict[str, Any]]] | None = None

    def health(self) -> AzureMcpHealth:
        try:
            self.client.list_tools()
        except (FileNotFoundError, OSError):
            return AzureMcpHealth.SERVER_UNAVAILABLE
        except PermissionError:
            return AzureMcpHealth.AUTHORIZATION_FAILED
        except Exception as exc:
            diagnostic = str(exc).lower()
            if any(marker in diagnostic for marker in ("credential", "login", "authentication", "unauthorized")):
                return AzureMcpHealth.AVAILABLE_UNAUTHENTICATED
            return AzureMcpHealth.DEGRADED
        return AzureMcpHealth.AVAILABLE_AUTHENTICATED

    def invoke(self, namespace: str, tool: str, arguments: Mapping[str, Any] | None = None) -> dict[str, Any]:
        arguments = dict(arguments or {})
        self.policy.validate(tool, arguments)
        started = utc_now()
        raw = self.client.call_tool(tool, arguments)
        finished = utc_now()
        redacted = redact_secrets(raw)
        digest = hashlib.sha256(json.dumps(redacted, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        normalizer = (self.normalizers or {}).get(namespace, lambda value: value if isinstance(value, dict) else {"value": value})
        return {
            "tool_run_id": new_id("TRUN"), "provider": "azure", "transport": "mcp",
            "server": OFFICIAL_SERVER, "namespace": namespace, "tool": tool,
            "started_at": started, "finished_at": finished, "status": "PASS",
            "raw_result_artifact": new_id("ART"), "raw_result_sha256": digest,
            "normalized_result": normalizer(redacted), "evidence_class": "OBSERVED",
        }

    def inspect(self, capability: str, tool: str, arguments: Mapping[str, Any] | None = None) -> dict[str, Any]:
        namespace = COMPACT_CAPABILITIES.get(capability)
        if namespace is None:
            raise AzureMcpPolicyError("CAPABILITY_NOT_EXPOSED", f"Unknown compact Azure capability: {capability}")
        return self.invoke(namespace, tool, arguments)
