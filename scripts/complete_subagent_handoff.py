from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from workspace_paths import resolve_workspace_root

ROOT = resolve_workspace_root()

VALID_OUTCOMES = {"success", "partial", "blocked", "failed"}


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def move_dispatch_to_done(queue_text: str, task: str, source_agent: str) -> str:
    bullet = f"- [ ] [dispatch] {task} (from {source_agent})"
    cleaned = re.sub(rf"(?m)^{re.escape(bullet)}\n?", "", queue_text)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    pattern = r"(## DONE\n)((?:- \[.\] .*\n)*)"

    def repl(match: re.Match[str]) -> str:
        body = match.group(2)
        return f"{match.group(1)}{body}- [x] [dispatch] {task} (from {source_agent})\n"

    if re.search(pattern, cleaned):
        updated = re.sub(pattern, repl, cleaned, count=1)
    else:
        suffix = "" if cleaned.endswith("\n") else "\n"
        updated = cleaned + f"{suffix}\n## DONE\n- [x] [dispatch] {task} (from {source_agent})\n"
    return updated.rstrip() + "\n"


def find_pending_result(agent: str) -> Path:
    root = ROOT / "AGENTS" / agent / "OUTBOX" / "PENDING"
    candidates = sorted(path for path in root.glob("*.md") if path.is_file())
    if not candidates:
        raise SystemExit(f"no pending result draft found for {agent}")
    return candidates[0]


def extract_bullet(key: str, content: str) -> str:
    match = re.search(rf"^- {re.escape(key)}: (.+)$", content, flags=re.MULTILINE)
    return match.group(1).strip() if match else ""


def extract_section(name: str, content: str) -> str:
    match = re.search(rf"## {re.escape(name)}\n(.+?)(?:\n## |\Z)", content, flags=re.DOTALL)
    return match.group(1).strip() if match else ""


def replace_bullet(key: str, content: str, value: str) -> str:
    pattern = rf"(^- {re.escape(key)}: ).+$"
    if re.search(pattern, content, flags=re.MULTILINE):
        return re.sub(pattern, lambda match: f"{match.group(1)}{value}", content, flags=re.MULTILINE)
    suffix = "" if content.endswith("\n") else "\n"
    return content + f"{suffix}- {key}: {value}\n"


def replace_section(name: str, content: str, value: str) -> str:
    pattern = rf"(## {re.escape(name)}\n)(.+?)(?=\n## |\Z)"
    if re.search(pattern, content, flags=re.DOTALL):
        return re.sub(pattern, lambda match: f"{match.group(1)}{value}\n", content, flags=re.DOTALL)
    suffix = "" if content.endswith("\n") else "\n"
    return content + f"{suffix}\n## {name}\n{value}\n"


def is_placeholder(value: str) -> bool:
    normalized = value.strip()
    if not normalized:
        return True
    lowered = normalized.lower()
    return lowered.startswith("todo:") or lowered.startswith("optional ")


def main() -> int:
    parser = argparse.ArgumentParser(description="Complete one pending subagent handoff result draft and record it.")
    parser.add_argument("--agent", required=True)
    parser.add_argument("--result-file", default="")
    parser.add_argument("--outcome", default="")
    parser.add_argument("--summary", default="")
    parser.add_argument("--recommendation", default="")
    parser.add_argument("--score", type=float)
    args = parser.parse_args()

    result_path = Path(args.result_file).expanduser().resolve() if args.result_file else find_pending_result(args.agent)
    content = read_text(result_path)
    if not content:
        raise SystemExit(f"result draft not found: {result_path}")

    source_agent = extract_bullet("source_agent", content)
    target_agent = extract_bullet("target_agent", content) or args.agent
    task_type = extract_bullet("task_type", content)
    task = ""
    title_match = re.search(r"^# Handoff Result Draft - (.+)$", content, flags=re.MULTILINE)
    if title_match:
        task = title_match.group(1).strip()
    if not task:
        task = extract_section("Summary", content)
    project = extract_bullet("project", content)

    outcome = args.outcome.strip() or extract_section("Outcome", content)
    summary = args.summary.strip() or extract_section("Summary", content)
    recommendation = args.recommendation.strip() or extract_section("Recommendation", content)
    score_text = str(args.score) if args.score is not None else extract_section("Score", content)

    if is_placeholder(outcome):
        raise SystemExit("outcome is still empty or placeholder")
    outcome = outcome.strip().lower()
    if outcome not in VALID_OUTCOMES:
        raise SystemExit(f"invalid outcome: {outcome}")
    if is_placeholder(summary):
        raise SystemExit("summary is still empty or placeholder")

    local_script = Path(__file__).resolve().parent / "record_subagent_handoff.py"
    command = [
        sys.executable,
        str(local_script),
        "--source-agent",
        source_agent,
        "--target-agent",
        target_agent,
        "--task-type",
        task_type,
        "--task",
        task,
        "--outcome",
        outcome,
        "--summary",
        summary,
    ]
    if recommendation and not is_placeholder(recommendation):
        command.extend(["--recommendation", recommendation])
    if project:
        command.extend(["--project", project])
    if score_text and not is_placeholder(score_text):
        try:
            float(score_text)
        except ValueError as exc:
            raise SystemExit(f"invalid score: {score_text}") from exc
        command.extend(["--score", score_text.strip()])

    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or result.stdout.strip() or "record_subagent_handoff.py failed")

    recorded_payload = json.loads(result.stdout)
    updated = content
    updated = replace_bullet("status", updated, "recorded")
    updated = replace_bullet("recorded_at", updated, datetime.utcnow().replace(microsecond=0).isoformat() + "Z")
    updated = replace_section("Outcome", updated, outcome)
    updated = replace_section("Summary", updated, summary)
    updated = replace_section("Recommendation", updated, recommendation if recommendation and not is_placeholder(recommendation) else "")
    updated = replace_section("Score", updated, score_text.strip() if score_text and not is_placeholder(score_text) else "")

    recorded_dir = result_path.parent.parent / "RECORDED"
    recorded_dir.mkdir(parents=True, exist_ok=True)
    recorded_path = recorded_dir / result_path.name
    write_text(recorded_path, updated)
    result_path.unlink()

    queue_path = ROOT / "AGENTS" / args.agent / "TASK-QUEUE.md"
    queue_text = read_text(queue_path)
    if queue_text:
        write_text(queue_path, move_dispatch_to_done(queue_text, task, source_agent))

    print(
        json.dumps(
            {
                "completed": True,
                "agent": args.agent,
                "result_file": str(recorded_path),
                "record": recorded_payload,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
