from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from agent_registry import get_agent_entry, list_heartbeat_agents, resolve_project_path
from workspace_paths import resolve_workspace_root

ROOT = resolve_workspace_root()
DAILY = ROOT / "DAILY"
CORE = ROOT / "CORE"


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def append_daily(text: str) -> None:
    today = datetime.now().strftime("%Y-%m-%d")
    target = DAILY / f"{today}.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_text(f"# DAILY LOG - {today}\n\n", encoding="utf-8")
    with target.open("a", encoding="utf-8") as handle:
        handle.write("\n" + text.strip() + "\n")


def extract_first_bullet(section_name: str, content: str) -> str:
    pattern = rf"## {re.escape(section_name)}\n((?:- .*\n?)*)"
    match = re.search(pattern, content)
    if not match:
        return ""
    lines = [line.strip()[2:] for line in match.group(1).splitlines() if line.strip().startswith("- ")]
    return lines[0] if lines else ""


def get_todos(content: str) -> list[str]:
    todo_match = re.search(r"## TODO\n((?:- \[.\] .*\n?)*)", content)
    if not todo_match:
        return []
    todos: list[str] = []
    for line in todo_match.group(1).splitlines():
        stripped = line.strip()
        if stripped.startswith("- [ ] "):
            todos.append(stripped[6:])
    return todos


def get_checkbox_items(section_name: str, content: str, marker: str = "- [ ] ") -> list[str]:
    match = re.search(rf"## {re.escape(section_name)}\n((?:- \[.\] .*\n?)*)", content)
    if not match:
        return []
    items: list[str] = []
    for line in match.group(1).splitlines():
        stripped = line.strip()
        if stripped.startswith(marker):
            items.append(stripped[len(marker):])
    return items


def replace_first_bullet(section_name: str, content: str, value: str) -> str:
    pattern = rf"(## {re.escape(section_name)}\n)(?:- .*\n?)?"
    replacement = rf"\1- {value}\n"
    if re.search(pattern, content):
        return re.sub(pattern, replacement, content)
    suffix = "" if content.endswith("\n") else "\n"
    return content + f"{suffix}\n## {section_name}\n- {value}\n"


def update_short_context(session_text: str, current_focus: str, suggestion: str) -> str:
    new_short = f"- 当前聚焦：{current_focus or '未定义'}；下一步：{suggestion}"
    pattern = r"(## Short Context\n)(?:- .*\n?)?"
    if re.search(pattern, session_text):
        return re.sub(pattern, rf"\1{new_short}\n", session_text)
    return session_text + f"\n## Short Context\n{new_short}\n"


def parse_dispatch(path: Path) -> dict[str, str]:
    content = read_text(path)
    data = {
        "task": path.stem,
        "source_agent": "",
        "target_agent": "",
        "task_type": "",
        "project": "",
        "result_draft_path": "",
        "brief": "",
        "prompt": "",
    }
    title_match = re.search(r"^# Handoff Dispatch - (.+)$", content, flags=re.MULTILINE)
    if title_match:
        data["task"] = title_match.group(1).strip()
    for key in ("source_agent", "target_agent", "task_type", "project", "result_draft_path"):
        bullet_match = re.search(rf"^- {key}: (.+)$", content, flags=re.MULTILINE)
        if bullet_match:
            data[key] = bullet_match.group(1).strip()
    brief_match = re.search(r"## Brief\n(.+?)(?:\n## |\Z)", content, flags=re.DOTALL)
    if brief_match:
        data["brief"] = brief_match.group(1).strip()
    prompt_match = re.search(r"## Prompt\n(.+?)(?:\n## |\Z)", content, flags=re.DOTALL)
    if prompt_match:
        data["prompt"] = prompt_match.group(1).strip()
    return data


def extract_section(name: str, content: str) -> str:
    match = re.search(rf"## {re.escape(name)}\n(.+?)(?:\n## |\Z)", content, flags=re.DOTALL)
    return match.group(1).strip() if match else ""


def is_placeholder(value: str) -> bool:
    normalized = value.strip()
    if not normalized:
        return True
    lowered = normalized.lower()
    return lowered.startswith("todo:") or lowered.startswith("optional ")


