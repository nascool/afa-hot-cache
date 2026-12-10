#!/bin/bash
# Quota evidence collector v4 — CORRECT aggregation.
# Rule: per run_id take MAX (cumulative), then SUM across runs.
# Refuter passes counted from verdict JSON contents (not object count).

set -euo pipefail

DATE=$(date +%Y%m%d)
OUT_DIR="reports/aws"
OUT_JSON="$OUT_DIR/quota-evidence-${DATE}.json"
OUT_MD="$OUT_DIR/quota-evidence-${DATE}.md"
BUCKET_FILE=".afa-evidence-bucket"

mkdir -p "$OUT_DIR"

if [ ! -f "$BUCKET_FILE" ]; then
    echo "ERROR: .afa-evidence-bucket missing. Run s3-setup.sh first."
    exit 1
fi

BUCKET=$(cat "$BUCKET_FILE")
REGION="${AWS_DEFAULT_REGION:-us-east-1}"

echo "[collect] Pulling usage snapshots from S3..."
mkdir -p /tmp/afa-logs /tmp/afa-refuter /tmp/afa-runs
aws s3 sync "s3://$BUCKET/logs/" /tmp/afa-logs/ --quiet
aws s3 sync "s3://$BUCKET/refuter/" /tmp/afa-refuter/ --quiet
aws s3 sync "s3://$BUCKET/runs/" /tmp/afa-runs/ --quiet
aws s3 sync "s3://$BUCKET/final/" /tmp/afa-logs/final/ --quiet 2>/dev/null || true

