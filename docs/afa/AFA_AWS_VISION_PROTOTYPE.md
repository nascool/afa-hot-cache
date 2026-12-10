# AFA AWS Vision Prototype — Spec v5 (plug-and-play)

**Purpose**: Prove MiniCPM-V-2.6 runs on AWS r6i.2xlarge. Nothing more.

## Scope

- Bootstrap: install deps + build llama.cpp (pinned) + hydrate model from Drive + start server
- Safety: systemd timer auto-terminates instance after 6h (provider-level)
- Endpoint: http://<public-ip>:8080 (llama.cpp server)

## NOT in scope (moved to `_v4-evidence-heavy/`)

- Refuter 5-gate validation
- Per-request event logging
- Usage aggregation / quota evidence collector
- Secret sweep
- Immutable run.json
- Cost guard, stop controller, session init
- CloudWatch dashboard, S3 evidence bucket

Rationale: user selected "plug and play" mode. Guardrail-heavy version preserved in `_v4-evidence-heavy/` for future evidence-driven quota escalation.

## Files (active)

- `scripts/afa/aws/user-data-minicpm.sh` — single self-contained bootstrap

## What's needed on Drive

At `MODELSTORE_DRIVE:AFA/modelstore/vision-prototype/`:
- `minicpm-v-2.6-q4.gguf` (~5 GB)
- `minicpm-v-2.6-mmproj.gguf` (~1 GB)

## Launch (manual for now)

```powershell
$RCLONE_CONF_B64 = [Convert]::ToBase64String(
    [IO.File]::ReadAllBytes("$env:APPDATA\rclone\rclone.conf"))

# Prep user-data with env vars
$userData = @"
#!/bin/bash
export RCLONE_CONF_B64='$RCLONE_CONF_B64'
export MAX_SESSION_HOURS=6
$(Get-Content scripts/afa/aws/user-data-minicpm.sh -Raw)
"@

$b64UserData = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($userData))

python -m awscli ec2 run-instances `
  --image-id ami-040dc3b259ece28c6 `
  --instance-type r6i.2xlarge `
  --key-name afa-m3-key `
  --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=30,VolumeType=gp3}' `
  --iam-instance-profile Name=afa-ec2-terminate-self `
  --user-data $b64UserData `
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=afa-vision-proto}]'
```

## IAM role prerequisite

Instance needs `ec2:TerminateInstances` on itself (for auto-terminate at 6h). Create instance profile `afa-ec2-terminate-self` with policy:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": "ec2:TerminateInstances",
    "Resource": "*",
    "Condition": {"StringEquals": {"ec2:ResourceTag/Name": "afa-vision-proto"}}
  }]
}
```

## Monitoring (manual)

```bash
ssh -i afa-m3-key.pem ubuntu@<public-ip>
tail -f /var/log/afa-bootstrap.log        # bootstrap progress
journalctl -u afa-vision -f               # server logs
curl http://localhost:8080/health          # health check
```

## Cost estimate

- r6i.2xlarge on-demand: $0.504/hr
- 6h max session: ~$3
- $100 credit = ~200 sessions
