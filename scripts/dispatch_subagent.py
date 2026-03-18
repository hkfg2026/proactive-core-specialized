from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

from prepare_subagent_handoff import prepare_payload
from workspace_paths import resolve_workspace_root

ROOT = resolve_workspace_root()
DAILY = ROOT / "DAILY"


def slugify(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return normalized or "task"


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def append_daily(text: str) -> Path:
    today = datetime.now().strftime("%Y-%m-%d")
    target = DAILY / f"{today}.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_text(f"# DAILY LOG - {today}\n\n", encoding="utf-8")
    with target.open("a", encoding="utf-8") as handle:
        handle.write("\n" + text.strip() + "\n")
    return target


def append_todo(queue_path: Path, todo_text: str) -> None:
    content = read_text(queue_path)
    bullet = f"- [ ] {todo_text}"
    if bullet in content:
        return

    if not content.strip():
        content = "# TASK QUEUE\n\n## TODO\n\n## DOING\n\n## DONE\n"

    marker = "## TODO"
    if marker not in content:
        content = content.rstrip() + f"\n\n## TODO\n{bullet}\n"
    else:
        lines = content.splitlines()
        rebuilt: list[str] = []
        in_todo = False
        inserted = False
        pending_blank = 0
        for line in lines:
            stripped = line.strip()
            if stripped == marker:
                in_todo = True
                pending_blank = 0
                rebuilt.append(line)
                continue

            if in_todo and stripped.startswith("## "):
                if not inserted:
                    rebuilt.append(bullet)
                    inserted = True
                in_todo = False
                pending_blank = 0
                rebuilt.append(line)
                continue

            if in_todo and not stripped:
                pending_blank += 1
                continue

            if in_todo and pending_blank:
                rebuilt.extend([""] * pending_blank)
                pending_blank = 0
            rebuilt.append(line)

        if not inserted:
            if rebuilt and rebuilt[-1].strip():
                rebuilt.append("")
            rebuilt.append(bullet)
        content = "\n".join(rebuilt)

    write_text(queue_path, content.rstrip() + "\n")


def render_dispatch_markdown(payload: dict, dispatched_at: str) -> str:
    context = payload.get("context", {})
    alternatives = payload.get("alternatives", [])
    lines = [
        f"# Handoff Dispatch - {payload['task']}",
        "",
        f"- dispatched_at: {dispatched_at}",
        f"- source_agent: {payload['source_agent']}",
        f"- target_agent: {payload['target_agent']}",
        f"- task_type: {payload['task_type']}",
    ]
    if payload.get("project"):
        lines.append(f"- project: {payload['project']}")
    if payload.get("required_capabilities"):
        lines.append(f"- required_capabilities: {', '.join(payload['required_capabilities'])}")
    if payload.get("route_reasons"):
        lines.append(f"- route_reasons: {', '.join(payload['route_reasons'][:6])}")
    if payload.get("result_draft_path"):
        lines.append(f"- result_draft_path: {payload['result_draft_path']}")

    lines.extend(["", "## Brief", payload.get("handoff_brief", "")])
    lines.extend(["", "## Prompt", payload.get("handoff_prompt", "")])

    if context:
        lines.extend(["", "## Context Snapshot"])
        for key in ("current_focus", "stage", "next_step", "project_next", "blockers"):
            value = str(context.get(key, "")).strip()
            if value:
                lines.append(f"- {key}: {value}")
        todos = context.get("top_todos", [])
        if isinstance(todos, list) and todos:
            lines.append(f"- top_todos: {'; '.join(str(item) for item in todos)}")

    if alternatives:
        lines.extend(["", "## Alternatives"])
        for item in alternatives[:2]:
            lines.append(f"- {item['agent']} ({item['score']}): {', '.join(item.get('reasons', [])[:4])}")

    lines.extend(["", "## Follow-up", payload.get("suggested_record_command", "")])
    return "\n".join(lines).strip() + "\n"


def render_result_draft_markdown(payload: dict, dispatched_at: str, dispatch_path: Path) -> str:
    lines = [
        f"# Handoff Result Draft - {payload['task']}",
        "",
        f"- created_at: {dispatched_at}",
        "- status: pending",
        f"- source_agent: {payload['source_agent']}",
        f"- target_agent: {payload['target_agent']}",
        f"- task_type: {payload['task_type']}",
    ]
    if payload.get("project"):
        lines.append(f"- project: {payload['project']}")
    lines.append(f"- dispatch_path: {dispatch_path}")
    lines.extend(
        [
            "",
            "## Outcome",
            "TODO: success | partial | blocked | failed",
            "",
            "## Summary",
            "TODO: concise result summary",
            "",
            "## Recommendation",
            "Optional future routing recommendation",
            "",
            "## Score",
            "Optional float such as 0.91",
        ]
    )
    return "\n".join(lines).strip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Locally dispatch a subagent task into the target agent workspace.")
    parser.add_argument("--source-agent", default="main")
    parser.add_argument("--task", required=True)
    parser.add_argument("--task-type", default="")
    parser.add_argument("--project", default="")
    parser.add_argument("--capability", action="append", default=[])
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--note", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    payload = prepare_payload(
        source_agent=args.source_agent,
        task=args.task,
        task_type=args.task_type,
        project=args.project,
        capabilities=args.capability,
        limit=args.limit,
        note=args.note,
        write_daily=False,
    )
    dispatched_at = datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
    target_agent = payload["target_agent"]
    target_root = ROOT / "AGENTS" / target_agent
    inbox_dir = target_root / "INBOX"
    outbox_dir = target_root / "OUTBOX" / "PENDING"
    queue_path = target_root / "TASK-QUEUE.md"
    task_slug = slugify(payload["task"])
    dispatch_path = inbox_dir / f"{dispatched_at.replace(':', '-')}__{task_slug}.md"
    result_draft_path = outbox_dir / f"{dispatched_at.replace(':', '-')}__{task_slug}.md"
    todo_text = f"[dispatch] {payload['task']} (from {args.source_agent})"
    daily_path = DAILY / f"{datetime.now().strftime('%Y-%m-%d')}.md"
    payload["result_draft_path"] = str(result_draft_path)

    if not args.dry_run:
        write_text(dispatch_path, render_dispatch_markdown(payload, dispatched_at))
        write_text(result_draft_path, render_result_draft_markdown(payload, dispatched_at, dispatch_path))
        append_todo(queue_path, todo_text)
        daily_path = append_daily(
            f"""
## Dispatched Handoff
- source_agent：{args.source_agent}
- target_agent：{target_agent}
- task_type：{payload['task_type']}
- task：{payload['task']}
{f"- project：{payload['project']}" if payload.get('project') else ""}
- inbox_path：{dispatch_path}
- result_draft_path：{result_draft_path}
- route_reasons：{", ".join(payload.get('route_reasons', [])[:5])}
"""
        )

    result = {
        "dispatched": not args.dry_run,
        "source_agent": args.source_agent,
        "target_agent": target_agent,
        "task": payload["task"],
        "task_type": payload["task_type"],
        "project": payload.get("project", ""),
        "dispatch_path": str(dispatch_path),
        "result_draft_path": str(result_draft_path),
        "queue_path": str(queue_path),
        "daily": str(daily_path),
        "todo": todo_text,
        "payload": payload,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
