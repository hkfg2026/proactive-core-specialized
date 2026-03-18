from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from agent_registry import get_agent_entry, load_registry
from workspace_paths import resolve_workspace_root

ROOT = resolve_workspace_root()

DOMAIN_KEYWORDS = {
    "dev": ["dev", "arch", "code", "ops", "test", "deploy", "refactor", "module", "api", "system"],
    "finance": ["finance", "research", "stock", "a-share", "risk", "tracking"],
    "education": ["education", "learning", "study", "curriculum", "family-learning"],
}


def normalize_values(values: list[str]) -> list[str]:
    normalized: list[str] = []
    for value in values:
        for part in value.split(","):
            cleaned = part.strip().lower()
            if cleaned and cleaned not in normalized:
                normalized.append(cleaned)
    return normalized


def tokenize(text: str) -> list[str]:
    return [item for item in re.split(r"[^a-z0-9]+", text.lower()) if item]


def keyword_matches(text: str, keyword: str) -> bool:
    text_tokens = set(tokenize(text))
    keyword_tokens = tokenize(keyword)
    if not keyword_tokens:
        return False
    return all(token in text_tokens for token in keyword_tokens)


def infer_domains(task_type: str, task: str, project: str, capabilities: list[str]) -> list[str]:
    domains: list[str] = []
    joined = " ".join([task_type, task, project, *capabilities]).lower()
    prefix = task_type.split("_", 1)[0].strip().lower()
    if prefix in DOMAIN_KEYWORDS:
        domains.append(prefix)
    for domain, keywords in DOMAIN_KEYWORDS.items():
        if any(keyword_matches(joined, keyword) for keyword in keywords) and domain not in domains:
            domains.append(domain)
    return domains or ["general"]


def project_name(entry: dict) -> str:
    relative = str(entry.get("project_file", "")).strip()
    if not relative:
        return ""
    return Path(relative).parent.name.lower()


def load_strategy_catalog(root: Path) -> list[dict]:
    path = root / "SELF-IMPROVE" / "INDEX" / "strategy-catalog.json"
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    items = payload.get("items")
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def capability_bonus(required: list[str], candidate_capabilities: list[str]) -> tuple[float, list[str], list[str]]:
    bonus = 0.0
    matched: list[str] = []
    reasons: list[str] = []
    for requested in required:
        if requested in candidate_capabilities:
            bonus += 4.0
            matched.append(requested)
            reasons.append(f"capability:{requested}")
            continue
        fuzzy = [item for item in candidate_capabilities if requested in item or item in requested]
        if fuzzy:
            bonus += 2.5
            matched.extend(item for item in fuzzy if item not in matched)
            reasons.append(f"capability-fuzzy:{requested}->{fuzzy[0]}")
    return bonus, matched, reasons


def domain_bonus(expected_domains: list[str], candidate_domains: list[str]) -> tuple[float, list[str]]:
    matched = [domain for domain in expected_domains if domain in candidate_domains]
    if not matched:
        return 0.0, []
    return 2.0 * len(matched), matched


def strategy_bonus(
    items: list[dict],
    agent_id: str,
    task_type: str,
    domains: list[str],
    project: str,
) -> tuple[float, list[str]]:
    scored_by_title: dict[str, float] = {}
    normalized_project = project.strip().lower()
    for item in items:
        status = str(item.get("status", "")).strip().lower()
        if status not in {"promoted", "pattern"}:
            continue
        consumers = item.get("consumers", [])
        if not isinstance(consumers, list) or agent_id not in consumers:
            continue
        item_task_type = str(item.get("task_type", "")).strip().lower()
        if item_task_type and task_type and item_task_type != task_type.lower():
            continue

        base = 1.2 if status == "promoted" else 0.5
        score = float(item.get("score", 0.0) or 0.0)
        evidence = max(int(item.get("evidence_count", 0) or 0), 0)
        total = base + min(score, 1.0) * 0.8 + min(evidence, 5) * 0.1

        scope_value = str(item.get("scope_value", "")).strip().lower()
        if normalized_project and scope_value and scope_value == normalized_project:
            total += 0.8

        consumer_tags = {str(value).strip().lower() for value in consumers}
        if any(f"tag:{domain}" in consumer_tags for domain in domains):
            total += 0.4

        title = str(item.get("title", "")).strip() or str(item.get("id", "")).strip() or "strategy"
        rounded = round(total, 4)
        scored_by_title[title] = max(scored_by_title.get(title, 0.0), rounded)

    scored = sorted(((score, title) for title, score in scored_by_title.items()), reverse=True)
    top = scored[:2]
    return sum(item[0] for item in top), [f"strategy:{title}" for _, title in top]


