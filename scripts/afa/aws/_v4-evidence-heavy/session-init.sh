#!/bin/bash
# Session marker — resets EVERY EC2 boot (survives stop/start cycle).
# Installed as systemd oneshot service so it runs on every start.
# Session = wall-clock time since EC2 entered RUNNING state.

set -euo pipefail

SESSION_FILE="/var/afa/session-start.json"

# Get EC2 launch/start time from instance metadata
# IMDSv1 shows current uptime; better: use pending-time via boot marker
BOOT_ISO=$(date -Iseconds)
UPTIME_SECS=$(awk '{print int($1)}' /proc/uptime)
BOOT_EPOCH=$(( $(date +%s) - UPTIME_SECS ))
BOOT_UTC=$(date -u -d "@$BOOT_EPOCH" -Iseconds)

INSTANCE_ID=$(curl -s http://169.254.169.254/latest/meta-data/instance-id 2>/dev/null || echo "unknown")

jq -n \
    --arg session_start_utc "$BOOT_UTC" \
    --arg session_start_local "$BOOT_ISO" \
    --arg iid "$INSTANCE_ID" \
    --argjson uptime_secs_at_init "$UPTIME_SECS" \
    '{
        session_start_utc: $session_start_utc,
        session_start_local: $session_start_local,
        instance_id: $iid,
        uptime_secs_at_init: $uptime_secs_at_init,
        note: "session = wall-clock since EC2 RUNNING; reset every start/stop cycle"
    }' > "$SESSION_FILE"

echo "[session-init] session_start_utc=$BOOT_UTC iid=$INSTANCE_ID"

# Also install systemd service so this runs on every boot
if [ "${1:-}" = "install" ]; then
    cat > /etc/systemd/system/afa-session-init.service <<EOF
[Unit]
Description=AFA Session Init (marks start of EC2 RUNNING window)
After=network-online.target

[Service]
Type=oneshot
ExecStart=/var/afa/session-init.sh
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload
    systemctl enable afa-session-init.service
    echo "[session-init] systemd installed"
fi
