#!/usr/bin/env python3
"""Build a small portability manifest without copying model bytes or secrets."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

DENY_PATH_FRAGMENTS = (
    "__pycache__",
    ".pytest_cache",
)
DENY_NAME_FRAGMENTS = (
    "rclone.conf",
    "refresh_token",
    "access_token",
    "client_secret",
    "api_key",
    "secret",
    ".env",
)
DENY_SUFFIXES = (
    ".pyc",
    ".gguf",
    ".safetensors",
    ".bin",
    ".pt",
    ".pth",
    ".ckpt",
)
MAX_INCLUDED_BYTES = 25 * 1024 * 1024
DEFAULT_INCLUDE_DIRS = ("docs", "reports", "HANDOFF", "scripts", "afa", "tests")


def is_denied(path: Path) -> tuple[bool, str | None]:
    text = str(path).replace("\\", "/").lower()
    name = path.name.lower()
    if any(fragment in text for fragment in DENY_PATH_FRAGMENTS):
        return True, "generated_cache"
    if any(fragment in text for fragment in DENY_NAME_FRAGMENTS):
        return True, "secret_or_credential_name"
    if name.endswith(DENY_SUFFIXES):
        return True, "large_or_generated_artifact_suffix"
    return False, None


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(root: Path) -> dict:
    root = root.resolve()
    entries = []
    skipped = []
    for dirname in DEFAULT_INCLUDE_DIRS:
        base = root / dirname
        if not base.exists():
            continue
        for path in sorted(p for p in base.rglob("*") if p.is_file()):
            rel = path.relative_to(root).as_posix()
            denied, reason = is_denied(path)
            size = path.stat().st_size
            if denied:
                skipped.append({"path": rel, "reason": reason, "bytes": size})
                continue
            if size > MAX_INCLUDED_BYTES:
                skipped.append({"path": rel, "reason": "too_large_for_github_or_small_bundle", "bytes": size})
                continue
            entries.append({
                "path": rel,
                "bytes": size,
                "sha256": sha256_file(path),
            })
    return {
        "task_id": "AFA-PORTABILITY-PREP-001",
        "status": "MANIFEST_BUILT",
        "root": str(root),
        "included_count": len(entries),
        "skipped_count": len(skipped),
        "included": entries,
        "skipped": skipped,
        "model_bytes_copied": 0,
        "drive_upload_performed": False,
        "azure_started": False,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--out", default="reports/afa/PORTABILITY_BUNDLE_MANIFEST.json")
    args = parser.parse_args()
    root = Path(args.root)
    out = Path(args.out)
    if not out.is_absolute():
        out = root / out
    manifest = build_manifest(root)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({
        "status": manifest["status"],
        "included_count": manifest["included_count"],
        "skipped_count": manifest["skipped_count"],
        "out": str(out.resolve()),
        "model_bytes_copied": 0,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
