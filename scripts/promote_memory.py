from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from workspace_paths import resolve_workspace_root

ROOT = resolve_workspace_root()
CORE_MEMORY = ROOT / "CORE" / "MEMORY.md"
DAILY = ROOT / "DAILY"

CANDIDATES = [
    "用户偏好最终版、工程化、低 token 的方案",
    "采用主控 + 专家协作 agent 结构",
    "理财保持只读研究，不自动交易",
    "教育采用长期计划 + 阶段复盘模式",
]


def load_memory() -> str:
    return CORE_MEMORY.read_text(encoding="utf-8") if CORE_MEMORY.exists() else "# MEMORY\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    memory = load_memory()
    missing = [item for item in CANDIDATES if item not in memory]

    if not missing:
        print("No memory candidates to promote.")
        return

    print("Memory candidates:")
    for item in missing:
        print(f"- {item}")

    if not args.apply:
        print("Dry run only. Re-run with --apply to append candidates.")
        return

    stamp = datetime.now().strftime("%Y-%m-%d")
    addition = "\n## Promoted Notes\n" + "\n".join(f"- {item} ({stamp})" for item in missing) + "\n"
    CORE_MEMORY.write_text(memory.rstrip() + addition, encoding="utf-8")
    print("Appended promoted notes to CORE/MEMORY.md")
