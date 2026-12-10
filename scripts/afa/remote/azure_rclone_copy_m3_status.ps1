param(
    [string]$ResourceGroup = "rg-afa-m3-lab",
    [string]$VmName = "afa-m3-chief-01",
    [string]$JobId = "",
    [string]$JobPrefix = "JOB_RCLONE_COPY_M3"
)

$azCli = "C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin\az.cmd"
if (-not (Test-Path $azCli)) {
    throw "Azure CLI not found at $azCli"
}

$tempScript = [System.IO.Path]::ChangeExtension([System.IO.Path]::GetTempFileName(), '.sh')
$scriptBody = @'
set -eu

JOB_ID="__JOB_ID__"
JOB_PREFIX="__JOB_PREFIX__"

if [ -n "$JOB_ID" ]; then
  JOB_ROOT="/var/lib/afa/jobs/$JOB_ID"
else
  JOB_ROOT=$(ls -1dt /var/lib/afa/jobs/${JOB_PREFIX}_* 2>/dev/null | head -1)
fi

if [ -z "$JOB_ROOT" ] || [ ! -d "$JOB_ROOT" ]; then
  echo "JOB_ROOT_NOT_FOUND"
  exit 2
fi

STATUS_JSON="$JOB_ROOT/status.json"
SUMMARY_JSON="$JOB_ROOT/summary.json"
VERIFY_JSON="$JOB_ROOT/verification.json"
COPY_LOG="$JOB_ROOT/rclone-copy.log"
CHECK_LOG="$JOB_ROOT/rclone-check.log"

echo "JOB_ROOT=$JOB_ROOT"

if [ -f "$STATUS_JSON" ]; then
  echo '=== STATUS JSON ==='
  cat "$STATUS_JSON"
fi

if [ -f "$SUMMARY_JSON" ]; then
  echo '=== SUMMARY JSON ==='
  cat "$SUMMARY_JSON"
fi

if [ -f "$VERIFY_JSON" ]; then
  echo '=== VERIFICATION JSON ==='
  cat "$VERIFY_JSON"
fi

UNIT_NAME=$(python3 - "$STATUS_JSON" <<'PY'
import json
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
if path.is_file():
    with path.open(encoding="utf-8") as handle:
        print(json.load(handle).get("unit_name", ""))
PY
)

if [ -n "$UNIT_NAME" ]; then
  echo '=== SYSTEMD STATUS ==='
  systemctl status "$UNIT_NAME" --no-pager -l | sed -n '1,40p' || true
fi

if [ -f "$COPY_LOG" ]; then
  echo '=== COPY LOG TAIL ==='
  tail -n 40 "$COPY_LOG"
fi

if [ -f "$CHECK_LOG" ]; then
  echo '=== CHECK LOG TAIL ==='
  tail -n 40 "$CHECK_LOG"
fi
'@

$scriptBody = $scriptBody.Replace('__JOB_ID__', $JobId)
$scriptBody = $scriptBody.Replace('__JOB_PREFIX__', $JobPrefix)

Set-Content -Path $tempScript -Value $scriptBody -Encoding ascii

try {
    & $azCli vm run-command invoke `
        -g $ResourceGroup `
        -n $VmName `
        --command-id RunShellScript `
        --scripts "@$tempScript" `
        --query "value[0].message" `
        -o tsv
}
finally {
    Remove-Item $tempScript -ErrorAction SilentlyContinue
}