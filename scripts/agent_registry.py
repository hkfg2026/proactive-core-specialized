from __future__ import annotations

import json
from pathlib import Path

DEFAULT_AGENTS = [
    {
        "id": "main",
        "role_kind": "orchestrator",
        "task_type": "dev_design",
        "domain_tags": ["dev", "global"],
        "capabilities": ["planning", "routing", "synthesis"],
        "consumers": ["main", "global"],
        "heartbeat_enabled": True,
        "heartbeat_interval_minutes": 30,
        "project_file": "PROJECTS/dev/openclaw-system/STATUS.md",
    },
    {
        "id": "dev-expert-arch",
        "role_kind": "specialist",
        "task_type": "dev_design",
        "domain_tags": ["dev"],
        "capabilities": ["architecture", "boundary-design", "system-design"],
        "consumers": ["main", "dev-expert-arch", "tag:dev"],
        "heartbeat_enabled": True,
        "heartbeat_interval_minutes": 120,
        "project_file": "PROJECTS/dev/openclaw-system/STATUS.md",
    },
    {
        "id": "dev-expert-code",
        "role_kind": "specialist",
        "task_type": "dev_implementation",
        "domain_tags": ["dev"],
        "capabilities": ["implementation", "refactor", "tests"],
        "consumers": ["main", "dev-expert-code", "tag:dev"],
        "heartbeat_enabled": True,
        "heartbeat_interval_minutes": 120,
        "project_file": "PROJECTS/dev/openclaw-system/STATUS.md",
    },
    {
        "id": "dev-expert-ops",
        "role_kind": "specialist",
        "task_type": "dev_ops",
        "domain_tags": ["dev"],
        "capabilities": ["operations", "deploy", "logs"],
        "consumers": ["main", "dev-expert-ops", "tag:dev"],
        "heartbeat_enabled": True,
        "heartbeat_interval_minutes": 360,
        "project_file": "PROJECTS/dev/openclaw-system/STATUS.md",
    },
    {
        "id": "finance-agent",
        "role_kind": "domain-agent",
        "task_type": "finance_research",
        "domain_tags": ["finance"],
        "capabilities": ["research", "tracking", "risk-summary"],
        "consumers": ["finance-agent", "tag:finance"],
        "heartbeat_enabled": True,
        "heartbeat_interval_minutes": 360,
        "project_file": "PROJECTS/finance/a-share/RESEARCH.md",
    },
    {
        "id": "education-agent",
        "role_kind": "domain-agent",
        "task_type": "education_planning",
        "domain_tags": ["education"],
        "capabilities": ["planning", "tracking", "learning-support"],
        "consumers": ["education-agent", "tag:education"],
        "heartbeat_enabled": True,
        "heartbeat_interval_minutes": 360,
        "project_file": "PROJECTS/education/family-learning/PLAN.md",
    },
]


def registry_path(root: Path) -> Path:
    return root / "AGENT-REGISTRY" / "agents.json"


def ensure_registry(root: Path) -> Path:
    path = registry_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(json.dumps({"agents": DEFAULT_AGENTS}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _normalized_agents(payload: dict) -> list[dict]:
    agents = payload.get("agents")
    if not isinstance(agents, list):
        return []
    return [item for item in agents if isinstance(item, dict) and str(item.get("id", "")).strip()]


def load_registry(root: Path) -> list[dict]:
    path = ensure_registry(root)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        payload = {"agents": DEFAULT_AGENTS}
    agents = _normalized_agents(payload)
    return agents or DEFAULT_AGENTS


def get_agent_entry(root: Path, agent_id: str) -> dict:
    normalized = agent_id.strip()
    for entry in load_registry(root):
        if str(entry.get("id", "")).strip() == normalized:
            return entry
    return {
        "id": normalized,
        "role_kind": "custom",
        "task_type": "general",
        "domain_tags": [],
        "capabilities": [],
        "consumers": [normalized],
        "heartbeat_enabled": True,
        "project_file": "",
    }


def list_heartbeat_agents(root: Path) -> list[dict]:
    return [entry for entry in load_registry(root) if bool(entry.get("heartbeat_enabled", True))]


def resolve_project_path(root: Path, entry: dict) -> Path | None:
    relative = str(entry.get("project_file", "")).strip()
    if not relative:
        return None
    return root / relative


def infer_task_type(root: Path, source_agent: str, target_agent: str, explicit: str = "") -> str:
    if explicit.strip():
        return explicit.strip()
    target = get_agent_entry(root, target_agent)
    source = get_agent_entry(root, source_agent)
    return str(target.get("task_type") or source.get("task_type") or "general").strip() or "general"


def infer_project_value(root: Path, source_agent: str, target_agent: str, explicit: str = "") -> str:
    if explicit.strip():
        return explicit.strip()
    target = get_agent_entry(root, target_agent)
    source = get_agent_entry(root, source_agent)
    for entry in (target, source):
        relative = str(entry.get("project_file", "")).strip()
        if not relative:
            continue
        return Path(relative).parent.name
    return ""


def heartbeat_interval_minutes(entry: dict) -> int:
    try:
        value = int(entry.get("heartbeat_interval_minutes", 0))
    except (TypeError, ValueError):
        value = 0
    return value if value > 0 else 0
