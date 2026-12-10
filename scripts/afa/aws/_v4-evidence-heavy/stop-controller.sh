#!/bin/bash
# Single authoritative STOP controller. All stop triggers route here.
# Flow: stop workload → flush evidence → provider action (stop/terminate).
# Idempotent (only stops once via lock file).

set -euo pipefail

[ -f /etc/afa/vision.env ] && source /etc/afa/vision.env

LOCK="/var/afa/stop-in-progress.lock"
STATE_DIR="/var/afa"
STOP_LOG="/var/log/afa-stop.log"

log() { echo "[stop-controller $(date -Iseconds)] $*" | tee -a "$STOP_LOG"; }

acquire_lock() {
    if [ -f "$LOCK" ]; then
        log "stop already in progress (lock exists), exiting"
        exit 0
    fi
    touch "$LOCK"
}

trigger() {
    REASON="${1:-manual}"
    acquire_lock

    RUN_ID=$(jq -r '.run_id // "unknown"' /var/afa/run.json 2>/dev/null || echo "unknown")
    POLICY="${HARD_STOP_POLICY:-terminate}"

    log "REASON=$REASON RUN_ID=$RUN_ID POLICY=$POLICY"

    # 1. Stop workload (suspend new inference immediately)
    log "step 1/3: suspend afa-vision.service"
    systemctl stop afa-vision.service 2>&1 | tee -a "$STOP_LOG" || true

    # 2. Flush evidence (secret-swept)
    log "step 2/3: flush evidence"
    if [ -n "${EVIDENCE_BUCKET:-}" ]; then
        for f in /var/log/afa-usage.jsonl /var/log/afa-stop.log /var/log/afa-cost-guard.log \
                 /var/log/afa-hardstop.log /var/afa/refuter_verdict.json; do
            [ -f "$f" ] || continue
            if bash /var/afa/secret-sweep.sh "$f" >/dev/null 2>&1; then
                aws s3 cp "$f" "s3://${EVIDENCE_BUCKET}/final/${RUN_ID}-$(basename $f)" 2>&1 | tee -a "$STOP_LOG" || true
            else
                log "  secret detected in $f — uploading redacted marker only"
                aws s3 cp "${f}.redacted" "s3://${EVIDENCE_BUCKET}/final/${RUN_ID}-$(basename $f).redacted" 2>&1 | tee -a "$STOP_LOG" || true
            fi
        done
        # Also write stop reason
        jq -n --arg reason "$REASON" --arg run "$RUN_ID" --arg host "$(hostname)" --arg policy "$POLICY" \
            '{stopped_at: (now|todate), reason: $reason, run_id: $run, host: $host, policy: $policy}' | \
            aws s3 cp - "s3://${EVIDENCE_BUCKET}/final/${RUN_ID}-stop-reason.json" 2>&1 | tee -a "$STOP_LOG" || true
    else
        log "  WARNING: EVIDENCE_BUCKET not set — evidence not uploaded"
    fi

    # 3. Provider action (never guest shutdown)
    log "step 3/3: provider action: $POLICY"
    INSTANCE_ID_LIVE=$(curl -s http://169.254.169.254/latest/meta-data/instance-id)
    REGION_LIVE=$(curl -s http://169.254.169.254/latest/meta-data/placement/region)

    case "$POLICY" in
        terminate)
            aws ec2 terminate-instances --instance-ids "$INSTANCE_ID_LIVE" --region "$REGION_LIVE" 2>&1 | tee -a "$STOP_LOG"
            ;;
        stop)
            aws ec2 stop-instances --instance-ids "$INSTANCE_ID_LIVE" --region "$REGION_LIVE" 2>&1 | tee -a "$STOP_LOG"
            ;;
        *)
            log "unknown policy '$POLICY' — defaulting to terminate"
            aws ec2 terminate-instances --instance-ids "$INSTANCE_ID_LIVE" --region "$REGION_LIVE" 2>&1 | tee -a "$STOP_LOG"
            ;;
    esac

    log "DONE"
}

case "${1:-trigger}" in
    trigger) trigger "${2:-manual}" ;;
    *) echo "usage: $0 trigger <reason>"; exit 1 ;;
esac
