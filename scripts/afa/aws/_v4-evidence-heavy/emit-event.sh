#!/bin/bash
# Emit one inference event to /var/log/afa/inference.jsonl.
# Called by refuter, workload clients, benchmark scripts.
# Source of truth for evidence — never scrape server logs.

set -euo pipefail

[ -f /etc/afa/vision.env ] && source /etc/afa/vision.env

EVENT_LOG="/var/log/afa/inference.jsonl"
mkdir -p "$(dirname "$EVENT_LOG")"

# Usage: emit-event.sh <modality> <status> <latency_ms> [request_id]
#   modality: text | image | video
#   status:   success | fail | timeout
#   latency_ms: integer
#   request_id: optional; auto-generated if omitted

MODALITY="${1:?modality required}"
STATUS="${2:?status required}"
LATENCY_MS="${3:?latency_ms required}"
REQ_ID="${4:-req-$(date +%s%N)}"

RUN_ID=$(jq -r '.run_id // "unknown"' /var/afa/run.json 2>/dev/null || echo "unknown")

jq -nc \
    --arg ts "$(date -Iseconds)" \
    --arg run "$RUN_ID" \
    --arg req "$REQ_ID" \
    --arg modality "$MODALITY" \
    --arg status "$STATUS" \
    --argjson latency "$LATENCY_MS" \
    '{timestamp: $ts, run_id: $run, request_id: $req, modality: $modality, status: $status, latency_ms: $latency}' \
    >> "$EVENT_LOG"
