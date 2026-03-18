from __future__ import annotations

import os
from pathlib import Path


def resolve_workspace_root() -> Path:
    override = os.environ.get("PROACTIVE_CORE_WORKSPACE")
    if override:
        return Path(override).expanduser().resolve()

    deployed = Path.home() / ".openclaw" / "workspace"
    if (deployed / "AGENTS" / "main" / "SESSION-STATE.md").exists() and (deployed / "CORE" / "SOUL.md").exists():
        return deployed

    return Path(__file__).resolve().parent.parent / "workspace"
