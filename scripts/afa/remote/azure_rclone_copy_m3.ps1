param(
    [string]$ResourceGroup = "rg-afa-m3-lab",
    [string]$VmName = "afa-m3-chief-01",
    [string]$Remote = "MODELSTORE_DRIVE",
    [string]$SourceRoot = "/afa/modelstore/MiniMax-M3",
    [string]$RemoteRoot = "AFA/modelstore/MiniMax-M3",
    [string]$CanonicalSubdir = "MiniMax-M3-Q4_K_S",
    [string]$PayloadGlob = "MiniMax-M3-Q4_K_S-*.gguf",
    [long]$ExpectedBytes = 251358911328,
    [int]$ExpectedFileCount = 7,
    [int]$Transfers = 4,
    [int]$Checkers = 8,
    [string]$JobPrefix = "JOB_RCLONE_COPY_M3",
    [string]$UnitPrefix = "afa-rclone-copy-m3"
)

$azCli = "C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin\az.cmd"
if (-not (Test-Path $azCli)) {
    throw "Azure CLI not found at $azCli"
}

$tempScript = [System.IO.Path]::ChangeExtension([System.IO.Path]::GetTempFileName(), '.sh')
$scriptBody = @'
set -eu

JOB_PREFIX="__JOB_PREFIX__"
UNIT_PREFIX="__UNIT_PREFIX__"
SOURCE_ROOT="__SOURCE_ROOT__"
DEST_REMOTE="__REMOTE__"
DEST_ROOT="__REMOTE_ROOT__"
CANONICAL_SUBDIR="__CANONICAL_SUBDIR__"
PAYLOAD_GLOB="__PAYLOAD_GLOB__"
EXPECTED_BYTES="__EXPECTED_BYTES__"
EXPECTED_FILE_COUNT="__EXPECTED_FILE_COUNT__"
TRANSFERS="__TRANSFERS__"
CHECKERS="__CHECKERS__"

JOB_ID="${JOB_PREFIX}_$(date -u +%Y%m%dT%H%M%SZ)"
UNIT_NAME="${UNIT_PREFIX}-$(date -u +%Y%m%d%H%M%S)"
JOB_ROOT="/var/lib/afa/jobs/${JOB_ID}"
RUNNER="$JOB_ROOT/run_copy.sh"

mkdir -p "$JOB_ROOT"

cat > "$RUNNER" <<EOF
#!/usr/bin/env bash
set -euo pipefail

SOURCE_ROOT="$SOURCE_ROOT"
DEST_REMOTE="$DEST_REMOTE"
DEST_ROOT="$DEST_ROOT"
CANONICAL_SUBDIR="$CANONICAL_SUBDIR"
PAYLOAD_GLOB="$PAYLOAD_GLOB"
EXPECTED_BYTES="$EXPECTED_BYTES"
EXPECTED_FILE_COUNT="$EXPECTED_FILE_COUNT"
TRANSFERS="$TRANSFERS"
CHECKERS="$CHECKERS"
JOB_ROOT="$JOB_ROOT"
UNIT_NAME="$UNIT_NAME"
STATUS_JSON="$JOB_ROOT/status.json"
SOURCE_MANIFEST="$JOB_ROOT/source_manifest.json"
PAYLOAD_MANIFEST="$JOB_ROOT/payload_manifest.json"
REMOTE_MANIFEST="$JOB_ROOT/remote_manifest.json"
VERIFY_JSON="$JOB_ROOT/verification.json"
SUMMARY_JSON="$JOB_ROOT/summary.json"
COPY_LOG="$JOB_ROOT/rclone-copy.log"
CHECK_LOG="$JOB_ROOT/rclone-check.log"

write_status() {
  phase="\$1"
  state="\$2"
  python3 - "\$STATUS_JSON" "\$phase" "\$state" "\$JOB_ROOT" "\$UNIT_NAME" "\$SOURCE_ROOT" "\$DEST_REMOTE" "\$DEST_ROOT" <<'PY'
import datetime
import json
import sys

path, phase, state, job_root, unit_name, source_root, dest_remote, dest_root = sys.argv[1:9]
payload = {
    "updated_at_utc": datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
    "phase": phase,
    "state": state,
    "job_root": job_root,
    "unit_name": unit_name,
    "source_root": source_root,
    "destination": f"{dest_remote}:{dest_root}",
}
with open(path, "w", encoding="utf-8") as handle:
    json.dump(payload, handle, indent=2)
PY
}

write_status PRECHECK RUNNING
test -d "$SOURCE_ROOT"
test -d "$SOURCE_ROOT/$CANONICAL_SUBDIR"

python3 - "$SOURCE_ROOT" "\$SOURCE_MANIFEST" "$EXPECTED_BYTES" "$EXPECTED_FILE_COUNT" <<'PY'
import datetime
import json
import os
import sys

