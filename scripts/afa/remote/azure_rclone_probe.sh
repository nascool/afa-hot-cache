#!/usr/bin/env bash
set -euo pipefail

RG="${RG:-rg-afa-m3-lab}"
VM="${VM:-afa-m3-chief-01}"

az vm run-command invoke \
  -g "$RG" \
  -n "$VM" \
  --command-id RunShellScript \
  --scripts 'echo "=== RCLONE ==="; command -v rclone || true; echo "=== RCLONE CONFIG ==="; test -f "$HOME/.config/rclone/rclone.conf" && echo CONFIG_PRESENT || echo CONFIG_NOT_FOUND; echo "=== MOUNTS ==="; mount | grep -Ei "rclone|drive|google" || true; echo "=== AFA PATHS ==="; find /afa /mnt /opt /srv -maxdepth 2 -type d 2>/dev/null | grep -Ei "drive|rclone" | head -50 || true' \
  --query "value[0].message" \
  -o tsv