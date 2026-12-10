# AFA P1 Remote Bootstrap

P1 is planning and read-only discovery only. It does not create Azure or Kaggle
compute, install cloud CLIs, upload to Drive, or download model weights.

## Azure

Supported read-only commands are limited to account discovery, location discovery,
quota usage, SKU discovery, and instance-view verification. Resource creation and
`az account set` are rejected by `AzureCommandPolicy`.

When Azure CLI is absent, the correct state is `AZURE_CLI_NOT_INSTALLED`. When it
is present but not authenticated, the correct next action is `AWAIT_USER_AZ_LOGIN`;
the agent must not start an interactive login automatically.

`reports/afa/AZURE_RESOURCE_PLAN.json` is a plan only. It cannot be executed by
the P1 implementation.

## Google Drive through rclone

The adapter uses these environment variables without committing their values:

- `AFA_DRIVE_REMOTE`
- `AFA_DRIVE_ROOT`
- `RCLONE_CONFIG`, or
- `AFA_RCLONE_CONFIG_B64`

Base64 configuration is decoded under `%TEMP%\afa-rclone\<session>\rclone.conf`,
given restrictive permissions where supported, and deleted when the operation
ends. The repository must never contain a real `rclone.conf` or OAuth credential.

P1 does not perform a real Drive write because external-write authority and
credentials were not provided. Unit tests use an in-memory fake transport.

## Kaggle

Kaggle entries are profile metadata only and must be re-probed at runtime.
`KAGGLE_T4X2` records two independent 16 GiB GPUs; it never claims one pooled
32 GiB device. The TPU M3 profile uses CPU inference and includes the 520-minute
safe-pause deadline policy.

## Stop boundary

After P1, remain stopped until an AFA-P2 task packet and exact user-approved
Azure resource plan are available.