source_root, out_path, expected_bytes, expected_count = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
files = []
total_bytes = 0
for root, _, names in os.walk(source_root):
    names.sort()
    for name in names:
        full = os.path.join(root, name)
        rel = os.path.relpath(full, source_root).replace(os.sep, "/")
        size = os.path.getsize(full)
        files.append({"path": rel, "size": size})
        total_bytes += size

payload = {
    "generated_at_utc": datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
    "source_root": source_root,
    "expected_total_bytes": expected_bytes,
    "expected_total_files": expected_count,
    "actual_total_bytes": total_bytes,
    "actual_total_files": len(files),
    "files": files,
}
with open(out_path, "w", encoding="utf-8") as handle:
    json.dump(payload, handle, indent=2)

if len(files) != expected_count or total_bytes != expected_bytes:
    pass
PY

python3 - "$SOURCE_ROOT" "$CANONICAL_SUBDIR" "$PAYLOAD_GLOB" "\$PAYLOAD_MANIFEST" "$EXPECTED_BYTES" "$EXPECTED_FILE_COUNT" <<'PY'
import datetime
import glob
import json
import os
import sys

source_root, canonical_subdir, payload_glob, out_path, expected_bytes, expected_count = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6])
pattern = os.path.join(source_root, canonical_subdir, payload_glob)
files = []
total_bytes = 0
for full in sorted(glob.glob(pattern)):
    if not os.path.isfile(full):
        continue
    rel = os.path.relpath(full, source_root).replace(os.sep, "/")
    size = os.path.getsize(full)
    files.append({"path": rel, "size": size})
    total_bytes += size

payload = {
    "generated_at_utc": datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
    "source_root": source_root,
    "canonical_subdir": canonical_subdir,
    "payload_glob": payload_glob,
    "expected_total_bytes": expected_bytes,
    "expected_total_files": expected_count,
    "actual_total_bytes": total_bytes,
    "actual_total_files": len(files),
    "files": files,
}
with open(out_path, "w", encoding="utf-8") as handle:
    json.dump(payload, handle, indent=2)

if len(files) != expected_count or total_bytes != expected_bytes:
    raise SystemExit(2)
PY

write_status COPY RUNNING
rclone copy "$SOURCE_ROOT" "$DEST_REMOTE:$DEST_ROOT" \
  --progress \
  --stats 30s \
  --stats-one-line-date \
  --stats-log-level NOTICE \
  --transfers "$TRANSFERS" \
  --checkers "$CHECKERS" \
  --create-empty-src-dirs \
    --log-file "\$COPY_LOG"

write_status VERIFY RUNNING
rclone lsjson -R --files-only "$DEST_REMOTE:$DEST_ROOT" > "\$REMOTE_MANIFEST"

python3 - "\$PAYLOAD_MANIFEST" "\$REMOTE_MANIFEST" "\$VERIFY_JSON" <<'PY'
import datetime
import json
import sys

source_path, remote_path, out_path = sys.argv[1:4]
with open(source_path, encoding="utf-8") as handle:
    source = json.load(handle)
with open(remote_path, encoding="utf-8") as handle:
    remote = json.load(handle)

source_map = {item["path"]: int(item["size"]) for item in source["files"]}
remote_map = {item["Path"]: int(item.get("Size", 0)) for item in remote}

missing = sorted(path for path in source_map if path not in remote_map)
extra = sorted(path for path in remote_map if path not in source_map)
mismatched = [
    {
        "path": path,
        "source_size": source_map[path],
        "remote_size": remote_map[path],
    }
    for path in source_map
    if path in remote_map and source_map[path] != remote_map[path]
]
mismatched.sort(key=lambda item: item["path"])

source_total_bytes = sum(source_map.values())
remote_total_bytes = sum(remote_map.values())
status = "PASS"
if missing or extra or mismatched or len(source_map) != len(remote_map) or source_total_bytes != remote_total_bytes:
    status = "FAIL"

payload = {
    "generated_at_utc": datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
    "status": status,
    "source_total_files": len(source_map),
    "remote_total_files": len(remote_map),
    "source_total_bytes": source_total_bytes,
    "remote_total_bytes": remote_total_bytes,
    "missing_paths": missing,
    "extra_paths": extra,
    "mismatched_sizes": mismatched,
}
with open(out_path, "w", encoding="utf-8") as handle:
    json.dump(payload, handle, indent=2)

raise SystemExit(0 if status == "PASS" else 3)
PY

set +e
rclone check "$SOURCE_ROOT" "$DEST_REMOTE:$DEST_ROOT" --size-only --one-way --checkers "$CHECKERS" > "\$CHECK_LOG" 2>&1
CHECK_STATUS=\$?
set -e

VERIFY_STATUS=\$(python3 -c "import json; print(json.load(open('\$VERIFY_JSON', encoding='utf-8'))['status'])")

