from __future__ import annotations

import argparse

from agent_registry import heartbeat_interval_minutes, list_heartbeat_agents
from workspace_paths import resolve_workspace_root

ROOT = resolve_workspace_root()


def render_cron_line(repo_path: str, python_bin: str, agent_id: str, interval: int, offset: int) -> str:
    log_name = agent_id.replace("/", "_").replace(":", "_").replace(" ", "_")
    if interval < 60:
        minute = offset % interval
        schedule = f"{minute}-59/{interval} * * * *"
    elif interval % 1440 == 0:
        day_interval = max(1, interval // 1440)
        minute = (10 + offset) % 60
        hour = (2 + (offset // 6)) % 24
        schedule = f"{minute} {hour} */{day_interval} * *"
    else:
        hour_interval = max(1, interval // 60)
        minute = (offset * 5) % 60
        schedule = f"{minute} */{hour_interval} * * *"

    return (
        f"{schedule} cd {repo_path} && {python_bin} scripts/heartbeat_runner.py --agent {agent_id} "
        f">> /tmp/proactive_{log_name}.log 2>&1"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Render heartbeat cron lines from the agent registry.")
    parser.add_argument("--repo-path", default="/path/to/proactive-core-specialized")
    parser.add_argument("--python-bin", default="/usr/bin/python3")
    args = parser.parse_args()

    lines = ["# 由 scripts/generate_heartbeat_schedule.py 根据 AGENT-REGISTRY/agents.json 生成"]
    for index, entry in enumerate(list_heartbeat_agents(ROOT)):
        interval = heartbeat_interval_minutes(entry)
        if not interval:
            continue
        lines.append(render_cron_line(args.repo_path, args.python_bin, str(entry["id"]), interval, index))

    lines.append("")
    lines.append("# 每天聚合一次 self-improve 候选并刷新索引")
    lines.append(
        f"10 2 * * * cd {args.repo_path} && SELF_IMPROVING_XT_HOME=/path/to/self-improving-xt "
        f"{args.python_bin} scripts/maintain_self_improve.py >> /tmp/proactive_self_improve.log 2>&1"
    )
    lines.append("")
    lines.append("# 每天巡检一次 self-improve 健康；达到 critical 时返回非零退出码")
    lines.append(
        f"20 2 * * * cd {args.repo_path} && SELF_IMPROVING_XT_HOME=/path/to/self-improving-xt "
        f"{args.python_bin} scripts/doctor_self_improve.py --alerts-only --fail-on critical "
        f">> /tmp/proactive_self_improve_doctor.log 2>&1"
    )
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
