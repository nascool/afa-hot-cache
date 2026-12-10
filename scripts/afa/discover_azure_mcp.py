"""Discover official Azure MCP schemas without calling Azure resource tools."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "afa" / "src"))

from afa.providers.azure_mcp import AzureMcpAdapter, AzureMcpPolicy, StdioMcpClient, inventory_entry, schema_hash  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--npx", required=True)
    parser.add_argument("--version", default="3.0.0-beta.39")
    parser.add_argument("--mode", choices=("namespace", "all"), default="namespace")
    parser.add_argument("--learn", action="store_true")
    parser.add_argument("--output", default=str(ROOT / "reports" / "afa" / "P2A_MCP_TOOL_INVENTORY.json"))
    args = parser.parse_args()
    command = [args.npx, "-y", f"@azure/mcp@{args.version}", "server", "start", "--mode", args.mode, "--read-only"]
    environment = {
        "AZURE_SUBSCRIPTION_ID": os.environ.get("AZURE_SUBSCRIPTION_ID", ""),
        "NPM_CONFIG_PREFIX": r"C:\Program Files\nodejs",
        "NPM_CONFIG_CACHE": os.environ.get("NPM_CONFIG_CACHE", str(Path.home() / "AppData" / "Local" / "npm-cache")),
        "AZURE_MCP_COLLECT_TELEMETRY": "false",
    }
    client = StdioMcpClient(command, environment=environment, timeout=90)
    try:
        initialize = client.start()
        try:
            tools = client.list_tools()
        except Exception as exc:
            raise RuntimeError(f"Azure MCP tools/list failed: {exc}; diagnostic={client.diagnostic}") from exc
        entries = sorted((inventory_entry(tool) for tool in tools), key=lambda item: str(item["tool_name"]))
        learn_results = []
        if args.learn:
            names = {str(tool.get("name")) for tool in tools}
            learn_tools = sorted(names & {"compute", "quota", "pricing"})
            adapter = AzureMcpAdapter(client, AzureMcpPolicy(tools, allowed_tools=learn_tools))
            for name in learn_tools:
                learn_results.append(adapter.invoke(name, name, {
                    "intent": "Enumerate available read-only commands and their parameters",
                    "learn": True,
                }))
        payload = {
            "task_id": "AFA-P2A-MCP-001",
            "timestamp_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "server": "official-azure-mcp", "package": "@azure/mcp", "version": args.version,
            "transport": "stdio", "read_only": True, "server_mode": args.mode,
            "server_info": initialize.get("serverInfo"), "protocol_version": initialize.get("protocolVersion"),
            "tool_schema_hash": schema_hash(tools), "tool_count": len(entries), "tools": entries,
            "learn_results": learn_results,
            "diagnostic": client.diagnostic,
        }
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps({"output": str(output), "tool_count": len(entries), "schema_hash": payload["tool_schema_hash"]}))
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
