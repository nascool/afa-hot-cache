"""Secret redaction and ephemeral rclone configuration."""

import base64
from contextlib import contextmanager
import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Any, Iterator
import uuid

SECRET_KEYS = frozenset({
    "accesstoken", "access_token", "refresh_token", "refreshtoken", "client_secret",
    "clientsecret", "authorization", "password", "oauth_token",
})


def redact_secrets(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: "[REDACTED]" if str(key).lower() in SECRET_KEYS else redact_secrets(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_secrets(item) for item in value)
    if isinstance(value, str):
        redacted = re.sub(r"(?i)(authorization\s*:\s*(?:bearer|basic)\s+)[^\s]+", r"\1[REDACTED]", value)
        for key in SECRET_KEYS:
            if key == "authorization":
                continue
            redacted = re.sub(rf"(?i)({re.escape(key)}\s*[:=]\s*)([^\s,;]+)", rf"\1[REDACTED]", redacted)
        return redacted
    return value


@contextmanager
def rclone_config_from_environment(environment: dict[str, str] | None = None) -> Iterator[Path | None]:
    env = environment if environment is not None else os.environ
    configured_path = env.get("RCLONE_CONFIG")
    if configured_path:
        path = Path(configured_path).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError("RCLONE_CONFIG path does not exist")
        yield path
        return
    encoded = env.get("AFA_RCLONE_CONFIG_B64")
    if not encoded:
        yield None
        return
    session_root = Path(tempfile.gettempdir()) / "afa-rclone" / uuid.uuid4().hex
    session_root.mkdir(parents=True, exist_ok=False)
    config_path = session_root / "rclone.conf"
    try:
        try:
            decoded = base64.b64decode(encoded, validate=True)
        except Exception as exc:
            raise ValueError("AFA_RCLONE_CONFIG_B64 is not valid base64") from exc
        config_path.write_bytes(decoded)
        try:
            config_path.chmod(0o600)
        except OSError:
            pass
        yield config_path
    finally:
        shutil.rmtree(session_root, ignore_errors=True)
