# readme

这是 OpenClaw Proactive Core 的专用版工作区仓库。

它的目标是把默认 OpenClaw proactive 运行态收敛成一套可控的本地工作流，核心特点是：

- 主控 agent 使用 `main`
- 专家 agent 负责架构、代码、运维、理财、教育等分工
- 状态以 Markdown 形式落在默认 `~/.openclaw/workspace`
- 支持心跳、状态压缩、记忆晋升和安全回滚

## 主要目录

- `workspace/`：专用工作区模板
- `scripts/`：初始化、切换、心跳、状态维护脚本
- `config/`：配置样例与 cron 示例
- `docs/`：上线和记忆规则文档

## 常用命令

```bash
python3 scripts/switch_openclaw_local.py --dry-run
python3 scripts/switch_openclaw_local.py --apply
python3 scripts/proactive_core_init.py
python3 scripts/heartbeat_runner.py --agent main
python3 scripts/compact_state.py --agent main
python3 scripts/promote_memory.py --apply
```

## 说明

- 默认工作区是 `~/.openclaw/workspace`
- 历史项目目录可以放在 `/home/hkfg/myprojects`
- `~/.openclaw/workspace/projects` 可以通过符号链接引用这些项目

如果你要看更完整的设计说明，读 `技术方案.md`。
如果你要按步骤部署，读 `部署指南.md`。
