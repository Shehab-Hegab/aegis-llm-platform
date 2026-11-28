"""Sanitised, append-only audit trail. Raw prompts are never persisted."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .domain import utc_now


def prompt_fingerprint(text: str) -> tuple[str, int]:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], len(text)


class AuditLog:
    FORBIDDEN_KEYS = {"prompt", "messages", "content", "text", "api_key", "authorization"}

    def __init__(self, path: Path, max_events: int = 500) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_events = max_events

    def append(self, event_type: str, **fields: Any) -> dict[str, Any]:
        sanitized = {k: v for k, v in fields.items() if k not in self.FORBIDDEN_KEYS}
        event = {"timestamp": utc_now(), "event_type": event_type, **sanitized}
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, sort_keys=True) + "\n")
        return event

    def tail(self, n: int | None = None) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()
        selected = lines[-(n or self.max_events) :]
        events = []
        for line in selected:
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return list(reversed(events))