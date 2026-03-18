from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from agent_registry import get_agent_entry, infer_project_value, infer_task_type, resolve_project_path
from recommend_subagent import recommend_payload
from workspace_paths import resolve_workspace_root

ROOT = resolve_workspace_root()
DAILY = ROOT / "DAILY"


def read_text(path: Path | None) -> str:
    if path is None or not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def extract_first_bullet(section_name: str, content: str) -> str:
    marker = f"## {section_name}"
    if marker not in content:
        return ""
    section = content.split(marker, 1)[1]
    lines = []
    for line in section.splitlines()[1:]:
        stripped = line.strip()
        if stripped.startswith("## "):
            break
        if stripped.startswith("- "):
            lines.append(stripped[2:])
    return lines[0] if lines else ""


def get_todos(content: str) -> list[str]:
    marker = "## TODO"
    if marker not in content:
        return []
    section = content.split(marker, 1)[1]
    items: list[str] = []
    for line in section.splitlines()[1:]:
        stripped = line.strip()
        if stripped.startswith("## "):
            break
        if stripped.startswith("- [ ] "):
            items.append(stripped[6:])
    return items


def shell_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def append_daily(text: str) -> Path:
    today = datetime.now().strftime("%Y-%m-%d")
    target = DAILY / f"{today}.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_text(f"# DAILY LOG - {today}\n\n", encoding="utf-8")
    with target.open("a", encoding="utf-8") as handle:
        handle.write("\n" + text.strip() + "\n")
    return target


def build_handoff_brief(source_agent: str, target_agent: str, task: str, context: dict, route_reasons: list[str]) -> str:
    parts = [
        f"{source_agent} 将任务交给 {target_agent}：{task}",
    ]
    if context.get("current_focus"):
        parts.append(f"当前主控聚焦：{context['current_focus']}")
    if context.get("next_step"):
        parts.append(f"当前下一步：{context['next_step']}")
    if route_reasons:
        parts.append(f"路由依据：{', '.join(route_reasons[:4])}")
    return "；".join(parts)


def build_handoff_prompt(task: str, task_type: str, context: dict, route_reasons: list[str], note: str) -> str:
    lines = [
        f"Task: {task}",
        f"Task Type: {task_type or 'general'}",
    ]
    if context.get("project"):
        lines.append(f"Project: {context['project']}")
    if context.get("current_focus"):
        lines.append(f"Current Focus: {context['current_focus']}")
    if context.get("stage"):
        lines.append(f"Stage: {context['stage']}")
    if context.get("next_step"):
        lines.append(f"Expected Next Step: {context['next_step']}")
    if context.get("project_next"):
        lines.append(f"Project Hint: {context['project_next']}")
    if context.get("top_todos"):
        lines.append(f"Top TODOs: {'; '.join(context['top_todos'])}")
    if context.get("blockers") and context["blockers"] != "无":
        lines.append(f"Known Blockers: {context['blockers']}")
    if route_reasons:
        lines.append(f"Why you were selected: {', '.join(route_reasons[:5])}")
    if note:
        lines.append(f"Requester Note: {note}")
    lines.append("Return: concise findings, risks, and the next action recommendation.")
    return "\n".join(lines)


def prepare_payload(
    source_agent: str,
    task: str,
    task_type: str = "",
    project: str = "",
    capabilities: list[str] | None = None,
    limit: int = 3,
    note: str = "",
    write_daily: bool = False,
) -> dict:
    capabilities = capabilities or []
    task_type = infer_task_type(ROOT, source_agent, source_agent, task_type)
    project = infer_project_value(ROOT, source_agent, source_agent, project)
    recommendation = recommend_payload(
        source_agent=source_agent,
        task_type=task_type,
        task=task,
        project=project,
        capabilities=capabilities,
        limit=limit,
        include_source=False,
    )
    target_agent = recommendation.get("recommended_agent", "")
    if not target_agent:
        raise RuntimeError("no target agent could be recommended")

    source_entry = get_agent_entry(ROOT, source_agent)
    project_path = resolve_project_path(ROOT, source_entry)
    session_text = read_text(ROOT / "AGENTS" / source_agent / "SESSION-STATE.md")
    queue_text = read_text(ROOT / "AGENTS" / source_agent / "TASK-QUEUE.md")
    project_text = read_text(project_path)

    context = {
        "project": project or extract_first_bullet("Active Project", session_text),
        "current_focus": extract_first_bullet("Current Focus", session_text),
        "stage": extract_first_bullet("Stage", session_text),
        "next_step": extract_first_bullet("Next Step", session_text),
        "blockers": extract_first_bullet("Blockers", session_text),
        "project_next": extract_first_bullet("Next", project_text) or extract_first_bullet("Progress", project_text),
        "top_todos": get_todos(queue_text)[:3],
    }
    top_candidate = recommendation["candidates"][0]
    route_reasons = list(top_candidate.get("reasons", []))
    handoff_brief = build_handoff_brief(source_agent, target_agent, task, context, route_reasons)
    handoff_prompt = build_handoff_prompt(task, task_type, context, route_reasons, note)

    record_command = [
        "python3",
        "scripts/record_subagent_handoff.py",
        "--source-agent",
        source_agent,
        "--target-agent",
        target_agent,
        "--task",
        task,
        "--outcome",
        "success",
        "--summary",
        "TODO: fill actual result summary",
    ]
    if project:
        record_command.extend(["--project", project])
    if task_type:
        record_command.extend(["--task-type", task_type])

    payload = {
        "source_agent": source_agent,
        "target_agent": target_agent,
        "task_type": task_type or "general",
        "task": task,
        "project": project,
        "required_capabilities": recommendation.get("required_capabilities", []),
        "route_reasons": route_reasons,
        "context": context,
        "handoff_brief": handoff_brief,
        "handoff_prompt": handoff_prompt,
        "alternatives": recommendation.get("candidates", [])[1:],
        "suggested_record_command": " ".join(shell_quote(part) for part in record_command),
    }

    if write_daily:
        daily_path = append_daily(
            f"""
## Planned Handoff
- source_agent：{source_agent}
- target_agent：{target_agent}
- task_type：{task_type or 'general'}
- task：{task}
{f"- project：{project}" if project else ""}
- route_reasons：{", ".join(route_reasons[:5]) if route_reasons else "none"}
"""
        )
        payload["daily"] = str(daily_path)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto-select a target subagent and prepare a minimal handoff packet.")
    parser.add_argument("--source-agent", default="main")
    parser.add_argument("--task", required=True)
    parser.add_argument("--task-type", default="")
    parser.add_argument("--project", default="")
    parser.add_argument("--capability", action="append", default=[])
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--note", default="")
    parser.add_argument("--write-daily", action="store_true")
    args = parser.parse_args()

    payload = prepare_payload(
        source_agent=args.source_agent,
        task=args.task,
        task_type=args.task_type,
        project=args.project,
        capabilities=args.capability,
        limit=args.limit,
        note=args.note,
        write_daily=args.write_daily,
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
