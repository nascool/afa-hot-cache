param(
    [Parameter(Mandatory = $true)]
    [string]$ConfigPath,
    [string]$ResourceGroup = "rg-afa-m3-lab",
    [string]$VmName = "afa-m3-chief-01",
    [string]$RemoteConfigPath = "/root/.config/rclone/rclone.conf"
)

$azCli = "C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin\az.cmd"
if (-not (Test-Path $azCli)) {
    throw "Azure CLI not found at $azCli"
}

$resolvedConfigPath = Resolve-Path $ConfigPath -ErrorAction Stop
$configText = [System.IO.File]::ReadAllText($resolvedConfigPath)
$normalizedConfigText = $configText -replace "`r`n", "`n"
$normalizedConfigBytes = [System.Text.Encoding]::UTF8.GetBytes($normalizedConfigText)
$configB64 = [Convert]::ToBase64String($normalizedConfigBytes)
$remoteDir = [System.IO.Path]::GetDirectoryName($RemoteConfigPath).Replace('\', '/')

$tempScript = [System.IO.Path]::ChangeExtension([System.IO.Path]::GetTempFileName(), '.sh')
$scriptBody = @"
set -eu
REMOTE_DIR='$remoteDir'
REMOTE_CONFIG='$RemoteConfigPath'
mkdir -p "`$REMOTE_DIR"
umask 077
cat > /tmp/afa_rclone_config.b64 <<'RCLONE_B64'
$configB64
RCLONE_B64
base64 -d /tmp/afa_rclone_config.b64 > "`$REMOTE_CONFIG"
chmod 600 "`$REMOTE_CONFIG"
rm -f /tmp/afa_rclone_config.b64
echo 'RCLONE_CONFIG_STAGED'
echo "REMOTE_CONFIG=`$REMOTE_CONFIG"
echo 'RCLONE_CONFIG_CONTENT=REDACTED'
rclone listremotes || true
"@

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
