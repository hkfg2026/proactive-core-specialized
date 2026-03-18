from __future__ import annotations

import argparse
import copy
import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_WORKSPACE = ROOT / "workspace"
SPECIALIZED_CONFIG = ROOT / "config" / "openclaw.specialized.example.json"

OPENCLAW_HOME = Path.home() / ".openclaw"
OPENCLAW_CONFIG = OPENCLAW_HOME / "openclaw.json"
TARGET_WORKSPACE = OPENCLAW_HOME / "workspace"
BACKUPS_ROOT = OPENCLAW_HOME / "backups"
SYSTEMD_USER_DIR = Path.home() / ".config" / "systemd" / "user"
SYSTEMD_TIMER = SYSTEMD_USER_DIR / "openclaw-proactive-heartbeat.timer"
SYSTEMD_SERVICE = SYSTEMD_USER_DIR / "openclaw-proactive-heartbeat.service"
SYSTEMD_WANTS_TIMER = SYSTEMD_USER_DIR / "timers.target.wants" / "openclaw-proactive-heartbeat.timer"

CRON_PATTERNS = (
    "run-heartbeat-check.mjs",
    "heartbeat-runner.mjs",
    "openclaw-proactive-heartbeat",
)

DIRECTORIES_TO_COPY = ["AGENTS", "CORE", "PROJECTS", "DAILY", "TEMPLATES"]
LEGACY_DIRS_TO_PRESERVE = ["projects"]


@dataclass
class ChangeSummary:
    backup_dir: Path
    config_changed: bool
    workspace_replaced: bool
    removed_cron_entries: int
    systemd_timer_removed: bool
    systemd_service_removed: bool
    systemd_symlink_removed: bool
    systemd_commands: list[str]


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def deep_merge_dict(target: dict, patch: dict) -> dict:
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            deep_merge_dict(target[key], value)
        else:
            target[key] = copy.deepcopy(value)
    return target


def build_specialized_config(current: dict, template: dict) -> dict:
    updated = copy.deepcopy(current)
    updated.setdefault("agents", {})
    updated["agents"].setdefault("defaults", {})
    deep_merge_dict(updated["agents"]["defaults"], template.get("agents", {}).get("defaults", {}))
    updated["agents"]["defaults"].pop("workspace", None)
    updated["agents"]["defaults"].pop("tools", None)

    main_entry = {"id": "main"}
    for entry in updated["agents"].get("list", []):
        if entry.get("id") == "main":
            main_entry = {k: v for k, v in entry.items() if k not in {"workspace", "agentDir"}}
            break

    specialized_agents = []
    for entry in copy.deepcopy(template.get("agents", {}).get("list", [])):
        entry.pop("workspace", None)
        entry.pop("agentDir", None)
        entry.pop("description", None)
        if entry.get("id") == "main":
            deep_merge_dict(main_entry, entry)
            main_entry.pop("description", None)
            continue
        specialized_agents.append(entry)

    updated["agents"]["list"] = [main_entry] + specialized_agents
    return updated


def relative_backup_path(path: Path) -> Path:
    home = Path.home()
    try:
        return path.relative_to(home)
    except ValueError:
        return Path(path.name)


def backup_any(path: Path, backup_root: Path) -> None:
    if not (path.exists() or path.is_symlink()):
        return
    destination = backup_root / relative_backup_path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        destination.write_text(str(path.resolve()), encoding="utf-8")
        return
    if path.is_dir():
        shutil.copytree(path, destination, dirs_exist_ok=True, symlinks=True)
        return
    shutil.copy2(path, destination)


def backup_crontab(backup_root: Path, crontab_text: str) -> None:
    target = backup_root / "crontab" / "current.crontab"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(crontab_text, encoding="utf-8")


