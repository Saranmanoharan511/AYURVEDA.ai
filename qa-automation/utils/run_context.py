from __future__ import annotations

import uuid
from pathlib import Path


class RunTag:
    """Unique per-test tag used to identify QA-created data."""

    def __init__(self, run_id: str | None = None):
        self.run_id = run_id or uuid.uuid4().hex[:8]
        self.tag = f"QA-{self.run_id}"

    def reason(self, prefix: str) -> str:
        return f"{self.tag} {prefix}"

    def note(self, text: str = "") -> str:
        suffix = f" run_id={self.run_id}"
        return f"{text}{suffix}" if text else f"run_id={self.run_id}"

    def filename(self, filename: str) -> str:
        path = Path(filename)
        return f"qa_{self.run_id}_{path.stem}{path.suffix}"
