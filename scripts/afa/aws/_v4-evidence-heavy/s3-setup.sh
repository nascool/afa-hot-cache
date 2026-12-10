#!/bin/bash
# S3 evidence bucket — IDEMPOTENT.
# Bucket already exists → verify config. Bucket new → create + configure.

set -euo pipefail

DATE_TAG=$(date +%Y%m%d)
BUCKET="${BUCKET:-afa-evidence-${DATE_TAG}-vision-proto}"
REGION="${AWS_DEFAULT_REGION:-us-east-1}"

log() { echo "[s3-setup] $*"; }

# --- 1. Create if not exists ---
if aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
    log "bucket exists: $BUCKET (verifying config)"
else
    log "creating bucket: $BUCKET in $REGION"
    if [ "$REGION" = "us-east-1" ]; then
        aws s3api create-bucket --bucket "$BUCKET"
    else
        aws s3api create-bucket --bucket "$BUCKET" \
            --create-bucket-configuration LocationConstraint="$REGION"
    fi
fi

# --- 2. Block ALL public access (idempotent) ---
log "applying public access block"
aws s3api put-public-access-block --bucket "$BUCKET" \
    --public-access-block-configuration \
    'BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true'

# --- 3. Verify + explicitly suspend versioning ---
VERSIONING=$(aws s3api get-bucket-versioning --bucket "$BUCKET" --query 'Status' --output text 2>/dev/null || echo "None")
log "current versioning: $VERSIONING"
if [ "$VERSIONING" = "Enabled" ]; then
    log "suspending versioning (proto = cost save)"
    aws s3api put-bucket-versioning --bucket "$BUCKET" \
        --versioning-configuration Status=Suspended
fi

# --- 4. Lifecycle: 30d expiry (idempotent replace) ---
log "applying 30d lifecycle"
cat > /tmp/lifecycle.json <<EOF
{
  "Rules": [{
    "ID": "delete-after-30d",
    "Status": "Enabled",
    "Filter": {"Prefix": ""},
    "Expiration": {"Days": 30}
  }]
}
EOF
aws s3api put-bucket-lifecycle-configuration --bucket "$BUCKET" \
    --lifecycle-configuration file:///tmp/lifecycle.json

# --- 5. Verify final state ---
log "verify: public-access-block ✓"
aws s3api get-public-access-block --bucket "$BUCKET" \
    --query 'PublicAccessBlockConfiguration' --output json

log "verify: lifecycle ✓"
aws s3api get-bucket-lifecycle-configuration --bucket "$BUCKET" \
    --query 'Rules[0].[ID, Status, Expiration.Days]' --output text

# --- 6. Emit bucket name for other scripts ---
echo "$BUCKET" > .afa-evidence-bucket

log "DONE. Bucket: $BUCKET"
log "Set EVIDENCE_BUCKET=$BUCKET in user-data"
