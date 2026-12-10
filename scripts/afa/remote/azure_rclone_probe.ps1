param(
    [string]$ResourceGroup = "rg-afa-m3-lab",
    [string]$VmName = "afa-m3-chief-01"
)

$azCli = "C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin\az.cmd"
if (-not (Test-Path $azCli)) {
    throw "Azure CLI not found at $azCli"
}

$tempScript = [System.IO.Path]::ChangeExtension([System.IO.Path]::GetTempFileName(), '.sh')
$scriptBody = @'
echo "=== RCLONE ==="
command -v rclone || true
echo "=== RCLONE CONFIG ==="
test -f "$HOME/.config/rclone/rclone.conf" && echo CONFIG_PRESENT || echo CONFIG_NOT_FOUND
echo "=== MOUNTS ==="
mount | grep -Ei "rclone|drive|google" || true
echo "=== AFA PATHS ==="
find /afa /mnt /opt /srv -maxdepth 2 -type d 2>/dev/null | grep -Ei "drive|rclone" | head -50 || true
'@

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
