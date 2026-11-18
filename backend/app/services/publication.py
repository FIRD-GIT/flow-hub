from pathlib import Path
from typing import Optional

import httpx

from app.config import settings


def _youtube_access_token() -> str:
    if settings.YOUTUBE_ACCESS_TOKEN:
        return settings.YOUTUBE_ACCESS_TOKEN
    if not all(
        (
            settings.YOUTUBE_REFRESH_TOKEN,
            settings.YOUTUBE_CLIENT_ID,
            settings.YOUTUBE_CLIENT_SECRET,
        )
    ):
        raise RuntimeError(
            "YouTube publishing requires YOUTUBE_ACCESS_TOKEN or refresh OAuth credentials"
        )
    response = httpx.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": settings.YOUTUBE_CLIENT_ID,
            "client_secret": settings.YOUTUBE_CLIENT_SECRET,
            "refresh_token": settings.YOUTUBE_REFRESH_TOKEN,
            "grant_type": "refresh_token",
        },
        timeout=30,
    )
    response.raise_for_status()
    token = response.json().get("access_token")
    if not token:
        raise RuntimeError("YouTube OAuth refresh returned no access token")
    return token


def publish_to_youtube(
    file_path: Path,
    title: Optional[str],
    description: Optional[str],
) -> str:
    token = _youtube_access_token()
    metadata = {
        "snippet": {
            "title": (title or file_path.stem)[:100],
            "description": description or "",
            "categoryId": "20",
        },
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Upload-Content-Type": "video/mp4",
        "X-Upload-Content-Length": str(file_path.stat().st_size),
    }
    init = httpx.post(
        "https://www.googleapis.com/upload/youtube/v3/videos",
        params={"uploadType": "resumable", "part": "snippet,status"},
        headers=headers,
        json=metadata,
        timeout=30,
    )
    init.raise_for_status()
    upload_url = init.headers.get("Location")
    if not upload_url:
        raise RuntimeError("YouTube upload initialization returned no upload URL")
    upload = httpx.put(
        upload_url,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "video/mp4",
        },
        content=file_path.read_bytes(),
        timeout=900,
    )
    upload.raise_for_status()
    video_id = upload.json().get("id")
    if not video_id:
        raise RuntimeError("YouTube upload returned no video ID")
    return f"https://www.youtube.com/watch?v={video_id}"


def publish_to_tiktok(
    file_path: Path,
    title: Optional[str],
    description: Optional[str],
) -> str:
    if not settings.TIKTOK_ACCESS_TOKEN:
        raise RuntimeError("TikTok publishing requires TIKTOK_ACCESS_TOKEN")
    size = file_path.stat().st_size
    init = httpx.post(
        "https://open.tiktokapis.com/v2/post/publish/video/init/",
        headers={
            "Authorization": f"Bearer {settings.TIKTOK_ACCESS_TOKEN}",
            "Content-Type": "application/json",
        },
        json={
            "post_info": {
                "title": (title or file_path.stem)[:150],
                "description": description or "",
                "privacy_level": "PUBLIC_TO_EVERYONE",
                "disable_duet": False,
                "disable_comment": False,
                "disable_stitch": False,
            },
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": size,
                "chunk_size": size,
                "total_chunk_count": 1,
            },
        },
        timeout=30,
    )
    init.raise_for_status()
    payload = init.json()
    data = payload.get("data") or {}
    upload_url = data.get("upload_url")
    publish_id = data.get("publish_id")
    if not upload_url:
        raise RuntimeError("TikTok upload initialization returned no upload URL")
    upload = httpx.put(
        upload_url,
        headers={"Content-Type": "video/mp4", "Content-Length": str(size)},
        content=file_path.read_bytes(),
        timeout=900,
    )
    upload.raise_for_status()
    if publish_id:
        return f"https://www.tiktok.com/@me/video/{publish_id}"
    return "tiktok://publish/queued"