# --- CORRECT aggregation: per run_id → max, then sum across runs ---
# Snapshots are cumulative within a run; take max per run then sum across runs.
ALL_SNAPSHOTS=$(cat /tmp/afa-logs/*.jsonl /tmp/afa-logs/final/*.jsonl 2>/dev/null | grep -v '^$' || echo '')

if [ -z "$ALL_SNAPSHOTS" ]; then
    echo "[collect] WARNING: no snapshots found — evidence bundle will be empty"
    TOTAL_INSTANCE_HOURS=0
    TOTAL_INFERENCES=0
    TOTAL_IMAGES=0
    TOTAL_VIDEO_FRAMES=0
    TOTAL_SUCCESS=0
    TOTAL_FAIL=0
    UNIQUE_RUNS=0
    UNIQUE_INSTANCES=0
    LATENCY_P50_AVG=0
    LATENCY_P95_AVG=0
else
    TOTAL_INSTANCE_HOURS=$(echo "$ALL_SNAPSHOTS" | jq -s '
        group_by(.run_id) | map(map(.uptime_hours_cumulative) | max) | add // 0')
    TOTAL_INFERENCES=$(echo "$ALL_SNAPSHOTS" | jq -s '
        group_by(.run_id) | map(map(.cumulative_inferences) | max) | add // 0')
    TOTAL_IMAGES=$(echo "$ALL_SNAPSHOTS" | jq -s '
        group_by(.run_id) | map(map(.cumulative_images) | max) | add // 0')
    TOTAL_VIDEO_FRAMES=$(echo "$ALL_SNAPSHOTS" | jq -s '
        group_by(.run_id) | map(map(.cumulative_video_frames) | max) | add // 0')
    TOTAL_SUCCESS=$(echo "$ALL_SNAPSHOTS" | jq -s '
        group_by(.run_id) | map(map(.cumulative_success) | max) | add // 0')
    TOTAL_FAIL=$(echo "$ALL_SNAPSHOTS" | jq -s '
        group_by(.run_id) | map(map(.cumulative_fail) | max) | add // 0')
    UNIQUE_RUNS=$(echo "$ALL_SNAPSHOTS" | jq -s 'map(.run_id) | unique | length')
    UNIQUE_INSTANCES=$(echo "$ALL_SNAPSHOTS" | jq -s 'map(.instance_id) | unique | length')
    # Latency: avg of the last-snapshot p50/p95 per run
    LATENCY_P50_AVG=$(echo "$ALL_SNAPSHOTS" | jq -s '
        group_by(.run_id) | map(.[-1].latency_p50_ms) | (add / length) // 0')
    LATENCY_P95_AVG=$(echo "$ALL_SNAPSHOTS" | jq -s '
        group_by(.run_id) | map(.[-1].latency_p95_ms) | (add / length) // 0')
fi

# --- Refuter: count PASS verdicts by reading verdict field ---
REFUTER_TOTAL=$(ls /tmp/afa-refuter/*.json 2>/dev/null | wc -l)
REFUTER_PASSES=0
REFUTER_FAILS=0
for f in /tmp/afa-refuter/*.json; do
    [ -f "$f" ] || continue
    V=$(jq -r '.verdict // ""' "$f" 2>/dev/null || echo "")
    case "$V" in
        PASS) REFUTER_PASSES=$((REFUTER_PASSES + 1)) ;;
        FAIL) REFUTER_FAILS=$((REFUTER_FAILS + 1)) ;;
    esac
done

# --- Cost Explorer (evidence only, may be "unavailable") ---
COST_RAW=$(aws ce get-cost-and-usage \
    --time-period Start=$(date -d '30 days ago' +%Y-%m-%d),End=$(date +%Y-%m-%d) \
    --granularity DAILY --metrics UnblendedCost 2>/dev/null || echo '{}')

# --- JSON output (machine) ---
jq -n \
    --arg date "$DATE" \
    --arg region "$REGION" \
    --argjson hours "$TOTAL_INSTANCE_HOURS" \
    --argjson inferences "$TOTAL_INFERENCES" \
    --argjson images "$TOTAL_IMAGES" \
    --argjson frames "$TOTAL_VIDEO_FRAMES" \
    --argjson success "$TOTAL_SUCCESS" \
    --argjson fail "$TOTAL_FAIL" \
    --argjson p50 "$LATENCY_P50_AVG" \
    --argjson p95 "$LATENCY_P95_AVG" \
    --argjson runs "$UNIQUE_RUNS" \
    --argjson insts "$UNIQUE_INSTANCES" \
    --argjson refuter_total "$REFUTER_TOTAL" \
    --argjson refuter_pass "$REFUTER_PASSES" \
    --argjson refuter_fail "$REFUTER_FAILS" \
    --argjson cost "$COST_RAW" \
    '{
        collected_at: (now | todate),
        report_date: $date,
        region: $region,
        aws_usage: {
            total_instance_hours: $hours,
            total_inferences: $inferences,
            total_images_processed: $images,
            total_video_frames: $frames,
            successful_inferences: $success,
            failed_inferences: $fail,
            latency_p50_ms_avg_across_runs: $p50,
            latency_p95_ms_avg_across_runs: $p95,
            unique_runs: $runs,
            unique_instances: $insts,
            refuter_verdicts: {
                total: $refuter_total,
                pass: $refuter_pass,
                fail: $refuter_fail
            }
        },
        cost_explorer_evidence: $cost,
        aggregation_method: "per run_id take max (cumulative snapshot), then sum across runs",
        quota_requested: {
            standard_ondemand_vcpu: {current: 8, requested: 32},
            gpu_ondemand_vcpu: {current: 0, requested: 16}
        }
    }' > "$OUT_JSON"

# --- Markdown output (evidence-honest language, not marketing) ---
cat > "$OUT_MD" <<EOF
# AWS EC2 Quota Increase — Evidence Bundle

**Report Date**: $DATE
**Region**: $REGION

## Validated Workload (Prototype Phase)

Non-idle AI vision workload prototype (MiniCPM-V-2.6), with measured per-request image inference, immutable per-run provenance, Refuter validation on every run, and sustained EC2 usage. Requesting quota expansion to continue validation toward production deployment.

## Measured Evidence

| Metric | Value |
|--------|-------|
| Total instance hours | $TOTAL_INSTANCE_HOURS |
| Total inferences | $TOTAL_INFERENCES |
| Total images processed | $TOTAL_IMAGES |
| Total video frames | $TOTAL_VIDEO_FRAMES |
| Successful inferences | $TOTAL_SUCCESS |
| Failed inferences | $TOTAL_FAIL |
| Latency p50 (avg ms across runs) | $LATENCY_P50_AVG |
| Latency p95 (avg ms across runs) | $LATENCY_P95_AVG |
| Unique runs (immutable run_id) | $UNIQUE_RUNS |
| Unique instances launched | $UNIQUE_INSTANCES |
| Refuter verdicts total | $REFUTER_TOTAL |
| Refuter verdicts PASS | $REFUTER_PASSES |
| Refuter verdicts FAIL | $REFUTER_FAILS |

## Aggregation Method

Per \`run_id\`, take the max of cumulative snapshot counters. Then sum across runs. This avoids inflating totals by double-counting snapshots within a single run.

## Adopted AWS Services

- EC2 (r6i.2xlarge, sustained workload)
- S3 (private bucket, 30-day lifecycle)
- CloudWatch (custom metric emitter from client-side events)
- Lambda (companion API)
- Budgets (cost guardrail)
- Cost Explorer (evidence only)

## Requested Increases

| Quota | Current | Requested | Purpose |
|-------|---------|-----------|---------|
| Standard On-Demand vCPU | 8 | 32 | r6i.4xlarge (128 GB RAM) for larger vision models |
| GPU (G/VT) On-Demand vCPU | 0 | 16 | g5.2xlarge for GPU-accelerated validation |

## Evidence Provenance

- Every run has immutable \`run_id\` + model \`sha256\` + \`mmproj sha256\` + \`llama.cpp\` pinned commit + timestamp
- Inference metrics come from per-request event log written by client/refuter (\`inference.jsonl\`) — NOT scraped from server access log
- Logs archived to private S3 bucket with 30-day lifecycle
- Secret sweep applied to every file before upload (no credentials in evidence)
- Refuter Gate on every session: 5 checks (health, manifest-verified model, semantic anchor, vision path discrimination, latency sanity)
EOF

echo "[collect] JSON: $OUT_JSON"
echo "[collect] Markdown (for case body): $OUT_MD"
echo ""
echo "=== Summary ==="
jq '.aws_usage' "$OUT_JSON"
