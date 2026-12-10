#!/usr/bin/env bash
set -euo pipefail

RG="${RG:-rg-afa-m3-lab}"
VM="${VM:-afa-m3-chief-01}"
REMOTE="${REMOTE:-MODELSTORE_DRIVE}"
ROOT="${ROOT:-AFA}"
TEST_NAME="${TEST_NAME:-afa_rclone_probe.txt}"

az vm run-command invoke \
  -g "$RG" \
  -n "$VM" \
  --command-id RunShellScript \
  --scripts "set -e
REMOTE='${REMOTE}'
ROOT='${ROOT}'
TEST_NAME='${TEST_NAME}'
TEST_DIR=\"/tmp/afa-rclone-proof\"
TEST_FILE=\"\$TEST_DIR/\$TEST_NAME\"
PULL_FILE=\"\$TEST_DIR/pulled-\$TEST_NAME\"
mkdir -p \"\$TEST_DIR\"
printf '%s\n' 'AFA_RCLONE_SMALLFILE_PROOF' \"\$(date -u +%Y-%m-%dT%H:%M:%SZ)\" > \"\$TEST_FILE\"
echo '=== REMOTES ==='
rclone listremotes
echo '=== READ ROOT ==='
rclone lsd \"\$REMOTE:\" || true
echo '=== WRITE TEST FILE ==='
rclone copyto \"\$TEST_FILE\" \"\$REMOTE:\$ROOT/evidence/\$TEST_NAME\"
echo '=== HASH VERIFY ==='
LOCAL_SHA=\$(sha256sum \"\$TEST_FILE\" | awk '{print \$1}')
REMOTE_SHA=\$(rclone hashsum SHA-256 \"\$REMOTE:\$ROOT/evidence/\$TEST_NAME\" | awk 'NR==1 {print \$1}')
echo \"LOCAL_SHA=\$LOCAL_SHA\"
echo \"REMOTE_SHA=\$REMOTE_SHA\"
test \"\$LOCAL_SHA\" = \"\$REMOTE_SHA\"
echo '=== READ BACK ==='
rclone copyto \"\$REMOTE:\$ROOT/evidence/\$TEST_NAME\" \"\$PULL_FILE\"
cmp \"\$TEST_FILE\" \"\$PULL_FILE\"
echo '=== DELETE TEST FILE ==='
rclone deletefile \"\$REMOTE:\$ROOT/evidence/\$TEST_NAME\"
echo 'ROUNDTRIP_SMALLFILE_PASS'" \
  --query "value[0].message" \
  -o tsv