#!/usr/bin/env bash
set -euo pipefail

probe_dir="$(mktemp -d)"
trap 'rm -rf "$probe_dir"' EXIT

uname -a >"$probe_dir/uname.txt"
lscpu -J >"$probe_dir/lscpu.json"
free -b >"$probe_dir/free.txt"
lsblk -J -b -o NAME,KNAME,SIZE,TYPE,FSTYPE,MOUNTPOINTS,PKNAME >"$probe_dir/lsblk.json"
df -B1 --output=source,fstype,size,used,avail,target >"$probe_dir/df.txt"

if command -v nvidia-smi >/dev/null 2>&1; then
  if nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits >"$probe_dir/nvidia.txt" 2>"$probe_dir/nvidia.err"; then
    printf 'DETECTED' >"$probe_dir/nvidia.status"
  else
    printf 'UNKNOWN' >"$probe_dir/nvidia.status"
  fi
else
  printf 'NOT_DETECTED' >"$probe_dir/nvidia.status"
  : >"$probe_dir/nvidia.txt"
  : >"$probe_dir/nvidia.err"
fi

python3 - "$probe_dir" <<'PY'
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
lsblk = json.loads((root / "lsblk.json").read_text(encoding="utf-8"))

def flatten(devices):
    for device in devices:
        yield device
        yield from flatten(device.get("children", []))

devices = list(flatten(lsblk.get("blockdevices", [])))
mounts = []
for device in devices:
    for mount in device.get("mountpoints") or []:
        if not mount:
            continue
        mounts.append({
            "device": device.get("kname") or device.get("name"),
            "parent_device": device.get("pkname"),
            "mount": mount,
            "size_bytes": device.get("size"),
            "filesystem": device.get("fstype"),
            "type": device.get("type"),
            "is_root": mount == "/",
        })

minimum_scratch = 300 * 1024 ** 3
candidates = [m for m in mounts if not m["is_root"] and not m["mount"].startswith("/boot") and (m["size_bytes"] or 0) >= minimum_scratch]
scratch = candidates[0] if len(candidates) == 1 else None

payload = {
    "status": "OBSERVED",
    "uname": (root / "uname.txt").read_text(encoding="utf-8").strip(),
    "lscpu": json.loads((root / "lscpu.json").read_text(encoding="utf-8")),
    "memory_raw": (root / "free.txt").read_text(encoding="utf-8"),
    "block_devices": lsblk,
    "filesystem_raw": (root / "df.txt").read_text(encoding="utf-8"),
    "mounts": mounts,
    "scratch_location": scratch or "UNKNOWN",
    "scratch_candidates": candidates,
    "scratch_reason": "single non-root candidate >=300 GiB" if scratch else "ambiguous or no qualifying non-root mount",
    "nvidia_status": (root / "nvidia.status").read_text(encoding="utf-8"),
    "nvidia_raw": (root / "nvidia.txt").read_text(encoding="utf-8"),
}
print(json.dumps(payload, indent=2, sort_keys=True))
PY
