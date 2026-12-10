#!/bin/bash
# Usage tracker v4 — reads inference-event.jsonl (source of truth), not server logs.
# Snapshots per run_id with cumulative counters. Collector aggregates correctly.

set -euo pipefail

[ -f /etc/afa/vision.env ] && source /etc/afa/vision.env

STATE_FILE="/var/log/afa-usage.jsonl"
RUN_FILE="/var/afa/run.json"
SESSION_FILE="/var/afa/session-start.json"
EVENT_LOG="/var/log/afa/inference.jsonl"

install_cron() {
    cat > /etc/cron.d/afa-usage-tracker <<EOF
*/15 * * * * root /var/afa/usage-tracker.sh log >> /var/log/afa-usage-tracker.log 2>&1
EOF
    echo "[usage-tracker] cron installed"
}

log_snapshot() {
    RUN_ID=$(jq -r '.run_id // "unknown"' "$RUN_FILE" 2>/dev/null || echo "unknown")
    MODEL_SHA=$(jq -r '.model_sha256 // "unknown"' "$RUN_FILE" 2>/dev/null || echo "unknown")
    PROJECT_VERSION=$(jq -r '.project_version // "unknown"' "$RUN_FILE" 2>/dev/null || echo "unknown")

    INSTANCE_ID="${INSTANCE_ID:-$(curl -s http://169.254.169.254/latest/meta-data/instance-id 2>/dev/null || echo unknown)}"
    INSTANCE_TYPE="${INSTANCE_TYPE:-$(curl -s http://169.254.169.254/latest/meta-data/instance-type 2>/dev/null || echo unknown)}"
    REGION="${AWS_REGION:-$(curl -s http://169.254.169.254/latest/meta-data/placement/region 2>/dev/null || echo unknown)}"

    # Uptime from session marker (correct across stop/start)
    if [ -f "$SESSION_FILE" ]; then
        SESSION_START=$(jq -r '.session_start_utc' "$SESSION_FILE")
        BOOT_EPOCH=$(date -d "$SESSION_START" +%s)
    else
        BOOT_EPOCH=$(( $(date +%s) - $(awk '{print int($1)}' /proc/uptime) ))
    fi
    UPTIME_HOURS=$(awk "BEGIN {printf \"%.3f\", ($(date +%s) - $BOOT_EPOCH)/3600}")

    # System metrics (right now)
    CPU_PCT=$(top -bn1 | awk '/^%Cpu/ {print 100 - $8; exit}' 2>/dev/null || echo "0")
    MEM_TOTAL_KB=$(awk '/MemTotal/ {print $2}' /proc/meminfo)
    MEM_AVAIL_KB=$(awk '/MemAvailable/ {print $2}' /proc/meminfo)
    MEM_USED_PCT=$(awk "BEGIN {printf \"%.1f\", (($MEM_TOTAL_KB - $MEM_AVAIL_KB) * 100 / $MEM_TOTAL_KB)}")
    DISK_USED_PCT=$(df --output=pcent / | tail -1 | tr -d ' %')

    # Inference metrics FROM EVENT LOG (source of truth) — scoped to THIS run_id
    if [ -f "$EVENT_LOG" ]; then
        THIS_RUN_EVENTS=$(grep -F "\"run_id\":\"$RUN_ID\"" "$EVENT_LOG" 2>/dev/null || true)
        INFERENCE_COUNT=$(echo "$THIS_RUN_EVENTS" | grep -c '' 2>/dev/null || echo 0)
        IMAGE_COUNT=$(echo "$THIS_RUN_EVENTS" | jq -s '[.[] | select(.modality=="image")] | length' 2>/dev/null || echo 0)
        VIDEO_FRAME_COUNT=$(echo "$THIS_RUN_EVENTS" | jq -s '[.[] | select(.modality=="video")] | length' 2>/dev/null || echo 0)
        SUCCESS_COUNT=$(echo "$THIS_RUN_EVENTS" | jq -s '[.[] | select(.status=="success")] | length' 2>/dev/null || echo 0)
        FAIL_COUNT=$(echo "$THIS_RUN_EVENTS" | jq -s '[.[] | select(.status=="fail" or .status=="timeout")] | length' 2>/dev/null || echo 0)
        # True end-to-end latency percentiles from client-measured events
        LATENCY_P50=$(echo "$THIS_RUN_EVENTS" | jq -s '[.[].latency_ms] | sort | .[length/2 | floor]' 2>/dev/null || echo 0)
        LATENCY_P95=$(echo "$THIS_RUN_EVENTS" | jq -s '[.[].latency_ms] | sort | .[(length * 0.95) | floor]' 2>/dev/null || echo 0)
    else
        INFERENCE_COUNT=0; IMAGE_COUNT=0; VIDEO_FRAME_COUNT=0
        SUCCESS_COUNT=0; FAIL_COUNT=0; LATENCY_P50=0; LATENCY_P95=0
    fi

    # Push key metrics to CloudWatch
    aws cloudwatch put-metric-data --namespace AFA/Vision \
        --metric-name VisionInferenceCount --value "$INFERENCE_COUNT" --unit Count 2>/dev/null || true
    aws cloudwatch put-metric-data --namespace AFA/Vision \
        --metric-name VisionLatencyMs --value "$LATENCY_P50" --unit Milliseconds 2>/dev/null || true

    # Snapshot (per run_id — collector will take max per run then sum across runs)
    jq -nc \
        --arg ts "$(date -Iseconds)" \
        --arg run_id "$RUN_ID" \
        --arg iid "$INSTANCE_ID" \
        --arg itype "$INSTANCE_TYPE" \
        --arg region "$REGION" \
        --arg uptime "$UPTIME_HOURS" \
        --arg cpu "$CPU_PCT" \
        --arg mem "$MEM_USED_PCT" \
        --arg disk "$DISK_USED_PCT" \
        --argjson inf "$INFERENCE_COUNT" \
        --argjson img "$IMAGE_COUNT" \
        --argjson video "$VIDEO_FRAME_COUNT" \
        --argjson success "$SUCCESS_COUNT" \
        --argjson fail "$FAIL_COUNT" \
        --arg p50 "$LATENCY_P50" \
        --arg p95 "$LATENCY_P95" \
        --arg model "$MODEL_SHA" \
        --arg version "$PROJECT_VERSION" \
        '{
            snapshot_at: $ts,
            run_id: $run_id,
            instance_id: $iid,
            instance_type: $itype,
            region: $region,
            uptime_hours_cumulative: ($uptime|tonumber),
            cpu_pct: ($cpu|tonumber),
            ram_used_pct: ($mem|tonumber),
            disk_used_pct: ($disk|tonumber),
            cumulative_inferences: $inf,
            cumulative_images: $img,
            cumulative_video_frames: $video,
            cumulative_success: $success,
            cumulative_fail: $fail,
            latency_p50_ms: ($p50|tonumber),
            latency_p95_ms: ($p95|tonumber),
            model_sha256: $model,
            project_version: $version
        }' >> "$STATE_FILE"

    # Secret sweep before Drive sync (also uploaded to S3 by stop-controller at end)
    if bash /var/afa/secret-sweep.sh "$STATE_FILE" >/dev/null 2>&1; then
        rclone copy "$STATE_FILE" MODELSTORE_DRIVE:AFA/afa-evidence-vision-proto/logs/ 2>/dev/null || true
    fi
}

case "${1:-log}" in
    install) install_cron ;;
    log) log_snapshot ;;
    *) echo "usage: $0 {install|log}"; exit 1 ;;
esac
