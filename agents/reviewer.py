"""Reviewer agent — analyzes diffs and existing issues/PRs."""

from __future__ import annotations

from dataclasses import dataclass

from agents.llm import chat_json

REVIEW_DIFF_PROMPT = """\
You are a senior code reviewer. Analyze the git diff provided by the user.

Produce a JSON object with these fields:
- "summary": one-paragraph plain-English summary of the change
- "change_type": one of "feature", "bugfix", "refactor", "docs", "test", "chore"
- "risk_level": one of "low", "medium", "high"
- "issues": a list of objects, each with "file", "line_hint", "severity" (info/warning/error), and "description"
- "positive_notes": a list of strings noting things done well

Respond ONLY with valid JSON, no markdown fences, no extra text."""

CRITIQUE_PROMPT = """\
You are a senior technical writer and reviewer. The user will give you the title and body \
of an existing GitHub issue or pull request.

Critique it and produce a JSON object:
- "clarity_score": integer 1-10
- "completeness_score": integer 1-10
- "problems": list of strings describing vague language, missing acceptance criteria, \
  unclear descriptions, or other issues
- "suggestions": list of strings with concrete improvements

Respond ONLY with valid JSON, no markdown fences, no extra text."""


@dataclass
class DiffReview:
    summary: str
    change_type: str
    risk_level: str
    issues: list[dict]
    positive_notes: list[str]
    raw: dict


@dataclass
class Critique:
    clarity_score: int
    completeness_score: int
    problems: list[str]
    suggestions: list[str]
    raw: dict


def review_diff(diff: str) -> DiffReview:
    """Analyze a git diff and return structured review data."""
    if not diff.strip():
        return DiffReview(
            summary="No changes detected.",
            change_type="chore",
            risk_level="low",
            issues=[],
            positive_notes=[],
            raw={},
        )
    data = chat_json(REVIEW_DIFF_PROMPT, diff)
    return DiffReview(
        summary=data.get("summary", ""),
        change_type=data.get("change_type", "chore"),
        risk_level=data.get("risk_level", "low"),
        issues=data.get("issues", []),
        positive_notes=data.get("positive_notes", []),
        raw=data,
    )


def critique_item(title: str, body: str) -> Critique:
    """Critique an existing issue or PR for clarity and completeness."""
    user_msg = f"## Title\n{title}\n\n## Body\n{body}"
    data = chat_json(CRITIQUE_PROMPT, user_msg)
    return Critique(
        clarity_score=data.get("clarity_score", 0),
        completeness_score=data.get("completeness_score", 0),
        problems=data.get("problems", []),
        suggestions=data.get("suggestions", []),
        raw=data,
    )
