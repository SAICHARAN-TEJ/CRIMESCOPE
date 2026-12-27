"""
CrimeScope — the one place that talks to the AI model.

Retries what can recover (rate limits, server errors, timeouts). Everything else
fails at once with a message an investigator can act on.
"""

from __future__ import annotations

import asyncio
import json
import re
import weakref
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.logger import get_logger

logger = get_logger("crimescope.llm")

_ATTEMPTS = 4
_MAX_WAIT_S = 30.0
_FATAL = {
    400: "The AI service rejected the request",
    401: "The AI service rejected the API key",
    402: "The AI account is out of credit",
    403: "The AI service refused this request",
    404: "The configured AI model was not found",
    413: "The evidence is too large for the AI model",
}
_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$")

# A semaphore belongs to one event loop, and each worker task runs its own loop.
_slots: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = (
    weakref.WeakKeyDictionary()
)


class LLMError(Exception):
    """The model could not answer. The message is safe to show to users."""


class LLMUnavailable(LLMError):
    """No API key is configured."""


def _slot() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    if loop not in _slots:
        _slots[loop] = asyncio.Semaphore(get_settings().llm_concurrency)
    return _slots[loop]


def _retry_wait(response: httpx.Response | None, attempt: int) -> float:
    if response is not None:
        try:
            return min(float(response.headers["retry-after"]), _MAX_WAIT_S)
        except (KeyError, ValueError):
            pass
    return min(2.0**attempt, _MAX_WAIT_S)


async def chat(
    system: str,
    user: str | list[dict[str, Any]],
    *,
    model: str,
    history: list[dict[str, str]] | None = None,
    json_mode: bool = False,
    timeout: float = 180,
) -> str:
    """Ask the model once and return its text."""
    settings = get_settings()
    if not settings.openrouter_api_key:
        raise LLMUnavailable("No AI key is configured")

    body: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            *(history or []),
            {"role": "user", "content": user},
        ],
    }
    if settings.llm_temperature is not None:
        body["temperature"] = settings.llm_temperature
    if settings.llm_reasoning_effort:
        body["reasoning_effort"] = settings.llm_reasoning_effort
    if json_mode:
        body["response_format"] = {"type": "json_object"}

    async with _slot(), httpx.AsyncClient(timeout=timeout) as client:
        for attempt in range(_ATTEMPTS):
            response = None
            try:
                # The client's own timeout measures silence, and OpenRouter keeps sending
                # filler while a model thinks. This one limits the whole call.
                async with asyncio.timeout(timeout):
                    response = await client.post(
                        f"{settings.llm_base_url.rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {settings.openrouter_api_key}"},
                        json=body,
                    )
                if response.status_code in _FATAL:
                    # The body can echo evidence, so only the status is logged.
                    logger.error("Model call refused: HTTP %s (%s)", response.status_code, model)
                    raise LLMError(_FATAL[response.status_code])
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
                if content:
                    return content
            except (httpx.HTTPError, TimeoutError, KeyError, IndexError, TypeError, ValueError) as e:
                logger.warning("Model call failed (try %s): %s", attempt + 1, type(e).__name__)
            if attempt < _ATTEMPTS - 1:
                await asyncio.sleep(_retry_wait(response, attempt))
    raise LLMError("The AI service did not respond")


async def chat_json(system: str, user: str | list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
    """Ask for a JSON object. One retry when the reply is not valid JSON."""
    for _ in range(2):
        text = _FENCE_RE.sub("", (await chat(system, user, json_mode=True, **kwargs)).strip())
        try:
            data = json.loads(text)
        except ValueError:
            continue
        if isinstance(data, dict):
            return data
    raise LLMError("The AI service returned an unreadable answer")
