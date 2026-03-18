PYTHON ?= python3
AGENT ?= main
TASK ?= review module boundaries
TASK_TYPE ?= dev_design
CAPABILITY ?= architecture
PROJECT ?=
OUTCOME ?= success
SUMMARY ?= completed delegated task
RECOMMENDATION ?=
SCORE ?=
LEDGER_AGENT ?=
LEDGER_LIMIT ?= 10

init:
	$(PYTHON) scripts/proactive_core_init.py

switch-local-dry:
	$(PYTHON) scripts/switch_openclaw_local.py --dry-run

switch-local:
	$(PYTHON) scripts/switch_openclaw_local.py --apply

hb-list:
	$(PYTHON) scripts/heartbeat_runner.py --list

hb-agent:
	$(PYTHON) scripts/heartbeat_runner.py --agent $(AGENT)

hb-all:
	$(PYTHON) scripts/heartbeat_runner.py --all $(if $(FAIL_ON),--fail-on-alert $(FAIL_ON),)

hb-ledger:
	$(PYTHON) scripts/inspect_heartbeat_ledger.py --limit $(LEDGER_LIMIT) $(if $(LEDGER_AGENT),--agent $(LEDGER_AGENT),) $(if $(VERBOSE),--verbose,) $(if $(JSON),--json,) $(if $(ALERTS_ONLY),--alerts-only,)

self-improve-doctor:
	$(PYTHON) scripts/doctor_self_improve.py --limit $(LEDGER_LIMIT) $(if $(LEDGER_AGENT),--agent $(LEDGER_AGENT),) $(if $(JSON),--json,) $(if $(ALERTS_ONLY),--alerts-only,) $(if $(FAIL_ON),--fail-on $(FAIL_ON),)

route:
	$(PYTHON) scripts/recommend_subagent.py --source-agent $(AGENT) --task "$(TASK)" $(if $(TASK_TYPE),--task-type $(TASK_TYPE),) $(if $(CAPABILITY),--capability $(CAPABILITY),) $(if $(PROJECT),--project $(PROJECT),)

handoff-plan:
	$(PYTHON) scripts/prepare_subagent_handoff.py --source-agent $(AGENT) --task "$(TASK)" $(if $(TASK_TYPE),--task-type $(TASK_TYPE),) $(if $(CAPABILITY),--capability $(CAPABILITY),) $(if $(PROJECT),--project $(PROJECT),)

dispatch:
	$(PYTHON) scripts/dispatch_subagent.py --source-agent $(AGENT) --task "$(TASK)" $(if $(TASK_TYPE),--task-type $(TASK_TYPE),) $(if $(CAPABILITY),--capability $(CAPABILITY),) $(if $(PROJECT),--project $(PROJECT),)

complete-handoff:
	$(PYTHON) scripts/complete_subagent_handoff.py --agent $(AGENT) --outcome $(OUTCOME) --summary "$(SUMMARY)" $(if $(RECOMMENDATION),--recommendation "$(RECOMMENDATION)",) $(if $(SCORE),--score $(SCORE),)

compact-dev:
	$(PYTHON) scripts/compact_state.py --agent main

promote:
	$(PYTHON) scripts/promote_memory.py --apply

handoff-demo:
	$(PYTHON) scripts/record_subagent_handoff.py --source-agent main --target-agent dev-expert-arch --task "review module boundaries" --outcome success --summary "arch agent clarified module seams" --recommendation "route boundary questions to dev-expert-arch first"

self-improve-maintain:
	$(PYTHON) scripts/maintain_self_improve.py

hb-cron:
	$(PYTHON) scripts/generate_heartbeat_schedule.py