def score_entry(
    entry: dict,
    source_entry: dict,
    task_type: str,
    task: str,
    project: str,
    capabilities: list[str],
    domains: list[str],
    strategy_items: list[dict],
) -> dict:
    candidate_id = str(entry.get("id", "")).strip()
    candidate_capabilities = normalize_values([str(item) for item in entry.get("capabilities", [])])
    candidate_domains = normalize_values([str(item) for item in entry.get("domain_tags", [])])
    role_kind = str(entry.get("role_kind", "")).strip() or "custom"
    reasons: list[str] = []
    score = 0.0

    capability_score, matched_capabilities, capability_reasons = capability_bonus(capabilities, candidate_capabilities)
    score += capability_score
    reasons.extend(capability_reasons)

    normalized_task_type = task_type.strip().lower()
    candidate_task_type = str(entry.get("task_type", "")).strip().lower()
    if normalized_task_type and candidate_task_type == normalized_task_type:
        score += 3.0
        reasons.append(f"task-type:{candidate_task_type}")
    elif normalized_task_type:
        requested_prefix = normalized_task_type.split("_", 1)[0]
        candidate_prefix = candidate_task_type.split("_", 1)[0]
        if requested_prefix and requested_prefix == candidate_prefix:
            score += 1.5
            reasons.append(f"task-domain:{requested_prefix}")

    matched_domains_score, matched_domains = domain_bonus(domains, candidate_domains)
    score += matched_domains_score
    reasons.extend(f"domain:{domain}" for domain in matched_domains)

    normalized_project = project.strip().lower()
    candidate_project = project_name(entry)
    if normalized_project and candidate_project and normalized_project == candidate_project:
        score += 1.5
        reasons.append(f"project:{candidate_project}")

    heartbeat_enabled = bool(entry.get("heartbeat_enabled", True))
    if heartbeat_enabled:
        score += 0.3
        reasons.append("active-heartbeat")

    source_role = str(source_entry.get("role_kind", "")).strip().lower()
    if role_kind == "orchestrator" and capabilities and not any(item in {"planning", "routing", "synthesis"} for item in capabilities):
        score -= 2.5
        reasons.append("role-penalty:orchestrator")
    elif source_role == "orchestrator" and role_kind in {"specialist", "domain-agent"}:
        score += 0.8
        reasons.append(f"role-fit:{role_kind}")

    lowered_task = task.strip().lower()
    if any(keyword in lowered_task for keyword in candidate_capabilities):
        score += 1.2
        reasons.append("task-keyword-match")

    strategy_score, strategy_reasons = strategy_bonus(strategy_items, candidate_id, task_type, domains, project)
    score += strategy_score
    reasons.extend(strategy_reasons)

    return {
        "agent": candidate_id,
        "role_kind": role_kind,
        "score": round(score, 4),
        "matched_capabilities": matched_capabilities,
        "matched_domains": matched_domains,
        "project": candidate_project,
        "reasons": reasons,
    }


def recommend_payload(
    source_agent: str,
    task_type: str,
    task: str,
    project: str,
    capabilities: list[str],
    limit: int = 3,
    include_source: bool = False,
) -> dict:
    requested_capabilities = normalize_values(capabilities)
    inferred_domains = infer_domains(task_type, task, project, requested_capabilities)
    source_entry = get_agent_entry(ROOT, source_agent)
    strategy_items = load_strategy_catalog(ROOT)

    candidates: list[dict] = []
    for entry in load_registry(ROOT):
        agent_id = str(entry.get("id", "")).strip()
        if not agent_id:
            continue
        if not include_source and agent_id == source_agent:
            continue
        candidates.append(
            score_entry(
                entry,
                source_entry,
                task_type,
                task,
                project,
                requested_capabilities,
                inferred_domains,
                strategy_items,
            )
        )

    candidates.sort(key=lambda item: item["score"], reverse=True)
    limited = candidates[: max(limit, 1)]
    return {
        "source_agent": source_agent,
        "task_type": task_type or "general",
        "task": task,
        "project": project,
        "required_capabilities": requested_capabilities,
        "inferred_domains": inferred_domains,
        "recommended_agent": limited[0]["agent"] if limited else "",
        "candidates": limited,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Recommend a subagent from the registry using capabilities and promoted strategies.")
    parser.add_argument("--source-agent", default="main")
    parser.add_argument("--task-type", default="")
    parser.add_argument("--task", required=True)
    parser.add_argument("--project", default="")
    parser.add_argument("--capability", action="append", default=[], help="Required capability, repeatable or comma separated.")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--include-source", action="store_true")
    args = parser.parse_args()

    payload = recommend_payload(
        source_agent=args.source_agent,
        task_type=args.task_type,
        task=args.task,
        project=args.project,
        capabilities=args.capability,
        limit=args.limit,
        include_source=args.include_source,
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
