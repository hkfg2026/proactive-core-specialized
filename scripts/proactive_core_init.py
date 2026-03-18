from __future__ import annotations

from datetime import datetime
from pathlib import Path

from agent_registry import ensure_registry, load_registry
from workspace_paths import resolve_workspace_root

ROOT = resolve_workspace_root()
DAILY = ROOT / "DAILY"
SELF_IMPROVE = ROOT / "SELF-IMPROVE"


def ensure_daily() -> Path:
    today = datetime.now().strftime("%Y-%m-%d")
    path = DAILY / f"{today}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(
            f"# DAILY LOG - {today}\n\n## Progress\n- Proactive Core specialized initialized\n\n## Observations\n- \n\n## Risks\n- \n\n## Next\n- 运行 agent heartbeat\n",
            encoding="utf-8",
        )
    return path


def ensure_self_improve() -> Path:
    SELF_IMPROVE.mkdir(parents=True, exist_ok=True)
    for name in ("INBOX", "PATTERNS", "PROMOTED", "INDEX"):
        (SELF_IMPROVE / name).mkdir(parents=True, exist_ok=True)
    rules = SELF_IMPROVE / "RULES.md"
    if not rules.exists():
        rules.write_text(
            "# SELF-IMPROVE RULES\n\n- 只沉淀可复用的策略，不直接改长期人格与核心记忆。\n- heartbeat、subagent、afterTurn 先写候选，再聚合晋升。\n- 高风险场景必须人工审核后再晋升。\n",
            encoding="utf-8",
        )
    return SELF_IMPROVE


def main() -> None:
    registry = ensure_registry(ROOT)
    agents = load_registry(ROOT)
    path = ensure_daily()
    improve_root = ensure_self_improve()
    print(f"Initialized daily log: {path}")
    print(f"Initialized self-improve root: {improve_root}")
    print(f"Initialized agent registry: {registry}")
    for entry in agents:
        agent_dir = ROOT / "AGENTS" / str(entry["id"])
        agent_dir.mkdir(parents=True, exist_ok=True)
        (agent_dir / "INBOX").mkdir(parents=True, exist_ok=True)
        (agent_dir / "INBOX" / "CLAIMED").mkdir(parents=True, exist_ok=True)
        (agent_dir / "OUTBOX" / "PENDING").mkdir(parents=True, exist_ok=True)
        (agent_dir / "OUTBOX" / "RECORDED").mkdir(parents=True, exist_ok=True)
        print(f"Agent workspace ready: {agent_dir}")


if __name__ == "__main__":
    main()