python3 - "\$SOURCE_MANIFEST" "\$PAYLOAD_MANIFEST" "\$VERIFY_JSON" "\$SUMMARY_JSON" "\$CHECK_STATUS" "$JOB_ROOT" "$UNIT_NAME" "$DEST_REMOTE" "$DEST_ROOT" "\$COPY_LOG" "\$CHECK_LOG" <<'PY'
import datetime
import json
import sys

source_manifest_path, payload_manifest_path, verify_path, summary_path, check_status, job_root, unit_name, dest_remote, dest_root, copy_log, check_log = sys.argv[1:12]
with open(source_manifest_path, encoding="utf-8") as handle:
    source_manifest = json.load(handle)
with open(payload_manifest_path, encoding="utf-8") as handle:
    payload_manifest = json.load(handle)
with open(verify_path, encoding="utf-8") as handle:
    verify = json.load(handle)

payload = {
    "generated_at_utc": datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
    "job_root": job_root,
    "unit_name": unit_name,
    "destination": f"{dest_remote}:{dest_root}",
    "source_total_files": source_manifest["actual_total_files"],
    "source_total_bytes": source_manifest["actual_total_bytes"],
    "payload_total_files": payload_manifest["actual_total_files"],
    "payload_total_bytes": payload_manifest["actual_total_bytes"],
    "verification_status": verify["status"],
    "rclone_check_exit_code": int(check_status),
    "copy_log": copy_log,
    "check_log": check_log,
    "ready_for_durable_claim": verify["status"] == "PASS" and int(check_status) == 0,
}
with open(summary_path, "w", encoding="utf-8") as handle:
    json.dump(payload, handle, indent=2)
PY

if [ "\$CHECK_STATUS" -ne 0 ] || [ "\$VERIFY_STATUS" != "PASS" ]; then
  write_status VERIFY FAIL
  exit 4
fi

write_status COMPLETE PASS
EOF

chmod 700 "$RUNNER"
systemd-run --unit "$UNIT_NAME" --collect /bin/bash "$RUNNER" >/dev/null
sleep 1

echo "JOB_ID=$JOB_ID"
echo "JOB_ROOT=$JOB_ROOT"
echo "UNIT_NAME=$UNIT_NAME"
echo "SOURCE_ROOT=$SOURCE_ROOT"
echo "DESTINATION=$DEST_REMOTE:$DEST_ROOT"
echo "EXPECTED_TOTAL_FILES=$EXPECTED_FILE_COUNT"
echo "EXPECTED_TOTAL_BYTES=$EXPECTED_BYTES"
echo "STATUS_JSON=$JOB_ROOT/status.json"
echo "SOURCE_MANIFEST=$JOB_ROOT/source_manifest.json"
echo "PAYLOAD_MANIFEST=$JOB_ROOT/payload_manifest.json"
echo "REMOTE_MANIFEST=$JOB_ROOT/remote_manifest.json"
echo "VERIFICATION_JSON=$JOB_ROOT/verification.json"
echo "SUMMARY_JSON=$JOB_ROOT/summary.json"
echo "COPY_LOG=$JOB_ROOT/rclone-copy.log"
echo "CHECK_LOG=$JOB_ROOT/rclone-check.log"
echo "NEXT=RUN_AZURE_RCLONE_COPY_M3_STATUS"
systemctl status "$UNIT_NAME" --no-pager -l | sed -n '1,20p' || true
'@

$scriptBody = $scriptBody.Replace('__JOB_PREFIX__', $JobPrefix)
$scriptBody = $scriptBody.Replace('__UNIT_PREFIX__', $UnitPrefix)
$scriptBody = $scriptBody.Replace('__SOURCE_ROOT__', $SourceRoot)
$scriptBody = $scriptBody.Replace('__REMOTE__', $Remote)
$scriptBody = $scriptBody.Replace('__REMOTE_ROOT__', $RemoteRoot)
$scriptBody = $scriptBody.Replace('__CANONICAL_SUBDIR__', $CanonicalSubdir)
$scriptBody = $scriptBody.Replace('__PAYLOAD_GLOB__', $PayloadGlob)
$scriptBody = $scriptBody.Replace('__EXPECTED_BYTES__', $ExpectedBytes.ToString())
$scriptBody = $scriptBody.Replace('__EXPECTED_FILE_COUNT__', $ExpectedFileCount.ToString())
$scriptBody = $scriptBody.Replace('__TRANSFERS__', $Transfers.ToString())
$scriptBody = $scriptBody.Replace('__CHECKERS__', $Checkers.ToString())

Set-Content -Path $tempScript -Value $scriptBody -Encoding ascii

try {
    & $azCli vm run-command invoke `
        -g $ResourceGroup `
        -n $VmName `
        --command-id RunShellScript `
        --scripts "@$tempScript" `
        --query "value[0].message" `
        -o tsv
}
finally {
    Remove-Item $tempScript -ErrorAction SilentlyContinue
}