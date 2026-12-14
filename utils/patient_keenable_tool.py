"""
PatientKeenableTool — web search via Keenable, returning the same organic
shape that PatientSerperDevTool / market_records already consume.

API: https://docs.keenable.ai — keyed ``POST /v1/search``, keyless
``POST /v1/search/public`` (``KEENABLE_KEYLESS=1``); each hit exposes
``results[].url`` and ``results[].snippet`` (mapped to Serper's ``link`` /
``snippet`` organic fields).

Retry rules match PatientSerperDevTool: 4xx fails fast, 429/5xx and network
errors retry up to MAX_RETRIES within RETRY_BUDGET_SECONDS.
"""

import logging
import os
import time
from typing import Any, Dict, Optional

import requests

from utils.market_records import KEENABLE_TOOL_NAME

# Kept for tests that imported the old alias.
SERPER_TOOL_NAME = KEENABLE_TOOL_NAME
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
MAX_RETRIES = 2
BACKOFF_BASE_SECONDS = 1.0
RETRY_BUDGET_SECONDS = 3.0

logger = logging.getLogger(__name__)

_LOGGED_BODY_CHARS = 300
_KEENABLE_TITLE = "ProspectAI"


def _truthy(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


class PatientKeenableTool:
    """CrewAI-compatible search tool that maps Keenable results to Serper's organic payload.

    Results use the same organic shape as Serper; ``market_records`` records corpus
    ``source`` as ``keenable`` when this tool is the configured provider.
    """

    name = KEENABLE_TOOL_NAME
    description = "Search the web for current information."

    def _run(self, search_query: str, search_type: str = "search") -> Dict[str, Any]:
        del search_type
        return self._make_api_request(search_query)

    def _once(self, search_query: str) -> Dict[str, Any]:
        key = os.getenv("KEENABLE_API_KEY", "").strip()
        keyless = not key and _truthy("KEENABLE_KEYLESS")
        if not key and not keyless:
            raise RuntimeError("KEENABLE_API_KEY is not set")
        url = "https://api.keenable.ai/v1/search" if key else "https://api.keenable.ai/v1/search/public"
        headers = {"Content-Type": "application/json"}
        if key:
            headers["X-API-Key"] = key
        else:
            headers["X-Keenable-Title"] = _KEENABLE_TITLE
        response = requests.post(
            url,
            headers=headers,
            json={"query": search_query, "max_results": 10},
            timeout=15,
        )
        response.raise_for_status()
        data = response.json() if response.content else {}
        results = data.get("results") if isinstance(data, dict) else None
        organic = []
        if isinstance(results, list):
            for index, item in enumerate(results, 1):
                if not isinstance(item, dict):
                    continue
                organic.append({
                    "title": item.get("title") or "",
                    "link": item.get("url") or "",
                    "snippet": item.get("snippet") or "",
                    "position": index,
                })
        return {"organic": organic}

    def _make_api_request(self, search_query: str) -> Dict[str, Any]:
        attempt = 0
        started = time.monotonic()
        while True:
            try:
                return self._once(search_query)
            except requests.exceptions.RequestException as e:
                response = getattr(e, "response", None)
                status: Optional[int] = response.status_code if response is not None else None
                body = (
                    response.content.decode("utf-8", errors="replace")
                    if response is not None else str(e)
                )[:_LOGGED_BODY_CHARS]
                is_retryable = status is None or status in RETRYABLE_STATUS_CODES

                if not is_retryable:
                    logger.error(
                        "Keenable request failed with non-retryable status %s -- not retrying. Response: %s",
                        status, body,
                    )
                    raise

                attempt += 1
                if attempt > MAX_RETRIES:
                    logger.error(
                        "Keenable request failed with status %s after %d retries. Response: %s",
                        status, MAX_RETRIES, body,
                    )
                    raise

                backoff = BACKOFF_BASE_SECONDS * (2 ** (attempt - 1))
                remaining = RETRY_BUDGET_SECONDS - (time.monotonic() - started)
                if backoff > remaining:
                    logger.warning(
                        "Keenable retry budget of %.1fs spent (status %s, attempt %d/%d); "
                        "not waiting %.1fs, giving up",
                        RETRY_BUDGET_SECONDS, status, attempt, MAX_RETRIES, backoff,
                    )
                    raise
                logger.warning(
                    "Keenable request failed with retryable status %s (attempt %d/%d); retrying in %.1fs",
                    status, attempt, MAX_RETRIES, backoff,
                )
                time.sleep(backoff)
