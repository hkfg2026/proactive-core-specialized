from __future__ import annotations

import argparse
import re
from pathlib import Path

from workspace_paths import resolve_workspace_root

ROOT = resolve_workspace_root()
MAX_BULLETS = 3


def compact_section(content: str, section: str) -> str:
    pattern = rf"(## {re.escape(section)}\n)((?:- .*\n?)*)"
    match = re.search(pattern, content)
    if not match:
        return content
    lines = [line for line in match.group(2).splitlines() if line.strip().startswith("- ")]
    trimmed = "\n".join(lines[:MAX_BULLETS])
    if trimmed:
        trimmed += "\n"
    return re.sub(pattern, rf"\1{trimmed}", content)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", required=True)
    args = parser.parse_args()

    state = ROOT / "AGENTS" / args.agent / "SESSION-STATE.md"
    if not state.exists():
        print(f"SESSION-STATE.md not found for {args.agent}")
        return

    content = state.read_text(encoding="utf-8")
    for section in ["Latest Progress", "Blockers", "Short Context"]:
        content = compact_section(content, section)
    state.write_text(content, encoding="utf-8")
    print(f"SESSION-STATE compacted for {args.agent}")


if __name__ == "__main__":
    main()
