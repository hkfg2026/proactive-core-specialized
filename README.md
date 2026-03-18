# OpenClaw Proactive Core 专用版

面向你的实际场景定制：
- 开发主控 + 专家协作 agent
- A 股研究 agent
- 教育规划 agent
- 安全心跳、低 token 状态压缩、共享长期记忆

## 目录

```text
.
├── config/
│   ├── openclaw.specialized.example.json
│   └── cron.example
├── docs/
│   ├── rollout.md
│   └── memory-promotion.md
├── scripts/
│   ├── proactive_core_init.py
│   ├── heartbeat_runner.py
│   ├── compact_state.py
│   └── promote_memory.py
└── workspace/
    ├── CORE/
    ├── AGENT-REGISTRY/
    ├── AGENTS/
    ├── PROJECTS/
    ├── DAILY/
    ├── SELF-IMPROVE/
    └── TEMPLATES/
```

## 你的专用 agent 拆分

### main
负责主任务推进、项目拆解、方案整合。

### dev-expert-arch
负责架构设计、边界判断、模块切分。

### dev-expert-code
负责代码实现、重构建议、测试建议。

### dev-expert-ops
负责部署、运维、日志、容器与网关侧建议。

### finance-agent
只做信息整理、研究跟踪、观察清单，不自动交易。

### education-agent
负责孩子教育规划、家庭学习计划、资料与待办跟踪。

## 快速开始

```bash
python3 scripts/switch_openclaw_local.py --dry-run
python3 scripts/switch_openclaw_local.py --apply
python3 scripts/proactive_core_init.py
python3 scripts/heartbeat_runner.py --list
python3 scripts/heartbeat_runner.py --agent main
python3 scripts/heartbeat_runner.py --agent finance-agent
python3 scripts/heartbeat_runner.py --all
python3 scripts/heartbeat_runner.py --all --fail-on-alert warning
python3 scripts/inspect_heartbeat_ledger.py --limit 5 --verbose
python3 scripts/doctor_self_improve.py --alerts-only --fail-on warning
python3 scripts/recommend_subagent.py --source-agent main --task-type dev_design --capability architecture --task "review module boundaries" --project openclaw-system
python3 scripts/prepare_subagent_handoff.py --source-agent main --task-type dev_design --capability architecture --task "review module boundaries" --project openclaw-system
python3 scripts/dispatch_subagent.py --source-agent main --task-type dev_design --capability architecture --task "review module boundaries" --project openclaw-system
python3 scripts/complete_subagent_handoff.py --agent dev-expert-arch --outcome success --summary "arch agent clarified module seams" --recommendation "route boundary questions to dev-expert-arch first" --score 0.95
python3 scripts/record_subagent_handoff.py --source-agent main --target-agent dev-expert-arch --task "review module boundaries" --outcome success --summary "arch agent clarified module seams" --recommendation "route boundary questions to dev-expert-arch first"
python3 scripts/generate_heartbeat_schedule.py
python3 scripts/maintain_self_improve.py
python3 scripts/compact_state.py --agent main
python3 scripts/promote_memory.py --apply
```

或：

```bash
make init
make hb-list
make hb-agent AGENT=main
make hb-agent AGENT=finance-agent
make hb-all
make hb-all FAIL_ON=warning
make hb-ledger LEDGER_LIMIT=5 VERBOSE=1
make hb-ledger ALERTS_ONLY=1 VERBOSE=1
make self-improve-doctor ALERTS_ONLY=1 FAIL_ON=warning
make route AGENT=main TASK_TYPE=dev_design CAPABILITY=architecture TASK="review module boundaries" PROJECT=openclaw-system
make handoff-plan AGENT=main TASK_TYPE=dev_design CAPABILITY=architecture TASK="review module boundaries" PROJECT=openclaw-system
make dispatch AGENT=main TASK_TYPE=dev_design CAPABILITY=architecture TASK="review module boundaries" PROJECT=openclaw-system
make complete-handoff AGENT=dev-expert-arch OUTCOME=success SUMMARY="arch agent clarified module seams" RECOMMENDATION="route boundary questions to dev-expert-arch first" SCORE=0.95
make hb-cron
make self-improve-maintain
make compact-dev
make promote
```

如果只是先看切换动作：

```bash
make switch-local-dry
```

如果确认把 OpenClaw 从默认 `~/.openclaw/workspace` 切到当前仓库：

```bash
make switch-local
```

