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
        if (candidate / "scripts" / "inspect_heartbeat_ledger.py").exists():
            return candidate

    sibling = Path(__file__).resolve().parent.parent.parent / "self-improving-xt"
    if (sibling / "scripts" / "inspect_heartbeat_ledger.py").exists():
        return sibling

    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect the current workspace heartbeat dedupe ledger.")
    parser.add_argument("--agent")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--alerts-only", action="store_true")
    args = parser.parse_args()

    tool_root = resolve_self_improving_home()
    if tool_root is None:
        raise SystemExit("self-improving-xt is unavailable. Set SELF_IMPROVING_XT_HOME first.")

    command = [
        sys.executable,
        str(tool_root / "scripts" / "inspect_heartbeat_ledger.py"),
        "--root",
        str(SELF_IMPROVE_ROOT),
        "--limit",
        str(args.limit),
    ]
    if args.agent:
        command.extend(["--agent", args.agent])
    if args.verbose:
        command.append("--verbose")
    if args.json:
        command.append("--json")
    if args.alerts_only:
        command.append("--alerts-only")

    result = subprocess.run(command, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout, end="")
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or "inspect_heartbeat_ledger failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
