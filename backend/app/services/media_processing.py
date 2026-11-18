from __future__ import annotations

import hashlib
import mimetypes
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator


@dataclass(frozen=True)
class MediaMetadata:
    sha256: str
    size_bytes: int
    mime_type: str
    duration_ms: int
    container: str
    audio_codec: str | None
    video_codec: str | None


def inspect_media(path: str, max_bytes: int) -> MediaMetadata:
    media_path = Path(path).expanduser()
    if not media_path.is_file():
        raise FileNotFoundError(f"Media file does not exist: {path}")
    size_bytes = media_path.stat().st_size
    if size_bytes <= 0:
        raise ValueError("Media file is empty")
    if size_bytes > max_bytes:
        raise ValueError(f"Media file exceeds configured limit of {max_bytes} bytes")

    try:
        import av
    except ImportError as exc:
        raise RuntimeError("PyAV is required for local media inspection") from exc

    digest = hashlib.sha256()
    with media_path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)

    try:
        container = av.open(str(media_path))
    except Exception as exc:
        raise ValueError(f"Media file could not be decoded: {exc}") from exc
    with container:
        streams = list(container.streams)
        if not streams:
            raise ValueError("Media file contains no audio or video streams")
        duration_us = container.duration or 0
        audio = next((stream for stream in streams if stream.type == "audio"), None)
        video = next((stream for stream in streams if stream.type == "video"), None)
        duration_ms = int(duration_us / 1000)
        if duration_ms <= 0:
            durations = [stream.duration * float(stream.time_base) for stream in streams if stream.duration]
            duration_ms = int(max(durations, default=0) * 1000)
        if duration_ms <= 0:
            raise ValueError("Media duration could not be determined")
        mime_type = mimetypes.guess_type(media_path.name)[0] or "application/octet-stream"
        return MediaMetadata(
            sha256=digest.hexdigest(),
            size_bytes=size_bytes,
            mime_type=mime_type,
            duration_ms=duration_ms,
            container=getattr(container.format, "name", "unknown"),
            audio_codec=audio.codec_context.name if audio else None,
            video_codec=video.codec_context.name if video else None,
        )


def transcribe_local(
    path: str,
    model_name: str,
    device: str,
    compute_type: str,
    model_dir: str | None = None,
) -> tuple[str, Iterator[Any]]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("faster-whisper is not installed") from exc

    kwargs = {"device": device, "compute_type": compute_type}
    if model_dir:
        kwargs["download_root"] = model_dir
    model = WhisperModel(model_name, **kwargs)
    segments, _info = model.transcribe(path, beam_size=5, vad_filter=True)
    return f"faster-whisper:{model_name}", segments
