#!/usr/bin/env bash
set -euo pipefail

RG="${RG:-rg-afa-m3-lab}"
VM="${VM:-afa-m3-chief-01}"

az vm run-command invoke \
  -g "$RG" \
  -n "$VM" \
  --command-id RunShellScript \
  --scripts 'set -e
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
rclone listremotes || true

echo
echo "=== DRIVE STATUS ==="
echo "RCLONE_READY=YES"
echo "OAUTH_CONFIGURED=NO"
echo "UPLOAD=NOT_RUN"
echo "MODEL_TRANSFER=NOT_RUN"
echo "DELETE=NOT_RUN"
echo
echo "NEXT=CONFIGURE_MODELSTORE_OAUTH"' \
  --query "value[0].message" \
  -o tsv