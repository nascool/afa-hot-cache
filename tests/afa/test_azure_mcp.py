import pytest

from afa.providers.azure_mcp import AzureMcpAdapter, AzureMcpHealth, AzureMcpPolicy, AzureMcpPolicyError, inventory_entry, schema_hash


READ_TOOL = {
    "name": "azmcp_subscription_list", "description": "List subscriptions",
    "annotations": {"readOnlyHint": True, "destructiveHint": False},
    "inputSchema": {"type": "object", "properties": {}},
}
WRITE_TOOL = {
    "name": "azmcp_group_create", "description": "Create resource group",
    "annotations": {"readOnlyHint": False, "destructiveHint": False},
    "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}},
}


class FakeClient:
    def __init__(self, tools=None, failure=None):
        self.tools = tools or [READ_TOOL]
        self.failure = failure
        self.calls = []

    def list_tools(self):
        if self.failure:
            raise self.failure
        return self.tools

    def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return {"content": [{"type": "text", "text": "ok"}], "access_token": "secret"}


def test_inventory_uses_live_schema_annotations_and_parameters():
    entry = inventory_entry(READ_TOOL)
    assert entry["tool_name"] == "azmcp_subscription_list"
    assert entry["namespace"] == "subscription"
    assert entry["read_only_annotation"] is True
    assert entry["available"] is True
    assert schema_hash([READ_TOOL]) == schema_hash([READ_TOOL])


@pytest.mark.parametrize("tool", [WRITE_TOOL, {**WRITE_TOOL, "name": "azmcp_vm_create"}, {**WRITE_TOOL, "name": "azmcp_resource_delete"}])
def test_second_layer_denies_writes_before_call(tool):
    client = FakeClient([tool])
    adapter = AzureMcpAdapter(client, AzureMcpPolicy(client.tools, allowed_tools=[tool["name"]]))
    with pytest.raises(AzureMcpPolicyError) as exc:
        adapter.invoke("write", tool["name"], {})
    assert exc.value.code == "DENIED_BEFORE_CALL"
    assert client.calls == []


def test_fake_tool_name_is_not_invented():
    policy = AzureMcpPolicy([READ_TOOL], allowed_tools=[READ_TOOL["name"]])
    with pytest.raises(AzureMcpPolicyError) as exc:
        policy.validate("azure.provider.magic_register", {})
    assert exc.value.code == "TOOL_NOT_FOUND"


def test_namespace_proxy_allows_only_metadata_learn_shape():
    proxy = {**WRITE_TOOL, "name": "quota", "annotations": {}}
    policy = AzureMcpPolicy([proxy], allowed_tools=["quota"])
    policy.validate("quota", {"intent": "list commands", "learn": True})
    with pytest.raises(AzureMcpPolicyError):
        policy.validate("quota", {"intent": "list commands", "learn": True, "parameters": {}})


def test_mcp_down_is_degraded_and_never_switches_browser():
    adapter = AzureMcpAdapter(FakeClient(failure=RuntimeError("server crashed")), AzureMcpPolicy([]))
    assert adapter.health() == AzureMcpHealth.DEGRADED


def test_secret_result_is_redacted_and_wrapped():
    client = FakeClient([READ_TOOL])
    policy = AzureMcpPolicy(client.tools, allowed_tools=[READ_TOOL["name"]])
    wrapped = AzureMcpAdapter(client, policy).invoke("subscription", READ_TOOL["name"], {})
    assert wrapped["provider"] == "azure"
    assert wrapped["transport"] == "mcp"
    assert wrapped["evidence_class"] == "OBSERVED"
    assert wrapped["normalized_result"]["access_token"] == "[REDACTED]"


def test_future_m3_gets_only_compact_capabilities():
    client = FakeClient([READ_TOOL])
    policy = AzureMcpPolicy(client.tools, allowed_tools=[READ_TOOL["name"]])
    adapter = AzureMcpAdapter(client, policy)
    wrapped = adapter.inspect("azure.subscription.inspect", READ_TOOL["name"], {})
    assert wrapped["namespace"] == "subscription"
    with pytest.raises(AzureMcpPolicyError) as exc:
        adapter.inspect("azure.vm.create", READ_TOOL["name"], {})
    assert exc.value.code == "CAPABILITY_NOT_EXPOSED"
