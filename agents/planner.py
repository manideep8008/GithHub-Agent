"""Planner agent — decides what action to take based on review analysis."""

from __future__ import annotations

from dataclasses import dataclass

from agents.llm import chat_json
from agents.reviewer import DiffReview

PLAN_PROMPT = """\
You are a project planning agent. Based on the code review analysis provided, \
decide what action should be taken.

Produce a JSON object with these fields:
- "action": one of "create_issue", "create_pr", "none"
- "item_type": "issue" or "pull_request" (omit if action is "none")
- "justification": one-paragraph explanation of why this action is appropriate
- "evidence": list of strings — specific findings from the review that support the decision
- "suggested_title": a concise title for the issue/PR (omit if action is "none")
- "suggested_labels": list of label strings (e.g. "bug", "enhancement")

Rules:
- If the diff introduces a bug or has high-risk issues → create_issue
- If the diff is a clean feature/bugfix ready for merge → create_pr
- If there is nothing meaningful to act on → none

Respond ONLY with valid JSON, no markdown fences, no extra text."""

PLAN_FROM_INSTRUCTION_PROMPT = """\
You are a project planning agent. The user will give you a natural-language instruction \
describing what they want to create on GitHub, along with optional context (diff, file contents).

Produce a JSON object with these fields:
- "action": one of "create_issue", "create_pr"
- "item_type": "issue" or "pull_request"
- "justification": one-paragraph explanation
- "evidence": list of strings — key points extracted from the instruction/context
- "suggested_title": a concise title
- "suggested_labels": list of label strings

Respond ONLY with valid JSON, no markdown fences, no extra text."""


@dataclass
class Plan:
    action: str        # "create_issue", "create_pr", or "none"
    item_type: str     # "issue" or "pull_request"
    justification: str
    evidence: list[str]
    suggested_title: str
    suggested_labels: list[str]
    raw: dict


def plan_from_review(review: DiffReview) -> Plan:
    """Decide on an action given a code review."""
    user_msg = (
        f"## Review Summary\n{review.summary}\n\n"
        f"Change type: {review.change_type}\n"
        f"Risk level: {review.risk_level}\n\n"
        f"## Issues Found\n{_format_issues(review.issues)}\n\n"
        f"## Positive Notes\n" + "\n".join(f"- {n}" for n in review.positive_notes)
    )
    data = chat_json(PLAN_PROMPT, user_msg)
    return _parse_plan(data)


def plan_from_instruction(instruction: str, context: str = "") -> Plan:
    """Decide on an action given a user instruction and optional context."""
    user_msg = f"## Instruction\n{instruction}"
    if context:
        user_msg += f"\n\n## Context\n{context}"
    data = chat_json(PLAN_FROM_INSTRUCTION_PROMPT, user_msg)
    return _parse_plan(data)


def _parse_plan(data: dict) -> Plan:
    action = data.get("action", "none")
    return Plan(
        action=action,
        item_type=data.get("item_type", "issue" if action == "create_issue" else "pull_request"),
        justification=data.get("justification", ""),
        evidence=data.get("evidence", []),
        suggested_title=data.get("suggested_title", ""),
        suggested_labels=data.get("suggested_labels", []),
        raw=data,
    )


def _format_issues(issues: list[dict]) -> str:
    if not issues:
        return "No issues found."
    lines = []
    for i in issues:
        lines.append(
            f"- [{i.get('severity', '?')}] {i.get('file', '?')}"
            f" (line ~{i.get('line_hint', '?')}): {i.get('description', '')}"
        )
    return "\n".join(lines)
