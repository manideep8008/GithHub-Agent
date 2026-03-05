"""Gatekeeper agent — reflects on drafts to ensure quality before submission."""

from __future__ import annotations

from dataclasses import dataclass

from agents.llm import chat_json
from agents.writer import Draft

REFLECT_PROMPT = """\
You are a quality gatekeeper reviewing a draft GitHub issue or pull request \
before it is submitted.

Check the draft for:
1. Unsupported claims — statements not backed by evidence from the review
2. Missing required fields — description, evidence, risk assessment, acceptance criteria (issues) or testing plan (PRs)
3. Vague language — terms like "various", "some", "might", "etc." without specifics
4. Actionability — are the acceptance criteria or testing steps concrete and testable?
5. Professional tone — appropriate language for a public GitHub repository

Produce a JSON object:
- "verdict": "PASS" or "FAIL"
- "score": integer 1-10 (overall quality)
- "issues": list of objects, each with "category" (one of the 5 above), "description", and "severity" ("minor" or "major")
- "feedback": a plain-English paragraph summarizing what needs to change (empty string if PASS)

A draft should PASS if score >= 7 and there are no major issues.

Respond ONLY with valid JSON, no markdown fences, no extra text."""

REFLECT_IMPROVEMENT_PROMPT = """\
You are a quality gatekeeper comparing an improved draft to the original version \
of a GitHub issue or pull request.

Determine whether the improvement is actually better than the original.

Produce a JSON object:
- "verdict": "BETTER" or "NOT_BETTER"
- "score_before": integer 1-10
- "score_after": integer 1-10
- "improvements": list of strings — what got better
- "regressions": list of strings — what got worse (empty if none)
- "feedback": a plain-English paragraph summarizing the comparison

Respond ONLY with valid JSON, no markdown fences, no extra text."""


@dataclass
class Reflection:
    verdict: str     # "PASS" or "FAIL"
    score: int
    issues: list[dict]
    feedback: str
    raw: dict


@dataclass
class ImprovementReflection:
    verdict: str     # "BETTER" or "NOT_BETTER"
    score_before: int
    score_after: int
    improvements: list[str]
    regressions: list[str]
    feedback: str
    raw: dict


def reflect(draft: Draft) -> Reflection:
    """Reflect on a draft and decide if it's ready for submission."""
    user_msg = (
        f"## Draft ({draft.item_type})\n"
        f"Title: {draft.title}\n\n"
        f"Body:\n{draft.body}\n\n"
        f"Labels: {', '.join(draft.labels)}"
    )
    data = chat_json(REFLECT_PROMPT, user_msg)
    return Reflection(
        verdict=data.get("verdict", "FAIL"),
        score=data.get("score", 0),
        issues=data.get("issues", []),
        feedback=data.get("feedback", ""),
        raw=data,
    )


def reflect_improvement(
    original_title: str,
    original_body: str,
    improved: Draft,
) -> ImprovementReflection:
    """Compare an improved draft against the original."""
    user_msg = (
        f"## Original\n"
        f"Title: {original_title}\n\n"
        f"Body:\n{original_body}\n\n"
        f"## Improved Version\n"
        f"Title: {improved.title}\n\n"
        f"Body:\n{improved.body}"
    )
    data = chat_json(REFLECT_IMPROVEMENT_PROMPT, user_msg)
    return ImprovementReflection(
        verdict=data.get("verdict", "NOT_BETTER"),
        score_before=data.get("score_before", 0),
        score_after=data.get("score_after", 0),
        improvements=data.get("improvements", []),
        regressions=data.get("regressions", []),
        feedback=data.get("feedback", ""),
        raw=data,
    )
