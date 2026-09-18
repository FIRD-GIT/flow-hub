"""
FLOW AI Service (Chief of Staff)
OpenRouter API integration.

IMPORTANT: The LLM is ONLY called from explicit chat requests
(POST /api/flow/chat when the user asks for reasoning/explanation).
Data endpoints (signals, jobs, health, portfolio) never call this module.
"""
import logging
import time
import httpx
from typing import Dict, Any, Optional

from app.config import settings

logger = logging.getLogger("flow.ai")

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# ai_status values: ok | not_requested | not_configured | rate_limited | unavailable
_status_cache: Dict[str, Any] = {"checked_at": 0.0, "status": None}
_STATUS_TTL_SECONDS = 60


async def chat(message: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Call the OpenRouter LLM for reasoning/explanation requests.
    Returns {response, ai_status}. Never raises.
    """
    if not settings.OPENROUTER_API_KEY:
        logger.warning("LLM call skipped: OPENROUTER_API_KEY not configured")
        return {
            "response": None,
            "ai_status": "not_configured",
        }

    system_prompt = (
        "You are FLOW, Chief of Staff AI for FLOW Hub. "
        "You analyse job applications, SMC trading signals, and system health. "
        "Be concise and actionable."
    )
    if context:
        system_prompt += f"\n\nCurrent data: {context}"

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{OPENROUTER_BASE_URL}/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.FLOW_MODEL,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": message},
                    ],
                },
                timeout=30.0,
            )
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"]

            _status_cache["status"] = "ok"
            _status_cache["checked_at"] = time.time()
            logger.info("LLM call succeeded (model=%s)", settings.FLOW_MODEL)

            return {"response": content, "ai_status": "ok"}

    except httpx.HTTPStatusError as e:
        if e.response.status_code == 429:
            logger.warning("LLM rate limited (429) on model=%s", settings.FLOW_MODEL)
            _status_cache["status"] = "rate_limited"
            _status_cache["checked_at"] = time.time()
            return {"response": None, "ai_status": "rate_limited"}

        logger.error("LLM provider error %s: %s", e.response.status_code, e)
        _status_cache["status"] = "unavailable"
        _status_cache["checked_at"] = time.time()
        return {"response": None, "ai_status": "unavailable"}

    except (httpx.RequestError, KeyError, IndexError) as e:
        logger.error("LLM call failed: %s", e)
        _status_cache["status"] = "unavailable"
        _status_cache["checked_at"] = time.time()
        return {"response": None, "ai_status": "unavailable"}


async def get_ai_status() -> Dict[str, Any]:
    """
    Lightweight AI-provider health status for the Health page.
    - not_configured: no API key (grey)
    - rate_limited / unavailable: configured but last call failed (yellow)
    - ok: reachable and responding (green)
    Only performs a network check if the cached status is stale (>60s).
    """
    if not settings.OPENROUTER_API_KEY:
        return {
            "configured": False,
            "status": "not_configured",
            "model": settings.FLOW_MODEL,
        }

    cached = _status_cache["status"]
    age = time.time() - _status_cache["checked_at"]
    if cached and age < _STATUS_TTL_SECONDS:
        return {
            "configured": True,
            "status": cached,
            "model": settings.FLOW_MODEL,
        }

    # Reachability check (cheap: GET /models)
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{OPENROUTER_BASE_URL}/models",
                headers={"Authorization": f"Bearer {settings.OPENROUTER_API_KEY}"},
                timeout=5.0,
            )
            response.raise_for_status()
            _status_cache["status"] = "ok"
    except httpx.HTTPStatusError as e:
        _status_cache["status"] = (
            "rate_limited" if e.response.status_code == 429 else "unavailable"
        )
        logger.warning("AI status check failed: HTTP %s", e.response.status_code)
    except httpx.RequestError as e:
        _status_cache["status"] = "unavailable"
        logger.warning("AI status check unreachable: %s", e)

    _status_cache["checked_at"] = time.time()
    return {
        "configured": True,
        "status": _status_cache["status"],
        "model": settings.FLOW_MODEL,
    }