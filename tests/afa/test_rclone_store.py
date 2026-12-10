import hashlib
import json
from pathlib import Path

from afa.storage.rclone import RcloneDurableStore, RcloneResult, detect_rclone


class FakeRcloneRunner:
    def __init__(self):
        self.remote = {}
        self.commands = []

    def run(self, command):
        command = list(command)
        self.commands.append(command)
        action = command[1]
        if action == "copyto":
            source, destination = command[2], command[3]
            if source in self.remote:
                Path(destination).write_bytes(self.remote[source])
            else:
                self.remote[destination] = Path(source).read_bytes()
            return RcloneResult(0, "", "")
        if action == "hashsum":
            payload = self.remote[command[3]]
            return RcloneResult(0, f"{hashlib.sha256(payload).hexdigest()}  file\n", "")
        if action == "lsjson":
            target = command[2]
            if target in self.remote:
                return RcloneResult(0, json.dumps([{"Path": target.rsplit("/", 1)[-1], "Size": len(self.remote[target])}]), "")
            prefix = target.rstrip("/") + "/"
            items = [{"Path": key[len(prefix):], "Size": len(value)} for key, value in self.remote.items() if key.startswith(prefix)]
            return RcloneResult(0, json.dumps(items), "")
        raise AssertionError(command)


def test_rclone_store_roundtrip_and_hash_verification(tmp_path):
    runner = FakeRcloneRunner()
    store = RcloneDurableStore("afa-drive", "AI_FACTORY", runner=runner, environment={})
    store.put("SYSTEM/test.bin", b"abc")
    assert store.exists("SYSTEM/test.bin")
    assert store.verify("SYSTEM/test.bin", hashlib.sha256(b"abc").hexdigest())
    assert store.list() == ["SYSTEM/test.bin"]
    assert store.get("SYSTEM/test.bin") == b"abc"
    destination = tmp_path / "copy.bin"
    assert store.get("SYSTEM/test.bin", destination) == destination
    assert destination.read_bytes() == b"abc"


def test_rclone_detection_does_not_install(monkeypatch):
    monkeypatch.setattr("afa.storage.rclone.shutil.which", lambda _: None)
    assert detect_rclone()["status"] == "RCLONE_NOT_INSTALLED"
