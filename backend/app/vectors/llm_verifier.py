"""The adversarial LLM verifier.

The deterministic vectors decide what is true. The model only ranks and words
the findings, and it is held to the evidence by a citation check: every
source_id it returns must appear verbatim in the payload it was given. A model
that cites anything else has its narrative discarded and the response says so.

Providers:
    gemini  (default)  google-genai, model from settings.GEMINI_MODEL
    ollama  (switch)   a local server at settings.OLLAMA_BASE_URL
    none               skip the model entirely

With no key and no local server the analysis still returns every deterministic
finding; only the written brief is missing, and status is NOT_RUN with the
reason.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from app.config import get_settings
from app.schemas.redteam import LLMVerification
from app.vectors.prompts import ADVERSARIAL_BRIEF_SCHEMA, SYSTEM_PROMPT, build_input_evidence

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 25.0


def collect_source_ids(payload: dict[str, Any]) -> set[str]:
    """Every citation the model is allowed to use."""
    ids: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in {"evidence_refs", "source_ids"} and isinstance(value, list):
                    ids.update(str(v) for v in value)
                elif key in {"ref", "source_id"} and isinstance(value, str):
                    ids.add(value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(payload)
    return ids


def _extract_json(text: str) -> dict[str, Any] | None:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            return None
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
    return parsed if isinstance(parsed, dict) else None


def _narrative_from(brief: dict[str, Any]) -> str:
    parts: list[str] = []
    if brief.get("narrative"):
        parts.append(str(brief["narrative"]).strip())
    for flag in brief.get("flags", []) or []:
        if not isinstance(flag, dict):
            continue
        parts.append(
            f"[{flag.get('severity', '?')}] {flag.get('failure_mechanism', '').strip()} "
            f"Action: {flag.get('clinician_action', '').strip()} "
            f"(source: {flag.get('source_id', '?')})"
        )
    return "\n\n".join(p for p in parts if p)


def _cited_ids(brief: dict[str, Any]) -> list[str]:
    out = []
    for flag in brief.get("flags", []) or []:
        if isinstance(flag, dict) and flag.get("source_id"):
            out.append(str(flag["source_id"]))
    return out


def _call_gemini(prompt: str, model: str, api_key: str) -> tuple[str | None, str | None]:
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        return None, "the google-genai package is not installed"
    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_json_schema=ADVERSARIAL_BRIEF_SCHEMA,
                temperature=0.0,
            ),
        )
        return response.text, None
    except Exception as exc:  # the API's own error text is what the user needs
        return None, f"{type(exc).__name__}: {exc}"


def _call_ollama(prompt: str, model: str, base_url: str) -> tuple[str | None, str | None]:
    import httpx

    try:
        reply = httpx.post(
            f"{base_url.rstrip('/')}/api/chat",
            json={
                "model": model,
                "format": "json",
                "stream": False,
                "options": {"temperature": 0.0},
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
            },
            timeout=TIMEOUT_SECONDS,
        )
        reply.raise_for_status()
        return reply.json().get("message", {}).get("content"), None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"


def verify(findings: dict[str, Any]) -> LLMVerification:
    settings = get_settings()
    provider = settings.LLM_PROVIDER

    if provider == "none":
        return LLMVerification(
            status="NOT_RUN",
            provider="none",
            detail="The verifier is switched off, so every finding below is the deterministic result.",
        )

    allowed_ids = collect_source_ids(findings)
    prompt = build_input_evidence(findings)

    if provider == "gemini":
        model = settings.GEMINI_MODEL
        if not settings.GEMINI_API_KEY:
            return LLMVerification(
                status="NOT_RUN",
                provider="gemini",
                model=model,
                detail=(
                    "No GEMINI_API_KEY is set, so the written brief was not generated. "
                    "Every finding below is the deterministic result. Add a key to "
                    "backend/.env, or set LLM_PROVIDER=ollama to use a local model."
                ),
            )
        raw, error = _call_gemini(prompt, model, settings.GEMINI_API_KEY)
    else:
        model = settings.OLLAMA_MODEL
        raw, error = _call_ollama(prompt, model, settings.OLLAMA_BASE_URL)
        if error:
            error = (
                f"{error}. Check that Ollama is running at {settings.OLLAMA_BASE_URL} "
                f"and that the model {model} is pulled."
            )

    if error:
        return LLMVerification(status="ERROR", provider=provider, model=model, detail=error)
    if not raw:
        return LLMVerification(
            status="ERROR",
            provider=provider,
            model=model,
            detail="The model returned an empty response.",
        )

    brief = _extract_json(raw)
    if brief is None:
        return LLMVerification(
            status="ERROR",
            provider=provider,
            model=model,
            detail="The model's reply was not valid JSON, so it was discarded.",
        )

    cited = _cited_ids(brief)
    invented = sorted({c for c in cited if c not in allowed_ids})
    passed = not invented

    if not passed:
        return LLMVerification(
            status="ERROR",
            provider=provider,
            model=model,
            narrative=None,
            citation_check_passed=False,
            invented_source_ids=invented,
            detail=(
                "The written brief was discarded: it cited "
                f"{len(invented)} source id(s) that are not in the evidence it was given. "
                "The deterministic findings below are unaffected."
            ),
        )

    status = "ISSUES_FOUND" if (brief.get("flags") or []) else "CLEAR"
    if brief.get("status") in {"CLEAR", "ISSUES_FOUND"}:
        status = brief["status"]
    return LLMVerification(
        status=status,
        provider=provider,
        model=model,
        narrative=_narrative_from(brief) or None,
        citation_check_passed=True,
        invented_source_ids=[],
        detail=None,
    )
