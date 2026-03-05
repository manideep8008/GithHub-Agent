"""Shared LLM calling helper — talks to Ollama via its OpenAI-compatible API."""

from __future__ import annotations

import json
import re
from typing import Any

from openai import OpenAI

import config

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(
            base_url=config.OLLAMA_BASE_URL,
            api_key="ollama",  # Ollama doesn't need a real key
        )
    return _client


def chat(
    system_prompt: str,
    user_message: str,
    model: str | None = None,
    temperature: float = 0.3,
) -> str:
    """Send a single system+user message pair and return the assistant text."""
    client = _get_client()
    resp = client.chat.completions.create(
        model=model or config.OLLAMA_MODEL,
        temperature=temperature,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
    )
    return resp.choices[0].message.content or ""


def _repair_json(text: str) -> str:
    """Attempt to fix common LLM JSON mistakes before parsing.

    Fixes:
    - Unquoted values like  "key": 2-3  →  "key": "2-3"
    - Trailing commas before } or ]
    - Single quotes → double quotes (outside of already-double-quoted strings)
    """
    # Fix unquoted bare expressions that aren't numbers, booleans, or null
    # e.g. "line_hint": 2-3  →  "line_hint": "2-3"
    # Match: colon, optional whitespace, then something that is NOT a valid
    # JSON literal (string, number, true, false, null, {, [)
    text = re.sub(
        r':\s*([A-Za-z0-9_.~*/-]+(?:\s+[A-Za-z0-9_.~*/-]+)*)\s*([,}\]])',
        lambda m: _fix_value(m),
        text,
    )

    # Remove trailing commas: ,} or ,]
    text = re.sub(r",\s*([}\]])", r"\1", text)

    return text


def _fix_value(m: re.Match) -> str:
    """If a matched value is not valid JSON, wrap it in quotes."""
    val = m.group(1).strip()
    tail = m.group(2)
    # Check if it's already a valid JSON primitive
    if val in ("true", "false", "null"):
        return f": {val}{tail}"
    try:
        # Valid number?
        json.loads(val)
        return f": {val}{tail}"
    except (json.JSONDecodeError, ValueError):
        # Not a valid JSON literal — quote it
        escaped = val.replace("\\", "\\\\").replace('"', '\\"')
        return f': "{escaped}"{tail}'


def _extract_json(text: str) -> str:
    """Best-effort extraction of a JSON object from LLM output.

    Handles:
    - markdown code fences (```json ... ```)
    - leading/trailing prose around the JSON object
    - nested braces
    - common LLM JSON errors (via _repair_json)
    """
    cleaned = text.strip()

    # 1. Strip markdown fences
    fence_match = re.search(r"```(?:json)?\s*\n?(.*?)```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    # 2. If the whole string is valid JSON, return it
    try:
        json.loads(cleaned)
        return cleaned
    except json.JSONDecodeError:
        pass

    # 3. Find the first '{' and match to its closing '}'
    start = cleaned.find("{")
    if start == -1:
        return cleaned  # give up, let caller error
    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(cleaned)):
        ch = cleaned[i]
        if escape:
            escape = False
            continue
        if ch == "\\":
            escape = True
            continue
        if ch == '"' and not escape:
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                extracted = cleaned[start : i + 1]
                # Try repair if it doesn't parse as-is
                try:
                    json.loads(extracted)
                    return extracted
                except json.JSONDecodeError:
                    return _repair_json(extracted)
    # If we never balanced, return from start to end (repaired)
    return _repair_json(cleaned[start:])


def chat_json(
    system_prompt: str,
    user_message: str,
    model: str | None = None,
    temperature: float = 0.2,
    max_retries: int = 2,
) -> dict[str, Any]:
    """Like chat() but parses the response as JSON.

    The system prompt should instruct the model to respond with valid JSON only.
    Retries up to *max_retries* times on parse failure.
    """
    last_error: Exception | None = None
    last_raw: str = ""
    for attempt in range(1 + max_retries):
        raw = chat(system_prompt, user_message, model=model, temperature=temperature)
        last_raw = raw
        extracted = _extract_json(raw)
        try:
            return json.loads(extracted)
        except json.JSONDecodeError as exc:
            last_error = exc
            # Bump temperature slightly on retry to get different output
            temperature = min(temperature + 0.1, 0.8)
    raise RuntimeError(
        f"Failed to parse JSON from LLM after {1 + max_retries} attempts.\n"
        f"Last error: {last_error}\n"
        f"Last raw output:\n{last_raw[:500]}"
    )
