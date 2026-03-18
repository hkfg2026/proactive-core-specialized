---
name: proactive-core-specialized-ops
description: Operate and maintain the proactive-core-specialized workspace and automation stack. Use when working on agent registry, heartbeat orchestration, dispatch and handoff flow, self-improve maintenance, doctor checks, or schedule generation in this repo.
---

# Proactive Core Specialized Ops

Operate this repo as a registry-driven proactive workspace for OpenClaw-style agents. Keep the workspace auditable, keep self-improve maintenance explicit, and keep routing and dispatch flows aligned with the registry.

## Workflow

1. Ground the repo
- Work from the `proactive-core-specialized` repository root.
- Read `README.md` and `references/workflow.md` before changing heartbeat, dispatch, or doctor behavior.
- Inspect `git status` before edits.

2. Make coherent changes
- Treat `workspace/AGENT-REGISTRY/agents.json` as the metadata source of truth.
- When changing heartbeat behavior, consider `heartbeat_runner.py`, doctor output, Makefile targets, cron generation, and README together.
- When changing routing or dispatch, keep `recommend_subagent.py`, `prepare_subagent_handoff.py`, `dispatch_subagent.py`, and `record_subagent_handoff.py` aligned.

3. Validate
- Run `python3 -m py_compile scripts/*.py` when script entry points changed.
- Validate with a writable workspace via `PROACTIVE_CORE_WORKSPACE=/tmp/...`.
- Prefer checking `heartbeat_runner.py --all`, `doctor_self_improve.py`, and schedule generation together.

4. Safety boundaries
- Do not hardcode agent IDs where registry metadata should drive the behavior.
- Do not bypass `SELF-IMPROVING_XT_HOME` resolution with duplicate logic unless necessary.
- Do not auto-modify permanent memory outside the existing explicit promotion flow.

## Commands

- Initialize a workspace:
  `python3 scripts/proactive_core_init.py`
- List enabled heartbeat agents:
  `python3 scripts/heartbeat_runner.py --list`
- Run one agent heartbeat:
  `python3 scripts/heartbeat_runner.py --agent main`
- Run fleet heartbeat with alert-based exit codes:
  `python3 scripts/heartbeat_runner.py --all --fail-on-alert warning`
- Inspect self-improve health:
  `python3 scripts/doctor_self_improve.py --alerts-only --fail-on warning`
- Generate cron lines:
  `python3 scripts/generate_heartbeat_schedule.py`

## References

- Use `references/workflow.md` for the file map, env vars, and validation sequence.
