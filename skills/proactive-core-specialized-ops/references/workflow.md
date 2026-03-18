# Workflow

Use this reference when maintaining `proactive-core-specialized`.

## Key Paths

- `scripts/agent_registry.py`
  Registry loading, defaults, and project resolution.
- `scripts/heartbeat_runner.py`
  Heartbeat execution, inbox claim, outbox completion, self-improve capture, alerts, and fleet summary.
- `scripts/recommend_subagent.py`
  Capability and strategy-driven routing.
- `scripts/prepare_subagent_handoff.py`
  Handoff packet preparation.
- `scripts/dispatch_subagent.py`
  Local dispatch to target agent inbox.
- `scripts/complete_subagent_handoff.py`
  Result completion and writeback.
- `scripts/record_subagent_handoff.py`
  Handoff record plus strategy candidate generation bridge.
- `scripts/maintain_self_improve.py`
  Promotion plus index refresh bridge into `self-improving-xt`.
- `scripts/doctor_self_improve.py`
  Health gate for cron, systemd, or CI.
- `scripts/generate_heartbeat_schedule.py`
  Registry-driven cron rendering.
- `workspace/AGENT-REGISTRY/agents.json`
  Agent metadata truth source.

## Environment

- `PROACTIVE_CORE_WORKSPACE`
  Override the workspace root; use this for tests and dry runs.
- `SELF_IMPROVING_XT_HOME`
  Resolve the sibling self-improve toolchain when present.

## Validation Sequence

1. `python3 -m py_compile scripts/*.py`
2. `PROACTIVE_CORE_WORKSPACE=/tmp/... python3 scripts/proactive_core_init.py`
3. `PROACTIVE_CORE_WORKSPACE=/tmp/... SELF_IMPROVING_XT_HOME=... python3 scripts/heartbeat_runner.py --all`
4. `PROACTIVE_CORE_WORKSPACE=/tmp/... SELF_IMPROVING_XT_HOME=... python3 scripts/doctor_self_improve.py --alerts-only --fail-on warning`
5. `PROACTIVE_CORE_WORKSPACE=/tmp/... python3 scripts/generate_heartbeat_schedule.py`
