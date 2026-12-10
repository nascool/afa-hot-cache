#!/bin/bash
# Refuter Gate v2 — manifest-based + semantic anchor validation.
# Server MUST already be running before this is called (see user-data-minicpm.sh).
# 5 gates: G1 health, G2 manifest-verified model, G3 semantic anchor, G4 vision discrimination, G5 latency sanity.

set -euo pipefail

[ -f /etc/afa/vision.env ] && source /etc/afa/vision.env

VERDICT_FILE="/var/afa/refuter_verdict.json"
LOG="/var/log/afa-refuter.log"
MODEL_DIR="/var/afa/models"
MANIFEST="$MODEL_DIR/manifest.json"
TEST_IMG="$MODEL_DIR/test-image.jpg"
: > "$LOG"

log() { echo "[$(date -Iseconds)] $*" | tee -a "$LOG"; }

# ── G1: health = 200 and server ready ──
G1_HEALTH=false
if HEALTH=$(curl -sf http://127.0.0.1:8080/health 2>/dev/null) && \
   echo "$HEALTH" | grep -q '"status":"ok"'; then
    G1_HEALTH=true
fi
log "G1 health=$G1_HEALTH"

# ── G2: model + mmproj checksums match manifest (source of truth) ──
# cache-warmup already validated; here we ONLY read its verified state (do not re-hash 5GB).
G2_MANIFEST=false
WARMUP_VERIFY="$MODEL_DIR/.warmup-verified"
if [ -f "$WARMUP_VERIFY" ] && [ -f "$MANIFEST" ]; then
    EXPECTED_MODEL_SHA=$(jq -r '.files[] | select(.role=="model") | .sha256' "$MANIFEST")
    EXPECTED_MMPROJ_SHA=$(jq -r '.files[] | select(.role=="mmproj") | .sha256' "$MANIFEST")
    VERIFIED_MODEL_SHA=$(jq -r '.model_sha256 // ""' "$WARMUP_VERIFY")
    VERIFIED_MMPROJ_SHA=$(jq -r '.mmproj_sha256 // ""' "$WARMUP_VERIFY")

    if [ -n "$EXPECTED_MODEL_SHA" ] && [ "$EXPECTED_MODEL_SHA" = "$VERIFIED_MODEL_SHA" ] && \
       [ -n "$EXPECTED_MMPROJ_SHA" ] && [ "$EXPECTED_MMPROJ_SHA" = "$VERIFIED_MMPROJ_SHA" ]; then
        G2_MANIFEST=true
    fi
fi
log "G2 manifest_verified=$G2_MANIFEST"

# ── G3: semantic anchor — test image has known content, response must mention it ──
# manifest.json declares the test image's semantic anchors:
#   { "test_image": { "anchors": ["red","circle","white"], "min_anchors_matched": 2, "prompt": "..." } }
G3_SEMANTIC=false
IMG_RESPONSE=""
ANCHORS_MATCHED=0
if [ -f "$TEST_IMG" ] && [ -f "$MANIFEST" ]; then
    TEST_PROMPT=$(jq -r '.test_image.prompt' "$MANIFEST")
    ANCHORS=$(jq -r '.test_image.anchors[]' "$MANIFEST")
    MIN_MATCH=$(jq -r '.test_image.min_anchors_matched // 2' "$MANIFEST")

    TEST_IMG_B64=$(base64 -w0 "$TEST_IMG")
    IMG_RESPONSE=$(curl -sf -X POST http://127.0.0.1:8080/v1/chat/completions \
        -H "Content-Type: application/json" \
        -d "{
            \"model\": \"minicpm\",
            \"temperature\": 0,
            \"messages\": [{
                \"role\": \"user\",
                \"content\": [
                    {\"type\": \"text\", \"text\": \"$TEST_PROMPT\"},
                    {\"type\": \"image_url\", \"image_url\": {\"url\": \"data:image/jpeg;base64,$TEST_IMG_B64\"}}
                ]
            }]
        }" 2>/dev/null | jq -r '.choices[0].message.content // ""')

    RESP_LOWER=$(echo "$IMG_RESPONSE" | tr '[:upper:]' '[:lower:]')
    for anchor in $ANCHORS; do
        if echo "$RESP_LOWER" | grep -qw "$anchor"; then
            ANCHORS_MATCHED=$((ANCHORS_MATCHED + 1))
        fi
    done

    if [ "$ANCHORS_MATCHED" -ge "$MIN_MATCH" ]; then
        G3_SEMANTIC=true
    fi
fi
log "G3 semantic_anchor matched=$ANCHORS_MATCHED (need >= ${MIN_MATCH:-2})"

