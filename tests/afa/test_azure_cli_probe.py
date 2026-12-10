import json

import pytest

from afa.providers.azure import (
    AzureCliProbe, AzureCommandPolicy, CommandResult, PolicyViolation,
    build_deallocate_command, build_instance_view_command, select_subscription, verify_deallocated,
)


class FakeRunner:
    def __init__(self, responses):
        self.responses = responses
        self.commands = []

    def run(self, command):
        self.commands.append(tuple(command))
        key = tuple(command[:3])
        return self.responses.get(key, CommandResult(tuple(command), 0, "{}", "", "2026-08-29T00:00:00Z"))


def result(command, payload=None, *, code=0, stderr=""):
    return CommandResult(tuple(command), code, json.dumps(payload if payload is not None else {}), stderr, "2026-08-29T00:00:00Z")


def test_azure_command_policy_allows_reads_and_blocks_writes():
    policy = AzureCommandPolicy()
    for command in (
        ["az", "account", "show", "--output", "json"],
        ["az", "vm", "list-usage", "--location", "eastus"],
        ["az", "vm", "list-skus", "--location", "eastus"],
        ["az", "vm", "get-instance-view", "--resource-group", "rg", "--name", "vm"],
    ):
        policy.validate(command)
    for command in (["az", "vm", "create"], ["az", "group", "create"], ["az", "disk", "create"], ["az", "account", "set"]):
        with pytest.raises(PolicyViolation):
            policy.validate(command)


def test_probe_reports_cli_missing_without_login_attempt():
    probe = AzureCliProbe(runner=FakeRunner({}), executable_finder=lambda _: None)
    assert probe.cli_status()["status"] == "NOT_INSTALLED"
    assert probe.account_status() == {"status": "CLI_MISSING", "next_action": "INSTALL_AZURE_CLI_EXPLICITLY"}
    assert probe.runner.commands == []


def test_authenticated_account_and_subscription_discovery_are_non_secret():
    account = {"id": "sub-1", "name": "AFA", "state": "Enabled", "tenantId": "tenant-1", "isDefault": True}
    runner = FakeRunner({
        ("az", "account", "show"): result(["az", "account", "show"], account),
        ("az", "account", "list"): result(["az", "account", "list"], [account]),
    })
    probe = AzureCliProbe(runner=runner, executable_finder=lambda _: "az")
    assert probe.account_status()["status"] == "AUTHENTICATED"
    assert probe.subscriptions() == [{
        "subscription_id": "sub-1", "subscription_name": "AFA", "state": "Enabled",
        "tenant_id": "tenant-1", "is_default": True,
    }]


def test_deallocation_is_builder_only_and_verifier_requires_exact_state():
    assert build_deallocate_command("rg", "vm")[:3] == ["az", "vm", "deallocate"]
    assert build_instance_view_command("rg", "vm")[:3] == ["az", "vm", "get-instance-view"]
    assert verify_deallocated({"instanceView": {"statuses": [{"code": "PowerState/deallocated"}]}}) is True
    assert verify_deallocated({"instanceView": {"statuses": [{"code": "PowerState/stopped"}]}}) is False


def test_subscription_selection_uses_only_unambiguous_current_default():
    subscriptions = [
        {"subscription_id": "a", "is_default": False},
        {"subscription_id": "b", "is_default": True},
    ]
    assert select_subscription(subscriptions)["subscription"]["subscription_id"] == "b"
    ambiguous = [{"subscription_id": "a", "is_default": False}, {"subscription_id": "b", "is_default": False}]
    assert select_subscription(ambiguous)["status"] == "SUBSCRIPTION_SELECTION_REQUIRED"