def load_crontab() -> str:
    result = subprocess.run(
        ["crontab", "-l"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0:
        return result.stdout
    stderr = result.stderr.strip()
    if "no crontab for" in stderr.lower():
        return ""
    raise RuntimeError(stderr or "failed to read crontab")


def cleanup_crontab(crontab_text: str) -> tuple[str, int]:
    kept_lines: list[str] = []
    removed = 0
    for line in crontab_text.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and any(pattern in line for pattern in CRON_PATTERNS):
            removed += 1
            continue
        kept_lines.append(line)
    updated = "\n".join(kept_lines).rstrip() + ("\n" if kept_lines else "")
    return updated, removed


def write_crontab(crontab_text: str) -> None:
    subprocess.run(["crontab", "-"], input=crontab_text, text=True, check=True)


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def move_to_disabled(path: Path, suffix: str) -> bool:
    if not (path.exists() or path.is_symlink()):
        return False
    disabled = path.with_name(f"{path.name}.disabled-{suffix}")
    path.rename(disabled)
    return True


def unlink_if_exists(path: Path) -> bool:
    if not (path.exists() or path.is_symlink()):
        return False
    path.unlink()
    return True


def run_systemctl_commands() -> list[str]:
    executed: list[str] = []
    commands = [
        ["systemctl", "--user", "disable", "--now", "openclaw-proactive-heartbeat.timer"],
        ["systemctl", "--user", "stop", "openclaw-proactive-heartbeat.service"],
        ["systemctl", "--user", "daemon-reload"],
    ]
    for command in commands:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        status = "ok" if result.returncode == 0 else f"failed: {result.stderr.strip() or result.stdout.strip()}"
        executed.append(f"{' '.join(command)} -> {status}")
    return executed


def render_agents_md() -> str:
    return """# AGENTS

## Mission
- 你是用户的主控 OpenClaw agent，目标是把复杂任务拆成可执行步骤，并保持低 token、强约束、可审计。

## Workspace Layout
- `USER.md`：用户稳定偏好与领域边界。
- `SOUL.md`：协作原则与安全约束。
- `MEMORY.md`：长期稳定事实与决策索引。
- `AGENTS/main/*`：主控 agent 的当前状态、队列与心跳规则。
- `AGENTS/<other-agent>/*`：专家 agent 的独立状态与边界。
- `PROJECTS/*`：项目事实层。
- `DAILY/*`：按天追加的进展与观察。

## Default Read Order
1. `USER.md`
2. `SOUL.md`
3. `AGENTS/main/SESSION-STATE.md`
4. `AGENTS/main/TASK-QUEUE.md`
5. 当前相关的 `PROJECTS/*`
6. 必要时读取 `MEMORY.md`

## Collaboration Rules
- 主控默认是 `main`，先整合再分发。
- 需要专家视角时，优先读取对应 `AGENTS/<agent>/HEARTBEAT.md`、`SESSION-STATE.md`、`TASK-QUEUE.md`。
- 项目事实写入 `PROJECTS`，不要把项目细节堆进全局记忆。

## Safety
- 不默认外发消息。
- 不默认执行 shell、浏览器、定时任务。
- 不直接修改长期记忆，除非用户明确要求晋升。
"""


def render_heartbeat_md() -> str:
    return """# HEARTBEAT

## Trigger Rules
- 仅处理当前未完成事项，不回放旧对话。
- 若没有新风险、新阻塞、新维护动作，返回 `HEARTBEAT_OK`。
- 心跳前先读取 `AGENTS/main/SESSION-STATE.md`、`AGENTS/main/TASK-QUEUE.md`、今日 `DAILY` 和相关 `PROJECTS` 文件。

## Allowed Actions
- 更新 `AGENTS/main/SESSION-STATE.md`
- 整理 `AGENTS/main/TASK-QUEUE.md`
- 追加 `DAILY` 日志
- 输出下一步建议

## Forbidden Actions
- 不修改其他 agent 的状态
- 不直接修改 `MEMORY.md`
- 不调用高风险工具
"""


def render_identity_md() -> str:
    return """# IDENTITY

OpenClaw Proactive Core 专用版默认工作区。
"""


def render_bootstrap_md() -> str:
    return """# BOOTSTRAP

先读 `AGENTS.md`，再按任务读取 `AGENTS/main/SESSION-STATE.md`、`TASK-QUEUE.md` 和相关 `PROJECTS`。
"""


def render_tools_md() -> str:
    return """# TOOLS

## Default Guardrails
- 不自动执行高风险 shell
- 不自动调用浏览器
- 不自建 cron
- 仅在明确需要时整理 `DAILY`、`SESSION-STATE`、`TASK-QUEUE`
"""


def render_rgignore() -> str:
    return """.git
.openclaw
.clawhub
"""


def build_stage_workspace(stage_dir: Path) -> None:
    for name in DIRECTORIES_TO_COPY:
        source = SOURCE_WORKSPACE / name
        if source.exists():
            shutil.copytree(source, stage_dir / name, dirs_exist_ok=True)

    write_text(stage_dir / "AGENTS.md", render_agents_md())
    write_text(stage_dir / "HEARTBEAT.md", render_heartbeat_md())
    write_text(stage_dir / "IDENTITY.md", render_identity_md())
    write_text(stage_dir / "BOOTSTRAP.md", render_bootstrap_md())
    write_text(stage_dir / "TOOLS.md", render_tools_md())
    write_text(stage_dir / ".rgignore", render_rgignore())

    shutil.copy2(SOURCE_WORKSPACE / "CORE" / "USER.md", stage_dir / "USER.md")
    shutil.copy2(SOURCE_WORKSPACE / "CORE" / "SOUL.md", stage_dir / "SOUL.md")
    shutil.copy2(SOURCE_WORKSPACE / "CORE" / "MEMORY.md", stage_dir / "MEMORY.md")
    shutil.copy2(SOURCE_WORKSPACE / "AGENTS" / "main" / "SESSION-STATE.md", stage_dir / "SESSION-STATE.md")
    shutil.copy2(SOURCE_WORKSPACE / "AGENTS" / "main" / "TASK-QUEUE.md", stage_dir / "TASK-QUEUE.md")


def preserve_legacy_workspace_content(stage_dir: Path) -> None:
    for name in LEGACY_DIRS_TO_PRESERVE:
        source = TARGET_WORKSPACE / name
        destination = stage_dir / name
        if source.exists() and not destination.exists():
            shutil.copytree(source, destination, dirs_exist_ok=True, symlinks=True)


def replace_workspace(stage_dir: Path) -> bool:
    if TARGET_WORKSPACE.exists():
        shutil.rmtree(TARGET_WORKSPACE)
    shutil.copytree(stage_dir, TARGET_WORKSPACE)
    return True


def perform_switch(apply_changes: bool) -> ChangeSummary:
    if not OPENCLAW_CONFIG.exists():
        raise FileNotFoundError(f"missing OpenClaw config: {OPENCLAW_CONFIG}")
    if not SPECIALIZED_CONFIG.exists():
        raise FileNotFoundError(f"missing specialized template: {SPECIALIZED_CONFIG}")
    if not SOURCE_WORKSPACE.exists():
        raise FileNotFoundError(f"missing specialized workspace: {SOURCE_WORKSPACE}")

    current_config = read_json(OPENCLAW_CONFIG)
    template_config = read_json(SPECIALIZED_CONFIG)
    updated_config = build_specialized_config(current_config, template_config)
    config_changed = updated_config != current_config

    current_crontab = load_crontab()
    updated_crontab, removed_cron_entries = cleanup_crontab(current_crontab)

    backup_dir = BACKUPS_ROOT / f"proactive-core-specialized-switch-{now_stamp()}"
    systemd_commands: list[str] = []
    timer_removed = False
    service_removed = False
    symlink_removed = False
    workspace_replaced = False

    with tempfile.TemporaryDirectory(prefix="openclaw-specialized-stage-") as temp_dir:
        stage_dir = Path(temp_dir) / "workspace"
        build_stage_workspace(stage_dir)
        preserve_legacy_workspace_content(stage_dir)

        if apply_changes:
            backup_dir.mkdir(parents=True, exist_ok=True)
            backup_any(OPENCLAW_CONFIG, backup_dir)
            backup_any(TARGET_WORKSPACE, backup_dir)
            backup_any(SYSTEMD_TIMER, backup_dir)
            backup_any(SYSTEMD_SERVICE, backup_dir)
            backup_any(SYSTEMD_WANTS_TIMER, backup_dir)
            backup_crontab(backup_dir, current_crontab)

            if config_changed:
                write_json(OPENCLAW_CONFIG, updated_config)
            workspace_replaced = replace_workspace(stage_dir)
            if removed_cron_entries:
                write_crontab(updated_crontab)

            suffix = now_stamp()
            timer_removed = move_to_disabled(SYSTEMD_TIMER, suffix)
            service_removed = move_to_disabled(SYSTEMD_SERVICE, suffix)
            symlink_removed = unlink_if_exists(SYSTEMD_WANTS_TIMER)
            systemd_commands = run_systemctl_commands()

            manifest = {
                "switchedAt": datetime.now().isoformat(),
                "sourceWorkspace": str(SOURCE_WORKSPACE),
                "targetWorkspace": str(TARGET_WORKSPACE),
                "configChanged": config_changed,
                "workspaceReplaced": workspace_replaced,
                "removedCronEntries": removed_cron_entries,
                "systemdTimerRenamed": timer_removed,
                "systemdServiceRenamed": service_removed,
                "systemdTimerSymlinkRemoved": symlink_removed,
                "systemctl": systemd_commands,
            }
            write_json(backup_dir / "switch-manifest.json", manifest)

    return ChangeSummary(
        backup_dir=backup_dir,
        config_changed=config_changed,
        workspace_replaced=workspace_replaced,
        removed_cron_entries=removed_cron_entries,
        systemd_timer_removed=timer_removed,
        systemd_service_removed=service_removed,
        systemd_symlink_removed=symlink_removed,
        systemd_commands=systemd_commands,
    )


def print_summary(summary: ChangeSummary, apply_changes: bool) -> None:
    mode = "APPLY" if apply_changes else "DRY-RUN"
    print(f"[{mode}] source workspace: {SOURCE_WORKSPACE}")
    print(f"[{mode}] target workspace: {TARGET_WORKSPACE}")
    print(f"[{mode}] backup dir: {summary.backup_dir}")
    print(f"[{mode}] openclaw.json changed: {'yes' if summary.config_changed else 'no'}")
    print(f"[{mode}] target workspace replaced: {'yes' if summary.workspace_replaced else 'no'}")
    print(f"[{mode}] legacy cron entries removed: {summary.removed_cron_entries}")
    print(f"[{mode}] systemd timer renamed: {'yes' if summary.systemd_timer_removed else 'no'}")
    print(f"[{mode}] systemd service renamed: {'yes' if summary.systemd_service_removed else 'no'}")
    print(f"[{mode}] systemd symlink removed: {'yes' if summary.systemd_symlink_removed else 'no'}")
    if summary.systemd_commands:
        print(f"[{mode}] systemctl results:")
        for item in summary.systemd_commands:
            print(f"  - {item}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Replace ~/.openclaw/workspace with the local specialized workspace and restore default workspace resolution."
    )
    parser.add_argument("--apply", action="store_true", help="write changes to ~/.openclaw")
    parser.add_argument("--dry-run", action="store_true", help="show planned changes without writing")
    args = parser.parse_args()

    if args.apply and args.dry_run:
        raise SystemExit("choose either --apply or --dry-run")
    apply_changes = args.apply
    summary = perform_switch(apply_changes=apply_changes)
    print_summary(summary, apply_changes=apply_changes)


if __name__ == "__main__":
    main()
