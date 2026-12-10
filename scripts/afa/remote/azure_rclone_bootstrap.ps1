param(
    [string]$ResourceGroup = "rg-afa-m3-lab",
  [string]$VmName = "afa-m3-chief-01",
  [string]$Remote = "MODELSTORE_DRIVE"
)

$azCli = "C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin\az.cmd"
if (-not (Test-Path $azCli)) {
    throw "Azure CLI not found at $azCli"
}

$tempScript = [System.IO.Path]::ChangeExtension([System.IO.Path]::GetTempFileName(), '.sh')
$scriptBody = @'
set -e
REMOTE="__REMOTE__"
CONFIG_PATH="/root/.config/rclone/rclone.conf"
echo "=== AFA DRIVE BOOTSTRAP ==="

if command -v rclone >/dev/null 2>&1; then
  echo "RCLONE_ALREADY_INSTALLED"
else
  echo "INSTALLING_RCLONE"
  sudo -v
  curl https://rclone.org/install.sh | sudo bash
fi

echo
echo "=== RCLONE VERSION ==="
rclone version | head -5

echo
echo "=== CONFIG LOCATION ==="
rclone config file

echo
echo "=== CURRENT REMOTES ==="
REMOTES=$(rclone listremotes || true)
printf '%s\n' "$REMOTES"

CONFIG_PRESENT=NO
REMOTE_PRESENT=NO
TOKEN_PRESENT=NO

if [ -f "$CONFIG_PATH" ]; then
  CONFIG_PRESENT=YES
fi

if printf '%s\n' "$REMOTES" | grep -qx "${REMOTE}:"; then
  REMOTE_PRESENT=YES
fi

if [ "$CONFIG_PRESENT" = "YES" ] && tr -d '\r' < "$CONFIG_PATH" | awk -v section="[${REMOTE}]" '
  $0 == section { in_section = 1; next }
  in_section && /^\[/ { exit }
  in_section && /^token[[:space:]]*=/ { found = 1; exit }
  END { exit(found ? 0 : 1) }
'; then
  TOKEN_PRESENT=YES
fi

echo
echo "=== DRIVE STATUS ==="
echo "RCLONE_READY=YES"
echo "CONFIG_PRESENT=$CONFIG_PRESENT"
echo "REMOTE_PRESENT=$REMOTE_PRESENT"
echo "TOKEN_PRESENT=$TOKEN_PRESENT"
if [ "$REMOTE_PRESENT" = "YES" ] && [ "$TOKEN_PRESENT" = "YES" ]; then
  echo "OAUTH_CONFIGURED=YES"
else
  echo "OAUTH_CONFIGURED=NO"
fi
echo "UPLOAD=NOT_RUN"
echo "MODEL_TRANSFER=NOT_RUN"
echo "DELETE=NOT_RUN"
echo
if [ "$REMOTE_PRESENT" = "YES" ] && [ "$TOKEN_PRESENT" = "YES" ]; then
  echo "NEXT=READY_FOR_TRANSFER_OR_PROOF"
else
  echo "NEXT=CONFIGURE_MODELSTORE_OAUTH"
fi
'@

$scriptBody = $scriptBody.Replace('__REMOTE__', $Remote)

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