# ── G4: vision-vs-text discrimination — same prompt, no image, must NOT contain anchor ──
G4_VISION_PATH=false
TEXT_ONLY_RESPONSE=""
TEXT_ANCHORS_MATCHED=0
if [ "$G3_SEMANTIC" = "true" ]; then
    TEXT_ONLY_RESPONSE=$(curl -sf -X POST http://127.0.0.1:8080/v1/chat/completions \
        -H "Content-Type: application/json" \
        -d "{
            \"model\": \"minicpm\",
            \"temperature\": 0,
            \"messages\": [{
                \"role\": \"user\",
                \"content\": \"$TEST_PROMPT\"
            }]
        }" 2>/dev/null | jq -r '.choices[0].message.content // ""')

    TEXT_LOWER=$(echo "$TEXT_ONLY_RESPONSE" | tr '[:upper:]' '[:lower:]')
    for anchor in $ANCHORS; do
        if echo "$TEXT_LOWER" | grep -qw "$anchor"; then
            TEXT_ANCHORS_MATCHED=$((TEXT_ANCHORS_MATCHED + 1))
        fi
    done

    # Vision path proven if: image response has anchors AND text-only lacks them
    if [ "$TEXT_ANCHORS_MATCHED" -lt "$MIN_MATCH" ]; then
        G4_VISION_PATH=true
    fi
fi
log "G4 vision_path text_anchors=$TEXT_ANCHORS_MATCHED (must be < $MIN_MATCH)"

# ── G5: latency sanity — real inference, non-empty structured JSON, latency plausible ──
G5_LATENCY=false
LATENCY_MS=0
START_MS=$(date +%s%3N)
LATENCY_RESP=$(curl -sf -X POST http://127.0.0.1:8080/v1/chat/completions \
    -H "Content-Type: application/json" \
    -d '{"model":"minicpm","messages":[{"role":"user","content":"say the word ready"}]}' 2>/dev/null || echo "{}")
END_MS=$(date +%s%3N)
LATENCY_MS=$((END_MS - START_MS))

# Verify structured response (not hardcoded string)
RESP_CONTENT=$(echo "$LATENCY_RESP" | jq -r '.choices[0].message.content // ""' 2>/dev/null || echo "")
RESP_FINISH=$(echo "$LATENCY_RESP" | jq -r '.choices[0].finish_reason // ""' 2>/dev/null || echo "")

if [ "$LATENCY_MS" -ge 200 ] && [ "$LATENCY_MS" -le 30000 ] && \
   [ -n "$RESP_CONTENT" ] && [ -n "$RESP_FINISH" ]; then
    G5_LATENCY=true
fi
log "G5 latency_ms=$LATENCY_MS finish_reason=$RESP_FINISH sane=$G5_LATENCY"

# Emit inference events (source-of-truth for usage tracker; NOT scraped from server log)
[ -x /var/afa/emit-event.sh ] && {
    bash /var/afa/emit-event.sh "image" "$($G3_SEMANTIC && echo success || echo fail)" "${LATENCY_MS:-0}" "refuter-g3" || true
    bash /var/afa/emit-event.sh "text"  "$($G5_LATENCY && echo success || echo fail)" "$LATENCY_MS" "refuter-g5" || true
}

# ── Aggregate verdict ──
ALL_PASS=false
if $G1_HEALTH && $G2_MANIFEST && $G3_SEMANTIC && $G4_VISION_PATH && $G5_LATENCY; then
    ALL_PASS=true
fi

RUN_ID=$(jq -r '.run_id // "unknown"' /var/afa/run.json 2>/dev/null || echo "unknown")

jq -n \
    --arg run_id "$RUN_ID" \
    --argjson g1 "$G1_HEALTH" \
    --argjson g2 "$G2_MANIFEST" \
    --argjson g3 "$G3_SEMANTIC" \
    --argjson g4 "$G4_VISION_PATH" \
    --argjson g5 "$G5_LATENCY" \
    --argjson pass "$ALL_PASS" \
    --arg latency "$LATENCY_MS" \
    --arg img_resp "$IMG_RESPONSE" \
    --arg text_resp "$TEXT_ONLY_RESPONSE" \
    --argjson img_matched "$ANCHORS_MATCHED" \
    --argjson text_matched "$TEXT_ANCHORS_MATCHED" \
    '{
        run_id: $run_id,
        timestamp: (now | todate),
        checks: {
            health: $g1,
            model_manifest: $g2,
            real_image_inference: $g3,
            vision_path: $g4,
            latency_sanity: $g5
        },
        evidence: {
            latency_ms: ($latency | tonumber),
            image_response_sample: $img_resp,
            text_only_response_sample: $text_resp,
            image_anchors_matched: $img_matched,
            text_anchors_matched: $text_matched
        },
        verdict: (if $pass then "PASS" else "FAIL" end)
    }' > "$VERDICT_FILE"

cat "$VERDICT_FILE"

# Secret-sweep verdict before upload
if [ -n "${EVIDENCE_BUCKET:-}" ]; then
    if bash /var/afa/secret-sweep.sh "$VERDICT_FILE" >/dev/null 2>&1; then
        aws s3 cp "$VERDICT_FILE" "s3://${EVIDENCE_BUCKET}/refuter/${RUN_ID}.json" || true
    fi
fi

$ALL_PASS && exit 0 || exit 1