切换脚本会：
- 备份 `~/.openclaw/openclaw.json` 和旧 proactive workspace 关键文件到 `~/.openclaw/backups/`
- 恢复 `agents.defaults.workspace` 的默认解析，不再覆盖成仓库路径
- 清理并重建默认 `~/.openclaw/workspace`
- 把当前仓库里的定制工作区部署到默认 `~/.openclaw/workspace`
- 清掉旧 cron 里的 heartbeat 实际执行项
- 停用并归档 `openclaw-proactive-heartbeat` 的 user systemd timer/service

默认会先备份旧 `~/.openclaw/workspace`，再整体替换，方便回滚。

切换完成后，`proactive_core_init.py`、`heartbeat_runner.py`、`compact_state.py`、`promote_memory.py` 默认都会操作 `~/.openclaw/workspace`。
如需临时改回其他目录，可设置环境变量 `PROACTIVE_CORE_WORKSPACE=/path/to/workspace`。

`workspace/AGENT-REGISTRY/agents.json` 是当前 agent 元数据真相源。新增、改名或停用某个 heartbeat agent，或调整默认 task type、project scope、heartbeat 间隔时，优先修改这里，而不是直接改脚本里的常量。

如果要启用 `self-improving-xt` 的 heartbeat 策略候选捕获，再设置：

```bash
export SELF_IMPROVING_XT_HOME=/path/to/self-improving-xt
```

未设置时，`heartbeat_runner.py` 仍可正常运行，只是不写 `SELF-IMPROVE/INBOX/` 候选。

`dispatch_subagent.py` 会同时创建目标 agent 的 `OUTBOX/PENDING/` 结果草稿；目标 agent 下一次执行 `heartbeat_runner.py` 时，会自动认领 `AGENTS/<agent>/INBOX/` 中的新 dispatch，把任务切进自己的 `SESSION-STATE` 和 `TASK-QUEUE`。结果草稿一旦不再是 `TODO:` 占位，下一次 `heartbeat_runner.py` 也会自动完成回填；如需手动立即完成，仍可直接运行 `complete_subagent_handoff.py`。当 heartbeat 自动完成回填时，还会顺手触发一次 `maintain_self_improve.py`，刷新 pattern / promoted / catalog。

当前 maintenance 对 `planning` 默认更保守：大致等价于 `pattern>=0.75`、`promote>=0.96`、`evidence>=4`。这意味着 routing/handoff 证据仍会快速进入 pattern，而单纯 heartbeat planning 不会轻易挤满 `PATTERNS/`。

如果需要快速排查 heartbeat 为什么没有继续写 planning candidate，可直接查看 ledger：

```bash
python3 scripts/inspect_heartbeat_ledger.py --limit 5 --verbose
python3 scripts/inspect_heartbeat_ledger.py --agent main --json
python3 scripts/inspect_heartbeat_ledger.py --alerts-only --verbose
python3 scripts/doctor_self_improve.py --alerts-only --fail-on warning
```

输出会汇总每个 agent 最近一次 `emit` 或 `skip`，并附带 `ok / warning / critical` 健康级别；verbose 模式下还会显示最近一次 pruned inbox 路径、skip 原因和建议动作。

`doctor_self_improve.py` 适合给 cron、systemd timer 或 CI 用。它会汇总当前 workspace 的 self-improve 健康状态，并可按 `--fail-on warning|critical` 控制退出码。
`generate_heartbeat_schedule.py` 生成的 cron 现在也会附带一条每日 `doctor_self_improve.py --alerts-only --fail-on critical` 巡检项。

当同一个 agent 连续多次 `skip`，或者长期停留在同一种 `strategy_kind` 时，`heartbeat_runner.py` 会在 heartbeat report 里追加带级别和建议动作的 `self-improve-alert`，避免策略层长期静默却没人注意。

`heartbeat_runner.py --all` 现在还会在批跑结束后输出 `Heartbeat Fleet Summary`，汇总 `failures / warning-alerts / critical-alerts / claimed-dispatches / completed-results / self-improve-maintained`。如果你需要把舰队巡检直接接进外层调度，可用 `--fail-on-alert warning|critical` 控制退出码。

若已设置该环境变量，可用下面的顺序形成完整闭环：