def move_dispatch_todo_to_doing(queue_text: str, task: str, source_agent: str) -> str:
    bullet = f"- [ ] [dispatch] {task} (from {source_agent})"
    if bullet not in queue_text:
        return queue_text
    cleaned = re.sub(rf"(?m)^{re.escape(bullet)}\n?", "", queue_text)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    pattern = r"(## DOING\n)((?:- \[.\] .*\n)*)"

    def repl(match: re.Match[str]) -> str:
        body = match.group(2)
        return f"{match.group(1)}{body}{bullet}\n"

    if re.search(pattern, cleaned):
        updated = re.sub(pattern, repl, cleaned, count=1)
    else:
        suffix = "" if cleaned.endswith("\n") else "\n"
        updated = cleaned + f"{suffix}\n## DOING\n{bullet}\n"
    return updated.rstrip() + "\n"


def complete_ready_results(agent: str) -> list[str]:
    pending_dir = ROOT / "AGENTS" / agent / "OUTBOX" / "PENDING"
    if not pending_dir.exists():
        return []

    script = Path(__file__).resolve().parent / "complete_subagent_handoff.py"
    completed: list[str] = []
    for path in sorted(pending_dir.glob("*.md")):
        content = read_text(path)
        outcome = extract_section("Outcome", content)
        summary = extract_section("Summary", content)
        if is_placeholder(outcome) or is_placeholder(summary):
            continue
        result = subprocess.run(
            [sys.executable, str(script), "--agent", agent, "--result-file", str(path)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            completed.append(f"结果回填失败：{path.name}")
            continue
        try:
            payload = json.loads(result.stdout)
            task = (
                payload.get("record", {})
                .get("candidate", {})
                .get("candidate_id", "")
            )
            completed.append(task or path.stem)
        except json.JSONDecodeError:
            completed.append(path.stem)
    return completed


def note_completed_results(session_path: Path, queue_path: Path, completed_count: int) -> None:
    if completed_count <= 0:
        return
    session_text = read_text(session_path)
    queue_text = read_text(queue_path)
    doing_items = get_checkbox_items("DOING", queue_text)
    todo_items = get_todos(queue_text)
    next_focus = doing_items[0] if doing_items else (todo_items[0] if todo_items else "等待下一次派发")
    next_step = "继续处理当前 DOING 项" if doing_items else (f"转到下一项：{next_focus}" if todo_items else "等待下一次派发")
    updated = session_text
    updated = replace_first_bullet("Current Focus", updated, next_focus)
    updated = replace_first_bullet("Stage", updated, "结果已回填")
    updated = replace_first_bullet("Latest Progress", updated, f"已自动回填 {completed_count} 条结果草稿")
    updated = replace_first_bullet("Next Step", updated, next_step)
    updated = update_short_context(updated, next_focus, next_step)
    session_path.write_text(updated, encoding="utf-8")


def claim_dispatch(agent_dir: Path, session_path: Path, queue_path: Path) -> dict[str, str]:
    inbox_dir = agent_dir / "INBOX"
    candidates = sorted(path for path in inbox_dir.glob("*.md") if path.is_file())
    if not candidates:
        return {}

    dispatch_path = candidates[0]
    payload = parse_dispatch(dispatch_path)
    session_text = read_text(session_path)
    queue_text = read_text(queue_path)

    current_focus = payload.get("task", "") or "处理派发任务"
    next_step = f"处理派发任务：{current_focus}"
    latest = f"已接收来自 {payload.get('source_agent', 'unknown')} 的派发任务，结果草稿待回填"
    stage = "派发接入"

    updated_session = session_text
    updated_session = replace_first_bullet("Current Focus", updated_session, current_focus)
    updated_session = replace_first_bullet("Stage", updated_session, stage)
    if payload.get("project"):
        updated_session = replace_first_bullet("Active Project", updated_session, payload["project"])
    updated_session = replace_first_bullet("Latest Progress", updated_session, latest)
    updated_session = replace_first_bullet("Next Step", updated_session, next_step)
    updated_session = update_short_context(updated_session, current_focus, next_step)
    session_path.write_text(updated_session, encoding="utf-8")

    updated_queue = move_dispatch_todo_to_doing(queue_text, payload.get("task", ""), payload.get("source_agent", ""))
    queue_path.write_text(updated_queue, encoding="utf-8")

    archive_dir = inbox_dir / "CLAIMED"
    archive_dir.mkdir(parents=True, exist_ok=True)
    archived_path = archive_dir / dispatch_path.name
    shutil.move(str(dispatch_path), str(archived_path))

    payload["claimed_path"] = str(archived_path)
    return payload


def resolve_self_improving_home() -> Path | None:
    override = os.environ.get("SELF_IMPROVING_XT_HOME")
    if override:
        candidate = Path(override).expanduser().resolve()
        if (candidate / "scripts" / "capture_proactive_heartbeat.py").exists():
            return candidate

    sibling = Path(__file__).resolve().parent.parent.parent / "self-improving-xt"
    if (sibling / "scripts" / "capture_proactive_heartbeat.py").exists():
        return sibling

    return None


def load_heartbeat_health_module():
    tool_root = resolve_self_improving_home()
    if tool_root is None:
        return None
    module_path = tool_root / "scripts" / "heartbeat_health.py"
    if not module_path.exists():
        return None
    spec = importlib.util.spec_from_file_location("heartbeat_health_shared", module_path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def maybe_capture_self_improve(agent: str) -> str:
    tool_root = resolve_self_improving_home()
    if tool_root is None:
        return ""

    script = tool_root / "scripts" / "capture_proactive_heartbeat.py"
    result = subprocess.run(
        [sys.executable, str(script), "--workspace-root", str(ROOT), "--agent", agent],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return f"策略候选写入失败：{result.stderr.strip() or result.stdout.strip()}"
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return "已写入 SELF-IMPROVE 策略候选"
    if payload.get("skipped"):
        return "跳过重复策略候选"
    strategy_kind = str(payload.get("strategy_kind", "")).strip()
    pruned = payload.get("pruned", [])
    summary = f"已写入 {strategy_kind or 'heartbeat'} 策略候选"
    if isinstance(pruned, list) and pruned:
        summary += f"，并替换 {len(pruned)} 条旧候选"
    return summary


def load_heartbeat_ledger_entry(agent: str) -> dict:
    health_module = load_heartbeat_health_module()
    if health_module is None:
        return {}
    payload = health_module.load_ledger(ROOT / "SELF-IMPROVE")
    rows = health_module.build_rows(payload)
    filtered = health_module.filter_rows(rows, agent=agent)
    return filtered[0] if filtered else {}


def maybe_detect_self_improve_alert(agent: str) -> str:
    entry = load_heartbeat_ledger_entry(agent)
    if not entry:
        return ""
    health_module = load_heartbeat_health_module()
    if health_module is None:
        return ""
    health = health_module.assess_health(entry)
    level = str(health.get("level", "ok"))
    reasons = health.get("reasons", [])
    recommendation = str(health.get("recommendation", "")).strip()
    if level == "ok" or not reasons:
        return ""
    return f"{level} | {'；'.join(reasons)} | 建议：{recommendation}"


def self_improve_health_level(agent: str) -> str:
    entry = load_heartbeat_ledger_entry(agent)
    if not entry:
        return "unknown"
    health_module = load_heartbeat_health_module()
    if health_module is None:
        return "unknown"
    health = health_module.assess_health(entry)
    return str(health.get("level", "ok"))


def maybe_maintain_self_improve() -> str:
    tool_root = resolve_self_improving_home()
    if tool_root is None:
        return ""

    script = Path(__file__).resolve().parent / "maintain_self_improve.py"
    result = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return f"self-improve 维护失败：{result.stderr.strip() or result.stdout.strip()}"
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return "已触发 self-improve 维护"
    promotion = payload.get("promotion", {}) if isinstance(payload, dict) else {}
    index = payload.get("index", {}) if isinstance(payload, dict) else {}
    pattern_count = len(promotion.get("patterns_built", [])) if isinstance(promotion.get("patterns_built", []), list) else 0
    promoted_count = len(promotion.get("promoted", [])) if isinstance(promotion.get("promoted", []), list) else 0
    catalog_count = index.get("count", 0)
    return f"已刷新 self-improve：patterns={pattern_count} promoted={promoted_count} catalog={catalog_count}"


def render_heartbeat_report(payload: dict[str, object]) -> str:
    lines = [
        "## Heartbeat Report",
        f"- agent：{payload.get('agent', '')}",
        f"- 当前任务：{payload.get('current_focus', '未定义') or '未定义'}",
        f"- 当前阶段：{payload.get('stage', '未定义') or '未定义'}",
        "- 最近进展：已执行状态巡检",
        f"- 阻塞：{payload.get('blocker', '无') or '无'}",
        f"- 建议下一步：{payload.get('suggestion', '建议先整理 SESSION-STATE') or '建议先整理 SESSION-STATE'}",
        f"- 是否需要用户确认：{payload.get('needs_user', '否') or '否'}",
    ]
    completion_status = str(payload.get("completion_status", "") or "").strip()
    maintenance_status = str(payload.get("maintenance_status", "") or "").strip()
    dispatch_status = str(payload.get("dispatch_status", "") or "").strip()
    self_improve_status = str(payload.get("self_improve_status", "") or "").strip()
    self_improve_alert = str(payload.get("self_improve_alert", "") or "").strip()
    if completion_status:
        lines.append(f"- completion：{completion_status}")
    if maintenance_status:
        lines.append(f"- maintenance：{maintenance_status}")
    if dispatch_status:
        lines.append(f"- dispatch：{dispatch_status}")
    if self_improve_status:
        lines.append(f"- self-improve：{self_improve_status}")
    if self_improve_alert:
        lines.append(f"- self-improve-alert：{self_improve_alert}")
    return "\n".join(lines)


def heartbeat(agent: str) -> dict[str, object]:
    agent_entry = get_agent_entry(ROOT, agent)
    agent_dir = ROOT / "AGENTS" / agent
    session_path = agent_dir / "SESSION-STATE.md"
    queue_path = agent_dir / "TASK-QUEUE.md"
    project_path = resolve_project_path(ROOT, agent_entry)
    completed_results = complete_ready_results(agent)
    note_completed_results(session_path, queue_path, len(completed_results))
    claimed_dispatch = claim_dispatch(agent_dir, session_path, queue_path)

    session = read_text(session_path)
    queue = read_text(queue_path)
    project_state = read_text(project_path) if project_path else ""

    current_focus = extract_first_bullet("Current Focus", session)
    stage = extract_first_bullet("Stage", session)
    next_step = extract_first_bullet("Next Step", session)
    blocker = extract_first_bullet("Blockers", session)
    project_hint = extract_first_bullet("Next", project_state) or extract_first_bullet("Rules", project_state)
    todos = get_todos(queue)

    suggestion = next_step or (todos[0] if todos else project_hint or "建议先整理 SESSION-STATE")
    needs_user = "是" if blocker and blocker != "无" else "否"
    self_improve_status = maybe_capture_self_improve(agent)
    self_improve_level = self_improve_health_level(agent)
    self_improve_alert = maybe_detect_self_improve_alert(agent)
    dispatch_status = ""
    completion_status = ""
    maintenance_status = ""
    if completed_results:
        completion_status = f"已自动回填 {len(completed_results)} 条结果草稿"
        maintenance_status = maybe_maintain_self_improve()
    if claimed_dispatch:
        dispatch_status = f"已接收 {claimed_dispatch.get('source_agent', 'unknown')} 派发任务：{claimed_dispatch.get('task', '')}"

    payload: dict[str, object] = {
        "agent": agent,
        "current_focus": current_focus,
        "stage": stage,
        "blocker": blocker,
        "suggestion": suggestion,
        "needs_user": needs_user,
        "completion_status": completion_status,
        "maintenance_status": maintenance_status,
        "dispatch_status": dispatch_status,
        "self_improve_status": self_improve_status,
        "self_improve_alert": self_improve_alert,
        "self_improve_level": self_improve_level,
        "completed_results_count": len(completed_results),
        "claimed_dispatch": bool(claimed_dispatch),
        "maintained_self_improve": bool(maintenance_status),
    }
    report = render_heartbeat_report(payload)
    append_daily(report)

    if session:
        updated = update_short_context(session, current_focus, suggestion)
        session_path.write_text(updated, encoding="utf-8")

    payload["report"] = report
    return payload


def render_fleet_summary(summary: dict[str, object]) -> str:
    lines = [
        "## Heartbeat Fleet Summary",
        f"- agents：{summary.get('agents', 0)}",
        f"- failures：{summary.get('failures', 0)}",
        f"- critical-alerts：{summary.get('critical_alerts', 0)}",
        f"- warning-alerts：{summary.get('warning_alerts', 0)}",
        f"- completed-results：{summary.get('completed_results', 0)}",
        f"- claimed-dispatches：{summary.get('claimed_dispatches', 0)}",
        f"- self-improve-maintained：{summary.get('maintained_runs', 0)}",
    ]
    failed_agents = summary.get("failed_agents", [])
    alerted_agents = summary.get("alerted_agents", [])
    if isinstance(failed_agents, list) and failed_agents:
        lines.append(f"- failed-agents：{', '.join(str(item) for item in failed_agents)}")
    if isinstance(alerted_agents, list) and alerted_agents:
        lines.append(f"- alerted-agents：{', '.join(str(item) for item in alerted_agents)}")
    return "\n".join(lines)


def alert_rank(level: str) -> int:
    return {"none": 0, "ok": 0, "warning": 1, "critical": 2}.get(level, 0)


def heartbeat_all(fail_on_alert: str = "none") -> int:
    failures = 0
    warning_alerts = 0
    critical_alerts = 0
    completed_results = 0
    claimed_dispatches = 0
    maintained_runs = 0
    failed_agents: list[str] = []
    alerted_agents: list[str] = []
    entries = list_heartbeat_agents(ROOT)
    for index, entry in enumerate(entries):
        agent_id = str(entry["id"])
        try:
            payload = heartbeat(agent_id)
            print(str(payload.get("report", "")))
            completed_results += int(payload.get("completed_results_count", 0) or 0)
            claimed_dispatches += 1 if payload.get("claimed_dispatch") else 0
            maintained_runs += 1 if payload.get("maintained_self_improve") else 0
            level = str(payload.get("self_improve_level", "ok"))
            if level == "critical":
                critical_alerts += 1
                alerted_agents.append(f"{agent_id}(critical)")
            elif level == "warning":
                warning_alerts += 1
                alerted_agents.append(f"{agent_id}(warning)")
        except Exception as exc:  # pragma: no cover - defensive CLI path
            failures += 1
            failed_agents.append(agent_id)
            print(f"## Heartbeat Report\n- agent：{agent_id}\n- error：{exc}", file=sys.stderr)
        if index != len(entries) - 1:
            print()
    summary = {
        "agents": len(entries),
        "failures": failures,
        "critical_alerts": critical_alerts,
        "warning_alerts": warning_alerts,
        "completed_results": completed_results,
        "claimed_dispatches": claimed_dispatches,
        "maintained_runs": maintained_runs,
        "failed_agents": failed_agents,
        "alerted_agents": alerted_agents,
    }
    print()
    print(render_fleet_summary(summary))
    if failures:
        return failures
    max_alert_level = "critical" if critical_alerts else ("warning" if warning_alerts else "ok")
    if alert_rank(max_alert_level) >= alert_rank(fail_on_alert):
        return 1 if fail_on_alert != "none" and max_alert_level != "ok" else 0
    return 0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--fail-on-alert", choices=("none", "warning", "critical"), default="none")
    args = parser.parse_args()
    if args.list:
        for entry in list_heartbeat_agents(ROOT):
            print(str(entry["id"]))
        return
    if args.all:
        failures = heartbeat_all(fail_on_alert=args.fail_on_alert)
        if failures:
            raise SystemExit(1)
        return
    if not args.agent:
        raise SystemExit("--agent is required unless --list or --all is used")
    payload = heartbeat(args.agent)
    print(str(payload.get("report", "")))


if __name__ == "__main__":
    main()
