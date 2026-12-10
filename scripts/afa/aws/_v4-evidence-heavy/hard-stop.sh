#!/bin/bash
# Hard-stop v3 — session-time based (from EC2 wall-clock RUNNING, not cron install).
# Provider-level via stop-controller (single authoritative STOP).
# Graceful T-30/T-10/T-5 warnings.

set -euo pipefail

[ -f /etc/afa/vision.env ] && source /etc/afa/vision.env

MAX_SESSION_HOURS="${MAX_SESSION_HOURS:-6}"
SESSION_FILE="/var/afa/session-start.json"
STATE_DIR="/var/afa"
WARN_MARKER_30="$STATE_DIR/warned-30"
WARN_MARKER_10="$STATE_DIR/warned-10"
WARN_MARKER_5="$STATE_DIR/warned-5"

install_cron() {
    cat > /etc/cron.d/afa-hard-stop <<EOF
* * * * * root /var/afa/hard-stop.sh check >> /var/log/afa-hardstop.log 2>&1
EOF
    echo "[hard-stop] cron installed"
}

log() { echo "[hard-stop $(date -Iseconds)] $*"; }

check() {
    if [ ! -f "$SESSION_FILE" ]; then
        log "ERROR: session-start.json missing — session-init.service should have run at boot"
        # Fail-closed: if we can't compute session, we can't guarantee safety
        bash /var/afa/stop-controller.sh trigger "session_file_missing_fail_closed"
        return
    fi

    SESSION_START=$(jq -r '.session_start_utc' "$SESSION_FILE")
    START_EPOCH=$(date -d "$SESSION_START" +%s)
    NOW_EPOCH=$(date +%s)
    ELAPSED_MIN=$(( (NOW_EPOCH - START_EPOCH) / 60 ))
    MAX_MIN=$((MAX_SESSION_HOURS * 60))
    REMAIN_MIN=$((MAX_MIN - ELAPSED_MIN))

    # Graceful warnings
    if [ "$REMAIN_MIN" -le 30 ] && [ "$REMAIN_MIN" -gt 10 ] && [ ! -f "$WARN_MARKER_30" ]; then
        log "T-30min warning (elapsed=${ELAPSED_MIN}min)"
        touch "$WARN_MARKER_30"
        put_metric "SessionWarning" 30
    fi
    if [ "$REMAIN_MIN" -le 10 ] && [ "$REMAIN_MIN" -gt 5 ] && [ ! -f "$WARN_MARKER_10" ]; then
        log "T-10min warning"
        touch "$WARN_MARKER_10"
        put_metric "SessionWarning" 10
    fi
    if [ "$REMAIN_MIN" -le 5 ] && [ "$REMAIN_MIN" -gt 0 ] && [ ! -f "$WARN_MARKER_5" ]; then
        log "T-5min: suspend new inference"
        touch "$WARN_MARKER_5"
        put_metric "SessionWarning" 5
        systemctl stop afa-vision.service 2>/dev/null || true
    fi

    if [ "$ELAPSED_MIN" -ge "$MAX_MIN" ]; then
        log "SESSION MAX REACHED (${ELAPSED_MIN}min >= ${MAX_MIN}min) → stop-controller"
        bash /var/afa/stop-controller.sh trigger "session_time_max"
    fi
}

put_metric() {
    aws cloudwatch put-metric-data \
        --namespace AFA/Vision \
        --metric-name "$1" \
        --value "$2" 2>/dev/null || true
}

case "${1:-check}" in
    install) install_cron ;;
    check) check ;;
    *) echo "usage: $0 {install|check}"; exit 1 ;;
esac
