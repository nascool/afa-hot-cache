#!/bin/bash
# Immutable run.json — created ONCE, AFTER cache warmup PASS.
# Never contains placeholder like "not_yet_cached".
# Refuses to overwrite existing run.json (immutability guarantee).

set -euo pipefail

[ -f /etc/afa/vision.env ] && source /etc/afa/vision.env

RUN_FILE="/var/afa/run.json"
MANIFEST="/var/afa/models/manifest.json"
WARMUP_VERIFY="/var/afa/models/.warmup-verified"

# Refuse if already exists (immutable)
if [ -f "$RUN_FILE" ]; then
    echo "[run-id] IMMUTABLE — run.json already exists, not overwriting"
    cat "$RUN_FILE"
    exit 0
fi

# Refuse if cache warmup did not verify (no partial run.json with fake sha)
if [ ! -f "$WARMUP_VERIFY" ] || [ ! -f "$MANIFEST" ]; then
    echo "[run-id] ERROR: cache warmup not verified — refusing to create run.json"
    echo "[run-id] Expected: $WARMUP_VERIFY and $MANIFEST"
    exit 1
fi

INSTANCE_ID=$(curl -s http://169.254.169.254/latest/meta-data/instance-id 2>/dev/null || echo "unknown")
INSTANCE_TYPE=$(curl -s http://169.254.169.254/latest/meta-data/instance-type 2>/dev/null || echo "unknown")
REGION=$(curl -s http://169.254.169.254/latest/meta-data/placement/region 2>/dev/null || echo "unknown")
AMI_ID=$(curl -s http://169.254.169.254/latest/meta-data/ami-id 2>/dev/null || echo "unknown")

TIMESTAMP_EPOCH=$(date +%s)
TIMESTAMP_ISO=$(date -Iseconds)
RUN_ID="run-${TIMESTAMP_EPOCH}-${INSTANCE_ID}"

# Read verified SHAs (guaranteed correct at this point)
MODEL_SHA=$(jq -r '.model_sha256' "$WARMUP_VERIFY")
MMPROJ_SHA=$(jq -r '.mmproj_sha256' "$WARMUP_VERIFY")
TESTIMG_SHA=$(jq -r '.test_image_sha256' "$WARMUP_VERIFY")
MANIFEST_SHA=$(sha256sum "$MANIFEST" | awk '{print $1}')

# From bootstrap env (via vision.env)
LLAMA_CPP_COMMIT_VAL="${LLAMA_CPP_COMMIT:-unknown}"
LLAMA_CPP_SHA_VAL="${LLAMA_CPP_SHA:-unknown}"
PROJECT_VERSION="${PROJECT_VERSION:-vision-proto-v0.1}"
GIT_SHA="${GIT_SHA:-unknown}"

jq -n \
    --arg run_id "$RUN_ID" \
    --arg ts "$TIMESTAMP_ISO" \
    --arg iid "$INSTANCE_ID" \
    --arg itype "$INSTANCE_TYPE" \
    --arg region "$REGION" \
    --arg ami "$AMI_ID" \
    --arg model_sha "$MODEL_SHA" \
    --arg mmproj_sha "$MMPROJ_SHA" \
    --arg testimg_sha "$TESTIMG_SHA" \
    --arg manifest_sha "$MANIFEST_SHA" \
    --arg llama_commit "$LLAMA_CPP_COMMIT_VAL" \
    --arg llama_sha "$LLAMA_CPP_SHA_VAL" \
    --arg git "$GIT_SHA" \
    --arg version "$PROJECT_VERSION" \
    '{
        run_id: $run_id,
        started_at: $ts,
        instance_id: $iid,
        instance_type: $itype,
        region: $region,
        ami_id: $ami,
        model_name: "MiniCPM-V-2.6",
        model_sha256: $model_sha,
        mmproj_sha256: $mmproj_sha,
        test_image_sha256: $testimg_sha,
        manifest_sha256: $manifest_sha,
        llama_cpp_commit: $llama_commit,
        llama_cpp_sha: $llama_sha,
        git_sha: $git,
        project_version: $version,
        immutable: true
    }' > "$RUN_FILE"

chmod 444 "$RUN_FILE"   # read-only after write

echo "[run-id] created: $RUN_ID"
cat "$RUN_FILE"
