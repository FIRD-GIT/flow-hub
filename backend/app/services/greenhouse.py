"""Greenhouse Job Board API client.

Uses the public, documented Greenhouse Job Board API
(https://developers.greenhouse.io/job-board.html) for boards the user has
explicitly allowlisted. This is a permitted public API - no scraping of
LinkedIn/Indeed or other sites that prohibit automated extraction.

Politeness / robustness:
  - every request has a timeout,
  - a configurable inter-request delay rate-limits board fetches,
  - page fetching is capped (DISCOVERY_MAX_PAGES),
  - every board failure is logged and does not abort other boards.
"""
import asyncio
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx

from app.config import settings

logger = logging.getLogger("flow.discovery.greenhouse")

GREENHOUSE_BASE_URL = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"


class GreenhouseClient:
    def __init__(
        self,
        client: Optional[httpx.AsyncClient] = None,
        timeout: Optional[float] = None,
        delay: Optional[float] = None,
        max_pages: Optional[int] = None,
    ) -> None:
        self._client = client
        self._timeout = timeout if timeout is not None else settings.DISCOVERY_REQUEST_TIMEOUT
        self._delay = delay if delay is not None else settings.DISCOVERY_REQUEST_DELAY
        self._max_pages = max_pages if max_pages is not None else settings.DISCOVERY_MAX_PAGES

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def fetch_board(self, board: str) -> List[Dict[str, Any]]:
        """Fetch all (capped) jobs from one allowlisted Greenhouse board."""
        jobs: List[Dict[str, Any]] = []
        client = await self._get_client()
        url = GREENHOUSE_BASE_URL.format(board=board)

        for page in range(self._max_pages):
            try:
                response = await client.get(url)
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                logger.error(
                    "Greenhouse board %r returned HTTP %s (page %d)",
                    board, exc.response.status_code, page + 1,
                )
                break
            except httpx.HTTPError as exc:
                logger.error("Greenhouse board %r request failed: %s", board, exc)
                break

            try:
                data = response.json()
            except ValueError:
                logger.error("Greenhouse board %r returned non-JSON body", board)
                break

            batch = data.get("jobs", []) or []
            jobs.extend(batch)

            # The public job-board endpoint returns the full listing in one
            # payload; 'next' style pagination is not part of its contract.
            # Loop defensively but stop when no more items arrive.
            if len(batch) < 500 or page == self._max_pages - 1:
                break
            if self._delay:
                await asyncio.sleep(self._delay)

        logger.info("Greenhouse board %r yielded %d postings", board, len(jobs))
        return jobs

    def parse_job(self, board: str, raw: Dict[str, Any]) -> Dict[str, Any]:
        """Map a Greenhouse posting to Opportunity-shaped kwargs.

        Only fields the Opportunity model actually has are produced.
        """
        updated_raw = raw.get("updated_at")
        posted_at = None
        if updated_raw:
            try:
                posted_at = datetime.fromisoformat(str(updated_raw).replace("Z", "+00:00"))
            except ValueError:
                logger.debug("Unparseable posted_at %r for board %s", updated_raw, board)

        location = ""
        loc_obj = raw.get("location")
        if isinstance(loc_obj, dict):
            location = loc_obj.get("name") or ""
        elif isinstance(loc_obj, str):
            location = loc_obj

        return {
            "company": (raw.get("company_name") or board).strip() or board,
            "title": (raw.get("title") or "").strip(),
            "url": raw.get("absolute_url") or None,
            "source": "greenhouse",
            "external_id": str(raw.get("id") or ""),
            "location": location or None,
            "department": None,
            "posted_at": posted_at,
            "raw_description": raw.get("content") or None,
        }

    async def fetch_boards(self, boards: List[str]) -> List[Dict[str, Any]]:
        all_jobs: List[Dict[str, Any]] = []
        for idx, board in enumerate(boards):
            if idx and self._delay:
                await asyncio.sleep(self._delay)
            for raw in await self.fetch_board(board):
                parsed = self.parse_job(board, raw)
                if parsed["title"] and parsed["external_id"]:
                    all_jobs.append(parsed)
                else:
                    logger.warning("Skipping malformed Greenhouse posting on %r (id=%r)", board, raw.get("id"))
        return all_jobs
