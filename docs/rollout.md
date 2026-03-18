# 上线顺序

## 第 0 阶段
先做清理和切换：
- `python3 scripts/switch_openclaw_local.py --dry-run`
- `python3 scripts/switch_openclaw_local.py --apply`
- 确认 `~/.openclaw/backups/` 下已生成切换备份
- 确认 `~/.openclaw/workspace` 已替换为专用版内容
- 确认旧 `openclaw-proactive-heartbeat` timer/service 已停用

## 第 1 阶段
先启用：
- main
- dev-expert-arch
- dev-expert-code
- 仅本地 Markdown 工作区

## 第 2 阶段
再启用：
- dev-expert-ops
- finance-agent
- education-agent

## 第 3 阶段
再接：
- 自定义 contextEngine
- 更细的记忆晋升规则
- 按项目的自动摘要

## 回滚策略

发现主动行为过多时：
1. 停掉 heartbeat 调度
2. 保留 Markdown 工作区
3. 改为只手动执行 heartbeat_runner.py
