from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from workspace_paths import resolve_workspace_root

ROOT = resolve_workspace_root()
SELF_IMPROVE_ROOT = ROOT / "SELF-IMPROVE"
DEFAULT_KIND_PATTERN_THRESHOLDS = {"planning": 0.75}
DEFAULT_KIND_PROMOTE_THRESHOLDS = {"planning": 0.96}
DEFAULT_KIND_MIN_EVIDENCE = {"planning": 4}


def resolve_self_improving_home() -> Path | None:
    override = os.environ.get("SELF_IMPROVING_XT_HOME")
    if override:
        candidate = Path(override).expanduser().resolve()
        if (candidate / "scripts" / "promote_strategy.py").exists() and (candidate / "scripts" / "build_strategy_index.py").exists():
            return candidate

    sibling = Path(__file__).resolve().parent.parent.parent / "self-improving-xt"
    if (sibling / "scripts" / "promote_strategy.py").exists() and (sibling / "scripts" / "build_strategy_index.py").exists():
        return sibling

    return None


def run_command(command: list[str]) -> dict:
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or result.stdout.strip() or "command failed")
    output = result.stdout.strip()
    return json.loads(output) if output else {}


def main() -> int:
    parser = argparse.ArgumentParser(description="Promote and index SELF-IMPROVE candidates for the current proactive workspace.")
    parser.add_argument("--pattern-threshold", type=float, default=0.60)
    parser.add_argument("--promote-threshold", type=float, default=0.90)
    parser.add_argument("--min-evidence", type=int, default=3)
    args = parser.parse_args()

    tool_root = resolve_self_improving_home()
    if tool_root is None:
        raise SystemExit("self-improving-xt is unavailable. Set SELF_IMPROVING_XT_HOME first.")

    SELF_IMPROVE_ROOT.mkdir(parents=True, exist_ok=True)

    promote_command = [
        sys.executable,
        str(tool_root / "scripts" / "promote_strategy.py"),
        "--root",
        str(SELF_IMPROVE_ROOT),
        "--pattern-threshold",
        str(args.pattern_threshold),
        "--promote-threshold",
        str(args.promote_threshold),
        "--min-evidence",
        str(args.min_evidence),
    ]
    for kind, value in DEFAULT_KIND_PATTERN_THRESHOLDS.items():
        promote_command.extend(["--kind-pattern-threshold", f"{kind}={value}"])
    for kind, value in DEFAULT_KIND_PROMOTE_THRESHOLDS.items():
        promote_command.extend(["--kind-promote-threshold", f"{kind}={value}"])
    for kind, value in DEFAULT_KIND_MIN_EVIDENCE.items():
        promote_command.extend(["--kind-min-evidence", f"{kind}={value}"])
    index_command = [
        sys.executable,
        str(tool_root / "scripts" / "build_strategy_index.py"),
        "--root",
        str(SELF_IMPROVE_ROOT),
    ]

    promote_result = run_command(promote_command)
    index_result = run_command(index_command)

    print(
        json.dumps(
            {
                "self_improve_root": str(SELF_IMPROVE_ROOT),
                "promotion": promote_result,
                "index": index_result,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
