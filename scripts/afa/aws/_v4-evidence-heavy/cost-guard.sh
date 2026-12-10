#!/bin/bash
# Cost guard v3 — TIME is primary safety, cost is secondary evidence.
# Daily/weekly hours measured from EC2 uptime (not cron count).
# Cost Explorer result is EVIDENCE only, never allowed to imply "$0 = safe".

set -euo pipefail

[ -f /etc/afa/vision.env ] && source /etc/afa/vision.env

MAX_DAILY_HOURS="${MAX_DAILY_HOURS:-8}"
MAX_WEEKLY_HOURS="${MAX_WEEKLY_HOURS:-30}"
MAX_WEEKLY_SPEND_USD="${MAX_WEEKLY_SPEND_USD:-20}"

STATE_DIR="/var/afa/cost-guard"
mkdir -p "$STATE_DIR"

# Per-day cumulative uptime file: appends 15-min ticks of EC2 wall-clock running.
DAILY_STATE="$STATE_DIR/daily-hours-$(date +%Y%m%d).state"
WEEKLY_STATE="$STATE_DIR/weekly-hours-$(date +%Y-W%V).state"

install_cron() {
    cat > /etc/cron.d/afa-cost-guard <<EOF
*/15 * * * * root /var/afa/cost-guard.sh check >> /var/log/afa-cost-guard.log 2>&1
EOF
    echo "[cost-guard] cron installed"
}

log() { echo "[cost-guard $(date -Iseconds)] $*"; }

check() {
    BREACH=""

    # ── Primary: TIME-based (from actual EC2 uptime, not cron count) ──
    # Read this session's uptime and add to daily/weekly totals atomically
    UPTIME_SECS=$(awk '{print int($1)}' /proc/uptime)
    UPTIME_HOURS=$(awk "BEGIN {printf \"%.3f\", $UPTIME_SECS / 3600}")

    # Store CURRENT session uptime (overwrites; represents this session only)
    echo "$UPTIME_HOURS" > "$STATE_DIR/session-uptime-hours"

    # Sum with prior sessions' uptime today (recorded at session end)
    PRIOR_DAILY_HOURS=$(cat "$DAILY_STATE" 2>/dev/null || echo "0")
    DAILY_TOTAL=$(awk "BEGIN {printf \"%.3f\", $PRIOR_DAILY_HOURS + $UPTIME_HOURS}")

    PRIOR_WEEKLY_HOURS=$(cat "$WEEKLY_STATE" 2>/dev/null || echo "0")
    WEEKLY_TOTAL=$(awk "BEGIN {printf \"%.3f\", $PRIOR_WEEKLY_HOURS + $UPTIME_HOURS}")

    if awk "BEGIN {exit !($DAILY_TOTAL >= $MAX_DAILY_HOURS)}"; then
        BREACH="$BREACH daily_hours=${DAILY_TOTAL}>=${MAX_DAILY_HOURS}"
    fi
    if awk "BEGIN {exit !($WEEKLY_TOTAL >= $MAX_WEEKLY_HOURS)}"; then
        BREACH="$BREACH weekly_hours=${WEEKLY_TOTAL}>=${MAX_WEEKLY_HOURS}"
    fi

    # ── Secondary: Cost Explorer as EVIDENCE only ──
    # If API fails, log the failure but do NOT infer "$0 = safe".
    # Cost Explorer NEVER counts as a hard safety switch.
    WEEK_START=$(date -d 'monday this week' +%Y-%m-%d 2>/dev/null || date +%Y-%m-%d)
    WEEK_END=$(date +%Y-%m-%d)
    COST_RAW=$(aws ce get-cost-and-usage \
        --time-period "Start=$WEEK_START,End=$WEEK_END" \
        --granularity DAILY --metrics UnblendedCost 2>&1) || COST_API_ERROR=1

    if [ "${COST_API_ERROR:-0}" -eq 1 ]; then
        log "COST_API_UNAVAILABLE (evidence-only, does not affect safety decision)"
        WEEKLY_SPEND="unavailable"
    else
        WEEKLY_SPEND=$(echo "$COST_RAW" | jq -r '[.ResultsByTime[].Total.UnblendedCost.Amount // "0" | tonumber] | add' 2>/dev/null || echo "unavailable")
        # Only enforce if we got a real number
        if [ "$WEEKLY_SPEND" != "unavailable" ] && awk "BEGIN {exit !($WEEKLY_SPEND >= $MAX_WEEKLY_SPEND_USD)}"; then
            BREACH="$BREACH weekly_spend=\$${WEEKLY_SPEND}>=\$${MAX_WEEKLY_SPEND_USD}"
        fi
    fi

    if [ -n "$BREACH" ]; then
        log "BREACH:$BREACH → stop-controller"
        bash /var/afa/stop-controller.sh trigger "cost_guard:${BREACH// /|}"
    else
        log "OK daily=${DAILY_TOTAL}h weekly=${WEEKLY_TOTAL}h spend=\$${WEEKLY_SPEND}"
    fi
}

# On session end, persist this session's uptime to daily/weekly cumulative files
persist_session() {
    UPTIME_HOURS=$(cat "$STATE_DIR/session-uptime-hours" 2>/dev/null || echo "0")
    PRIOR_DAILY=$(cat "$DAILY_STATE" 2>/dev/null || echo "0")
    PRIOR_WEEKLY=$(cat "$WEEKLY_STATE" 2>/dev/null || echo "0")
    awk "BEGIN {printf \"%.3f\", $PRIOR_DAILY + $UPTIME_HOURS}" > "$DAILY_STATE"
    awk "BEGIN {printf \"%.3f\", $PRIOR_WEEKLY + $UPTIME_HOURS}" > "$WEEKLY_STATE"
    log "session persisted: +${UPTIME_HOURS}h → daily=$(cat $DAILY_STATE)h weekly=$(cat $WEEKLY_STATE)h"
}

case "${1:-check}" in
    install) install_cron ;;
    check) check ;;
    persist) persist_session ;;
    *) echo "usage: $0 {install|check|persist}"; exit 1 ;;
esac
