from datetime import datetime, timezone
import json

from afa.handoff.models import HandoffState
from afa.handoff.writer import HandoffManager


def test_handoff_json_validates_and_markdown_is_generated_from_it(tmp_path):
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    state = HandoffState(
        handoff_id="HANDOFF_1", project="AFA", phase="P0", verified_git_commit=None,
        completed=["stable ids"], verified=["tests"], current_task="AFA-P0-001",
        remaining=[], known_failures=[], unknowns=[], locked_decisions=["no model downloads"],
        files_changed=["afa/src/afa/core/ids.py"], tests={"passed": 1, "failed": 0},
        next_exact_action="AWAIT AFA-P1 TASK PACKET", do_not_change=["legacy factory"],
        created_at=now, updated_at=now,
    )
    manager = HandoffManager(tmp_path / "current.json", tmp_path / "current.md")
    manager.write(state)
    raw = json.loads((tmp_path / "current.json").read_text(encoding="utf-8"))
    assert manager.read().to_dict() == raw
    rendered = manager.render_markdown(raw)
    assert (tmp_path / "current.md").read_text(encoding="utf-8") == rendered
    assert "Generated from `current.json`" in rendered
    assert "stable ids" in rendered