```bash
python3 scripts/heartbeat_runner.py --agent main
python3 scripts/recommend_subagent.py --source-agent main --task-type dev_design --capability architecture --task "review module boundaries"
python3 scripts/prepare_subagent_handoff.py --source-agent main --task-type dev_design --capability architecture --task "review module boundaries"
python3 scripts/dispatch_subagent.py --source-agent main --task-type dev_design --capability architecture --task "review module boundaries"
python3 scripts/heartbeat_runner.py --agent dev-expert-arch
python3 scripts/complete_subagent_handoff.py --agent dev-expert-arch --outcome success --summary "arch agent clarified module seams"
python3 scripts/maintain_self_improve.py
```

## 设计重点

- `workspace/CORE`：全局规范与长期记忆
- `workspace/AGENT-REGISTRY`：agent 元数据、能力和默认项目范围
- `workspace/AGENTS/<agent>`：每个 agent 的短期状态、任务队列、心跳规则
- `workspace/PROJECTS`：项目事实层，避免把项目细节塞进全局 prompt
- `workspace/SELF-IMPROVE`：策略候选、模式和晋升记录
- `scripts/heartbeat_runner.py`：单 agent 心跳执行
- `scripts/heartbeat_runner.py --list`：输出当前 registry 中启用 heartbeat 的 agent
- `scripts/heartbeat_runner.py --all`：按 registry 批量执行全部启用 heartbeat 的 agent，并输出 fleet summary；可配 `--fail-on-alert`
- `scripts/inspect_heartbeat_ledger.py`：查看 heartbeat 去重 ledger，快速审计最近一次 emit / skip / prune
- `scripts/doctor_self_improve.py`：按统一阈值输出 self-improve 健康摘要，并可在 warning/critical 时返回非零退出码
- `scripts/heartbeat_runner.py` 也会自动认领目标 agent `INBOX/` 中的新 dispatch
- `scripts/heartbeat_runner.py` 也会自动检查已填写的 `OUTBOX/PENDING/` 结果草稿并完成回填
- `scripts/heartbeat_runner.py` 在自动回填发生时，也会顺手刷新 `SELF-IMPROVE` 聚合结果
- `scripts/recommend_subagent.py`：根据 registry 的 `capabilities`、`role_kind`、`task_type` 和已晋升策略推荐目标 agent
- `scripts/prepare_subagent_handoff.py`：自动选目标 agent，并生成最小 handoff packet、上下文摘要和后续记录命令
- `scripts/dispatch_subagent.py`：把 handoff packet 本地派发到目标 agent 的 `INBOX/`，并同步更新 `TASK-QUEUE` 与 DAILY
- `scripts/complete_subagent_handoff.py`：从目标 agent 的结果草稿回填 outcome/summary，并自动调用 `record_subagent_handoff.py`
- `scripts/record_subagent_handoff.py`：记录专家交接并沉淀路由/交接策略候选，默认从 registry 推导 task type 和 project
- `scripts/generate_heartbeat_schedule.py`：根据 registry 生成 heartbeat cron 片段
- `scripts/maintain_self_improve.py`：聚合候选、执行晋升并刷新策略索引
- `scripts/promote_memory.py`：从 DAILY / SESSION 中筛选候选长期记忆

## 安全原则

默认只允许：
- 读写 Markdown 工作区
- 维护 SESSION-STATE / TASK-QUEUE
- 追加 DAILY 日志
- 输出下一步建议

默认不允许：
- 外发消息
- 自动交易
- 自动执行 shell
- 浏览器控制
- agent 自建 cron
- 自动修改长期记忆（需显式晋升）

## Codex Skill

仓库内附带可安装的 Codex skill：

- `skills/proactive-core-specialized-ops`

安装方式：

```bash
python ~/.codex/skills/.system/skill-installer/scripts/install-skill-from-github.py \
  --repo hkfg2026/proactive-core-specialized \
  --path skills/proactive-core-specialized-ops
```

安装后重启 Codex。

维护这份 skill 时，最少同步这几类内容：

- 心跳、registry、dispatch、doctor 或 cron 入口变化时，更新 `skills/proactive-core-specialized-ops/SKILL.md`
- 关键命令、环境变量或目录布局变化时，更新 `skills/proactive-core-specialized-ops/references/workflow.md`
- 改完后执行：

```bash
python ~/.codex/skills/.system/skill-creator/scripts/quick_validate.py skills/proactive-core-specialized-ops
python ~/.codex/skills/.system/skill-creator/scripts/generate_openai_yaml.py \
  skills/proactive-core-specialized-ops \
  --interface default_prompt="Use \$proactive-core-specialized-ops to maintain heartbeat, routing, dispatch, and self-improve operations in this repo."
```
