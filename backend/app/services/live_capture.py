from __future__ import annotations

from pathlib import Path
from time import monotonic

from app.config import settings


def capture_live_source(source_url: str, output_path: str, max_seconds: int | None = None) -> dict:
    if not settings.CLIPPING_LIVE_STREAM_ENABLED:
        raise RuntimeError("Live-stream capture is disabled")
    if not source_url:
        raise ValueError("Live source URL is required")
    limit = max(1, max_seconds or settings.CLIPPING_LIVE_CAPTURE_SECONDS)
    try:
        import av
    except ImportError as exc:
        raise RuntimeError("PyAV is required for live capture") from exc

    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    started = monotonic()
    try:
        input_container = av.open(source_url, mode="r", timeout=30)
    except Exception as exc:
        raise RuntimeError(f"Live source could not be opened: {exc}") from exc
    video_stream = next((stream for stream in input_container.streams if stream.type == "video"), None)
    if video_stream is None:
        input_container.close()
        raise RuntimeError("Live source contains no video stream")
    audio_stream = next((stream for stream in input_container.streams if stream.type == "audio"), None)
    output_container = av.open(str(output_file), mode="w", format="mp4")
    out_video = output_container.add_stream("libx264", rate=video_stream.average_rate or 30)
    out_video.width = video_stream.width
    out_video.height = video_stream.height
    out_video.pix_fmt = "yuv420p"
    out_audio = None
    if audio_stream:
        out_audio = output_container.add_stream("aac", rate=audio_stream.rate)
    frame_count = 0
    try:
        for packet in input_container.demux(video_stream, audio_stream):
            if monotonic() - started > limit:
                break
            for frame in packet.decode():
                if frame.type == "video":
                    for encoded in out_video.encode(frame):
                        output_container.mux(encoded)
                    frame_count += 1
                elif out_audio is not None:
                    for encoded in out_audio.encode(frame):
                        output_container.mux(encoded)
        for encoded in out_video.encode():
            output_container.mux(encoded)
        if out_audio is not None:
            for encoded in out_audio.encode():
                output_container.mux(encoded)
    finally:
        output_container.close()
        input_container.close()
    if frame_count == 0:
        if output_file.exists():
            output_file.unlink()
        raise RuntimeError("Live capture produced no video frames")
    return {
        "output_path": str(output_file),
        "frame_count": frame_count,
        "duration_seconds": round(monotonic() - started, 3),
    }
