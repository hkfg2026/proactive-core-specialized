from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from agent_registry import infer_project_value, infer_task_type
from workspace_paths import resolve_workspace_root

ROOT = resolve_workspace_root()
DAILY = ROOT / "DAILY"


def append_daily(text: str) -> None:
    today = datetime.now().strftime("%Y-%m-%d")
    target = DAILY / f"{today}.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_text(f"# DAILY LOG - {today}\n\n", encoding="utf-8")
    with target.open("a", encoding="utf-8") as handle:
        handle.write("\n" + text.strip() + "\n")


def resolve_self_improving_home() -> Path | None:
    override = os.environ.get("SELF_IMPROVING_XT_HOME")
    if override:
        candidate = Path(override).expanduser().resolve()
        if (candidate / "scripts" / "capture_subagent_handoff.py").exists():
            return candidate

    sibling = Path(__file__).resolve().parent.parent.parent / "self-improving-xt"
    if (sibling / "scripts" / "capture_subagent_handoff.py").exists():
        return sibling

    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Record one subagent handoff and capture a self-improvement candidate.")
    parser.add_argument("--source-agent", required=True)
    parser.add_argument("--target-agent", required=True)
    parser.add_argument("--task-type", default="")
    parser.add_argument("--task", required=True)
    parser.add_argument("--outcome", required=True, choices=["success", "partial", "blocked", "failed"])
    parser.add_argument("--summary", required=True)
    parser.add_argument("--recommendation", default="")
    parser.add_argument("--project", default="")
    parser.add_argument("--score", type=float)
    args = parser.parse_args()
    task_type = infer_task_type(ROOT, args.source_agent, args.target_agent, args.task_type)
    project = infer_project_value(ROOT, args.source_agent, args.target_agent, args.project)

    report = f"""
## Subagent Handoff
- source_agent：{args.source_agent}
- target_agent：{args.target_agent}
- task_type：{task_type}
- task：{args.task}
- outcome：{args.outcome}
- summary：{args.summary}
{f"- project：{project}" if project else ""}
{f"- recommendation：{args.recommendation}" if args.recommendation else ""}
"""
    append_daily(report)

    tool_root = resolve_self_improving_home()
    if tool_root is None:
        print("Subagent handoff recorded, but self-improving-xt is unavailable.")
        return 0

    command = [
        sys.executable,
        str(tool_root / "scripts" / "capture_subagent_handoff.py"),
        "--workspace-root",
        str(ROOT),
        "--source-agent",
        args.source_agent,
        "--target-agent",
        args.target_agent,
        "--task-type",
        task_type,
        "--task",
        args.task,
        "--outcome",
        args.outcome,
        "--summary",
        args.summary,
    ]
    if args.recommendation:
        command.extend(["--recommendation", args.recommendation])
    if project:
        command.extend(["--project", project])
    if args.score is not None:
        command.extend(["--score", str(args.score)])

    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or result.stdout.strip() or "capture_subagent_handoff.py failed")

    payload = json.loads(result.stdout)
    print(
        json.dumps(
            {
                "recorded": True,
                "daily": str((DAILY / f"{datetime.now().strftime('%Y-%m-%d')}.md")),
                "candidate": payload,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
