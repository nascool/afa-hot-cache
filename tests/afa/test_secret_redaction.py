import base64
from pathlib import Path

from afa.storage.secrets import redact_secrets, rclone_config_from_environment


def test_recursive_secret_redaction():
    fixture = {
        "accessToken": "fake-access",
        "refresh_token": "fake-refresh",
        "nested": {"client_secret": "fake-secret", "Authorization": "Bearer fake-auth"},
        "message": "authorization: Bearer abc access_token=xyz",
    }
    redacted = redact_secrets(fixture)
    assert redacted["accessToken"] == "[REDACTED]"
    assert redacted["refresh_token"] == "[REDACTED]"
    assert redacted["nested"]["client_secret"] == "[REDACTED]"
    assert redacted["nested"]["Authorization"] == "[REDACTED]"
    assert "abc" not in redacted["message"] and "xyz" not in redacted["message"]


def test_base64_rclone_config_is_ephemeral_and_deleted():
    encoded = base64.b64encode(b"[remote]\ntype = drive\ntoken = fake\n").decode()
    with rclone_config_from_environment({"AFA_RCLONE_CONFIG_B64": encoded}) as path:
        assert path is not None and path.is_file()
        parent = path.parent
        assert path.read_bytes().startswith(b"[remote]")
    assert not parent.exists()

