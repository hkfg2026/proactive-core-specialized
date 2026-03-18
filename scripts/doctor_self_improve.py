from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from workspace_paths import resolve_workspace_root

ROOT = resolve_workspace_root()
SELF_IMPROVE_ROOT = ROOT / "SELF-IMPROVE"


def resolve_self_improving_home() -> Path | None:
    override = os.environ.get("SELF_IMPROVING_XT_HOME")
    if override:
        candidate = Path(override).expanduser().resolve()
        if (candidate / "scripts" / "doctor_heartbeat_health.py").exists():
            return candidate

    sibling = Path(__file__).resolve().parent.parent.parent / "self-improving-xt"
    if (sibling / "scripts" / "doctor_heartbeat_health.py").exists():
        return sibling

    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Run self-improve heartbeat health checks for the current workspace.")
    parser.add_argument("--agent")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--alerts-only", action="store_true")
    parser.add_argument("--fail-on", choices=("none", "warning", "critical"), default="critical")
    args = parser.parse_args()

    tool_root = resolve_self_improving_home()
    if tool_root is None:
        raise SystemExit("self-improving-xt is unavailable. Set SELF_IMPROVING_XT_HOME first.")

    command = [
        sys.executable,
        str(tool_root / "scripts" / "doctor_heartbeat_health.py"),
        "--root",
        str(SELF_IMPROVE_ROOT),
        "--limit",
        str(args.limit),
        "--fail-on",
        args.fail_on,
    ]
    if args.agent:
        command.extend(["--agent", args.agent])
    if args.json:
        command.append("--json")
    if args.alerts_only:
        command.append("--alerts-only")

    result = subprocess.run(command, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout, end="")
    if result.returncode != 0:
        if result.stderr:
            print(result.stderr.strip(), file=sys.stderr)
        return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
