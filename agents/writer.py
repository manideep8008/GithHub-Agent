"""Writer agent — drafts issue/PR content from a plan."""

from __future__ import annotations

from dataclasses import dataclass

from agents.llm import chat_json
from agents.planner import Plan
from agents.reviewer import Critique

DRAFT_ISSUE_PROMPT = """\
You are a technical writer. Using the plan provided, draft a GitHub issue.

Produce a JSON object with these fields:
- "title": concise issue title
- "body": the full issue body in GitHub-flavored markdown, following this template:

  ## Description
  <clear description of the problem or request>

  ## Evidence
  <bullet list of specific findings from the code review>

  ## Risk Assessment
  <risk level and why>

  ## Acceptance Criteria
  <bullet list of concrete, testable criteria>

  ## Labels
  <comma-separated list>

- "labels": list of label strings

Respond ONLY with valid JSON, no markdown fences, no extra text."""

DRAFT_PR_PROMPT = """\
You are a technical writer. Using the plan provided, draft a GitHub pull request description.

Produce a JSON object with these fields:
- "title": concise PR title
- "body": the full PR body in GitHub-flavored markdown, following this template:

  ## Summary
  <1-3 sentence summary of the change>

  ## Changes
  <bullet list of what changed and why>

  ## Evidence
  <bullet list of specific review findings that support this PR>

  ## Risk Assessment
  <risk level and potential impact>

  ## Testing
  <how to test this change>

  ## Labels
  <comma-separated list>

- "labels": list of label strings

Respond ONLY with valid JSON, no markdown fences, no extra text."""

REVISE_PROMPT = """\
You are a technical writer revising a draft based on feedback from a quality gatekeeper.

The user will provide the original draft and the gatekeeper's feedback.
Produce a revised JSON object with the same fields ("title", "body", "labels"), \
addressing every piece of feedback.

Respond ONLY with valid JSON, no markdown fences, no extra text."""

IMPROVE_PROMPT = """\
You are a technical writer improving an existing GitHub issue or pull request.

The user will provide:
1. The current title and body
2. A critique with specific problems and suggestions

Produce a JSON object with these fields:
- "title": improved title
- "body": improved body in GitHub-flavored markdown
- "labels": list of label strings
- "changes_made": list of strings describing what you changed and why

Respond ONLY with valid JSON, no markdown fences, no extra text."""


@dataclass
class Draft:
    title: str
    body: str
    labels: list[str]
    item_type: str  # "issue" or "pull_request"
    raw: dict


def draft_from_plan(plan: Plan) -> Draft:
    """Create a draft issue or PR from a plan."""
    prompt = DRAFT_ISSUE_PROMPT if plan.item_type == "issue" else DRAFT_PR_PROMPT
    user_msg = (
        f"## Plan\n"
        f"Action: {plan.action}\n"
        f"Suggested title: {plan.suggested_title}\n"
        f"Justification: {plan.justification}\n\n"
        f"## Evidence\n" + "\n".join(f"- {e}" for e in plan.evidence) + "\n\n"
        f"## Labels\n" + ", ".join(plan.suggested_labels)
    )
    data = chat_json(prompt, user_msg)
    return Draft(
        title=data.get("title", plan.suggested_title),
        body=data.get("body", ""),
        labels=data.get("labels", plan.suggested_labels),
        item_type=plan.item_type,
        raw=data,
    )


def revise_draft(draft: Draft, feedback: str) -> Draft:
    """Revise a draft based on gatekeeper feedback."""
    user_msg = (
        f"## Original Draft\n"
        f"Title: {draft.title}\n\n"
        f"Body:\n{draft.body}\n\n"
        f"Labels: {', '.join(draft.labels)}\n\n"
        f"## Gatekeeper Feedback\n{feedback}"
    )
    data = chat_json(REVISE_PROMPT, user_msg)
    return Draft(
        title=data.get("title", draft.title),
        body=data.get("body", draft.body),
        labels=data.get("labels", draft.labels),
        item_type=draft.item_type,
        raw=data,
    )


def improve_existing(title: str, body: str, critique: Critique) -> Draft:
    """Produce an improved version of an existing issue/PR."""
    user_msg = (
        f"## Current Content\n"
        f"Title: {title}\n\n"
        f"Body:\n{body}\n\n"
        f"## Critique\n"
        f"Clarity: {critique.clarity_score}/10\n"
        f"Completeness: {critique.completeness_score}/10\n\n"
        f"Problems:\n" + "\n".join(f"- {p}" for p in critique.problems) + "\n\n"
        f"Suggestions:\n" + "\n".join(f"- {s}" for s in critique.suggestions)
    )
    data = chat_json(IMPROVE_PROMPT, user_msg)
    return Draft(
        title=data.get("title", title),
        body=data.get("body", body),
        labels=data.get("labels", []),
        item_type="issue",  # will be overridden by caller if needed
        raw=data,
    )
