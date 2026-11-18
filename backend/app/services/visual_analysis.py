from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class VisualSignalResult:
    timestamp_ms: int
    frame_index: int
    activity_score: float
    scene_change_score: float


def extract_visual_signals(path: str, sample_interval_ms: int) -> list[VisualSignalResult]:
    """Extract deterministic frame-difference signals from a local video stream."""
    if sample_interval_ms <= 0:
        raise ValueError("sample interval must be positive")
    try:
        import av
    except ImportError as exc:
        raise RuntimeError("PyAV is required for visual analysis") from exc

    results: list[VisualSignalResult] = []
    previous: np.ndarray | None = None
    next_sample_ms = 0
    frame_index = 0
    try:
        container = av.open(path)
    except Exception as exc:
        raise ValueError(f"Video could not be decoded: {exc}") from exc

    with container:
        video_stream = next((stream for stream in container.streams if stream.type == "video"), None)
        if video_stream is None:
            raise ValueError("Visual analysis requires a video stream")
        for frame in container.decode(video=video_stream.index):
            timestamp_ms = int(float(frame.pts * frame.time_base) * 1000) if frame.pts is not None else 0
            if timestamp_ms < next_sample_ms:
                frame_index += 1
                continue
            gray = frame.to_ndarray(format="gray")
            small = gray[:: max(1, gray.shape[0] // 64), :: max(1, gray.shape[1] // 64)].astype(np.float32)
            activity = float(np.mean(np.abs(small - previous))) / 255.0 if previous is not None else 0.0
            scene_change = min(1.0, activity * 2.5)
            results.append(
                VisualSignalResult(
                    timestamp_ms=max(0, timestamp_ms),
                    frame_index=frame_index,
                    activity_score=round(min(1.0, activity), 6),
                    scene_change_score=round(scene_change, 6),
                )
            )
            previous = small
            next_sample_ms = timestamp_ms + sample_interval_ms
            frame_index += 1
    if not results:
        raise ValueError("Video contained no decodable frames")
    return results
