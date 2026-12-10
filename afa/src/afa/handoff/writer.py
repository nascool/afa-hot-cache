"""Atomic JSON-authoritative handoff writer."""

import json
import os
from pathlib import Path

from .models import HandoffState


class HandoffManager:
    def __init__(self, json_path: str | Path, markdown_path: str | Path):
        self.json_path = Path(json_path)
        self.markdown_path = Path(markdown_path)

    def write(self, state: HandoffState) -> None:
        payload = state.to_dict()
        self.json_path.parent.mkdir(parents=True, exist_ok=True)
        self.markdown_path.parent.mkdir(parents=True, exist_ok=True)
        self._atomic_text(self.json_path, json.dumps(payload, indent=2, sort_keys=True) + "\n")
        self._atomic_text(self.markdown_path, self.render_markdown(payload))

    def read(self) -> HandoffState:
        return HandoffState.from_dict(json.loads(self.json_path.read_text(encoding="utf-8")))

    @staticmethod
    def render_markdown(payload: dict[str, object]) -> str:
        def section(name: str, values: object) -> list[str]:
            lines = [f"## {name}", ""]
            if isinstance(values, list):
                lines.extend([f"- {value}" for value in values] or ["- None"])
            elif isinstance(values, dict):
                lines.append("```json")
                lines.append(json.dumps(values, indent=2, sort_keys=True))
                lines.append("```")
            else:
                lines.append(str(values) if values is not None else "None")
            lines.append("")
            return lines

        lines = ["# AFA Handoff", "", "> Generated from `current.json`; do not edit independently.", ""]
        for key in ("handoff_id", "project", "phase", "verified_git_commit", "current_task", "next_exact_action", "created_at", "updated_at"):
            lines.extend(section(key.replace("_", " ").title(), payload.get(key)))
        for key in ("completed", "verified", "remaining", "known_failures", "unknowns", "locked_decisions", "files_changed", "tests", "do_not_change"):
            lines.extend(section(key.replace("_", " ").title(), payload.get(key)))
        return "\n".join(lines).rstrip() + "\n"

    @staticmethod
    def _atomic_text(path: Path, content: str) -> None:
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(content, encoding="utf-8")
        os.replace(temporary, path)
