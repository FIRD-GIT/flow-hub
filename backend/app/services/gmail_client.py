"""Gmail API client framework.

Safety contract:
  - This module exposes `is_configured()` which returns False unless the user
    has provided all three OAuth credentials (client id, client secret,
    refresh token). Nothing reads Gmail until then.
  - The client only ever performs READ operations against Gmail. It never
    sends mail, applies to jobs, deletes messages, or alters labels.
  - Email bodies are truncated to a small excerpt before leaving this module
    so the rest of the system never holds full message content.
"""
import base64
import logging
import urllib.parse
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx

from app.config import settings

logger = logging.getLogger("flow.email_updates.gmail")

GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"
TOKEN_URL = "https://oauth2.googleapis.com/token"
MAX_BYTES = 600


class GmailNotConfiguredError(RuntimeError):
    """Raised when the user tries to sync before providing OAuth credentials."""


def is_configured() -> bool:
    return bool(
        settings.GMAIL_CLIENT_ID and settings.GMAIL_CLIENT_SECRET and settings.GMAIL_REFRESH_TOKEN
    )


def setup_status() -> Dict[str, Any]:
    configured = is_configured()
    steps = []
    if not settings.GMAIL_CLIENT_ID:
        steps.append("Set GMAIL_CLIENT_ID in .env (Google Cloud Console > APIs & Services > Credentials).")
    if not settings.GMAIL_CLIENT_SECRET:
        steps.append("Set GMAIL_CLIENT_SECRET in .env.")
    if not settings.GMAIL_REFRESH_TOKEN:
        steps.append(
            "Complete the one-time OAuth consent flow to obtain a refresh token."
        )
    if not configured:
        steps.append("Restart the backend after populating all three values.")
    return {
        "configured": configured,
        "client_id_present": bool(settings.GMAIL_CLIENT_ID),
        "client_secret_present": bool(settings.GMAIL_CLIENT_SECRET),
        "refresh_token_present": bool(settings.GMAIL_REFRESH_TOKEN),
        "label": settings.GMAIL_LABEL or None,
        "setup_steps": steps,
    }


class GmailClient:
    def __init__(
        self,
        client: Optional[httpx.AsyncClient] = None,
        *,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        refresh_token: Optional[str] = None,
        access_token: Optional[str] = None,
        request_timeout: float = 15.0,
    ) -> None:
        if not is_configured() and access_token is None:
            raise GmailNotConfiguredError(
                "Gmail is not configured. Set GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET "
                "and GMAIL_REFRESH_TOKEN in .env, then restart."
            )
        self._client = client
        self._timeout = request_timeout
        self._client_id = client_id if client_id is not None else settings.GMAIL_CLIENT_ID
        self._client_secret = client_secret if client_secret is not None else settings.GMAIL_CLIENT_SECRET
        self._refresh_token = refresh_token if refresh_token is not None else settings.GMAIL_REFRESH_TOKEN
        self._access_token = access_token

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _ensure_access_token(self, client: httpx.AsyncClient) -> str:
        if self._access_token:
            return self._access_token
        response = await client.post(
            TOKEN_URL,
            data={
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "refresh_token": self._refresh_token,
                "grant_type": "refresh_token",
            },
        )
        response.raise_for_status()
        self._access_token = response.json()["access_token"]
        return self._access_token

    def _auth_headers(self, token: str) -> Dict[str, str]:
        return {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    @staticmethod
    def _build_query(label: Optional[str]) -> str:
        base = "(subject:application OR subject:applied OR subject:interview OR subject:assessment "
        base += "OR subject:offer OR subject:rejection OR subject:recruiter OR subject:thank you "
        base += "OR subject:assessment centre OR subject:online test OR subject:update)"
        parts = [base]
        if label:
            parts.append(f"label:{label}")
        return " ".join(parts)

    async def list_messages(
        self,
        *,
        label: Optional[str] = None,
        page_size: int = 50,
        query: Optional[str] = None,
        next_page_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        """List message ids matching the job-application query (metadata only)."""
        client = await self._get_client()
        token = await self._ensure_access_token(client)
        params: Dict[str, Any] = {
            "maxResults": min(page_size, 100),
            "q": query or self._build_query(label or settings.GMAIL_LABEL),
            "labelIds": ["INBOX"],
        }
        if next_page_token:
            params["pageToken"] = next_page_token
        response = await client.get(
            f"{GMAIL_API_BASE}/messages",
            params=params,
            headers=self._auth_headers(token),
        )
        response.raise_for_status()
        return response.json()

    async def get_message(self, message_id: str) -> Dict[str, Any]:
        """Fetch full message metadata + decoded text excerpt."""
        client = await self._get_client()
        token = await self._ensure_access_token(client)
        response = await client.get(
            f"{GMAIL_API_BASE}/messages/{urllib.parse.quote(message_id, safe='')}",
            params={"format": "full", "metadataHeaders": ["From", "To", "Subject", "Date"]},
            headers=self._auth_headers(token),
        )
        response.raise_for_status()
        return response.json()

    @staticmethod
    def extract_text_excerpt(payload: Dict[str, Any], max_bytes: int = MAX_BYTES) -> Optional[str]:
        """Recursively find the text/plain part and truncate it."""
        def walk(node: Dict[str, Any]) -> Optional[str]:
            mime = node.get("mimeType", "")
            if mime == "text/plain":
                data = node.get("body", {}).get("data")
                if data:
                    try:
                        return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
                    except Exception:
                        return None
            if mime.startswith("multipart/"):
                for part in node.get("parts", []) or []:
                    found = walk(part)
                    if found is not None:
                        return found
            return None

        text = walk(payload) or ""
        text = " ".join(text.split())
        if len(text) > max_bytes:
            text = text[:max_bytes] + "…"
        return text or None

    async def fetch_job_related_messages(
        self, *, max_messages: int = 50, label: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """High-level helper: list + hydrate each message with a text excerpt."""
        listed = await self.list_messages(page_size=min(max_messages, 100), label=label)
        messages = listed.get("messages", []) or []
        results: List[Dict[str, Any]] = []
        for item in messages[:max_messages]:
            try:
                full = await self.get_message(item["id"])
            except httpx.HTTPError as exc:
                logger.warning("Skipping message %s: %s", item["id"], exc)
                continue
            headers = {h["name"].lower(): h["value"] for h in full.get("payload", {}).get("headers", [])}
            internal = full.get("internalDate")
            received_at = None
            if internal:
                try:
                    received_at = datetime.utcfromtimestamp(int(internal) / 1000)
                except (ValueError, TypeError, OSError):
                    received_at = None
            results.append({
                "message_id": full.get("id", item["id"]),
                "thread_id": full.get("threadId"),
                "sender": headers.get("from"),
                "subject": headers.get("subject"),
                "received_at": received_at,
                "body_excerpt": self.extract_text_excerpt(full.get("payload", {})),
            })
        return results

