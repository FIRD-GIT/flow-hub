from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import numpy as np


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def render_vertical_clip(
    source_path: str,
    output_path: str,
    start_ms: int,
    end_ms: int,
    width: int = 720,
    height: int = 1280,
    style: str = "story",
    captions: list[dict] | None = None,
) -> dict:
    if end_ms <= start_ms:
        raise ValueError("render end must be greater than render start")
    if width <= 0 or height <= 0:
        raise ValueError("render dimensions must be positive")
    if style not in {"story", "fast", "cinematic"}:
        raise ValueError(f"unsupported editorial style: {style}")
    try:
        import av
    except ImportError as exc:
        raise RuntimeError("PyAV is required for rendering") from exc

    source = av.open(source_path)
    output = av.open(output_path, mode="w", format="mp4")
    video_stream = next((stream for stream in source.streams if stream.type == "video"), None)
    audio_stream = next((stream for stream in source.streams if stream.type == "audio"), None)
    if video_stream is None:
        source.close()
        output.close()
        raise ValueError("rendering requires a video stream")
    out_video = output.add_stream("libx264", rate=video_stream.average_rate or 30)
    out_video.width = width
    out_video.height = height
    out_video.pix_fmt = "yuv420p"
    out_video.options = {"preset": "ultrafast", "crf": "23"}
    out_audio = output.add_stream("aac", rate=audio_stream.rate) if audio_stream else None
    start_seconds = start_ms / 1000
    end_seconds = end_ms / 1000
    frame_count = 0
    audio_present = False
    try:
        for packet in source.demux(video_stream, audio_stream):
            stream_type = packet.stream.type
            for frame in packet.decode():
                timestamp = float(frame.time) if frame.time is not None else 0.0
                if timestamp < start_seconds or timestamp > end_seconds:
                    continue
                if stream_type == "video":
                    rgb = frame.to_ndarray(format="rgb24")
                    source_h, source_w = rgb.shape[:2]
                    scale = min(width / source_w, height / source_h)
                    if style == "fast":
                        scale = max(scale, (width * 1.08) / source_w, (height * 1.08) / source_h)
                    scaled_w = max(1, int(source_w * scale))
                    scaled_h = max(1, int(source_h * scale))
                    resized = av.VideoFrame.from_ndarray(rgb, format="rgb24").reformat(
                        width=scaled_w,
                        height=scaled_h,
                        format="rgb24",
                    ).to_ndarray(format="rgb24")
                    if scaled_w > width:
                        crop_left = (scaled_w - width) // 2
                        resized = resized[:, crop_left:crop_left + width]
                        scaled_w = width
                    if scaled_h > height:
                        crop_top = (scaled_h - height) // 2
                        resized = resized[crop_top:crop_top + height, :]
                        scaled_h = height
                    canvas = np.zeros((height, width, 3), dtype=np.uint8)
                    top = (height - scaled_h) // 2
                    left = (width - scaled_w) // 2
                    canvas[top:top + scaled_h, left:left + scaled_w] = resized
                    if style == "cinematic":
                        bar_height = max(24, height // 18)
                        canvas[:bar_height] = np.array([14, 18, 28], dtype=np.uint8)
                        canvas[-bar_height:] = np.array([14, 18, 28], dtype=np.uint8)
                    active_captions = [
                        item for item in (captions or [])
                        if float(item["start_ms"]) <= timestamp * 1000 <= float(item["end_ms"])
                    ]
                    if active_captions:
                        try:
                            from PIL import Image, ImageDraw, ImageFont
                        except ImportError as exc:
                            raise RuntimeError("Pillow is required for captioned rendering") from exc
                        image = Image.fromarray(canvas)
                        draw = ImageDraw.Draw(image, "RGBA")
                        font_path = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
                        try:
                            font = ImageFont.truetype(font_path, 42 if style != "fast" else 48)
                        except OSError:
                            font = ImageFont.load_default()
                        text = str(active_captions[0]["text"]).strip()
                        if style == "fast":
                            text = text.upper()
                        max_width = int(width * 0.82)
                        words = text.split()
                        lines: list[str] = []
                        current = ""
                        for word in words:
                            candidate_line = f"{current} {word}".strip()
                            if draw.textbbox((0, 0), candidate_line, font=font)[2] <= max_width:
                                current = candidate_line
                            else:
                                if current:
                                    lines.append(current)
                                current = word
                        if current:
                            lines.append(current)
                        line_height = 54 if style != "fast" else 60
                        text_height = line_height * len(lines)
                        box_top = height - text_height - 120
                        draw.rounded_rectangle(
                            (width * 0.08, box_top - 18, width * 0.92, height - 90),
                            radius=18,
                            fill=(0, 0, 0, 170),
                        )
                        for line_index, line in enumerate(lines):
                            bbox = draw.textbbox((0, 0), line, font=font)
                            x = (width - (bbox[2] - bbox[0])) / 2
                            draw.text((x, box_top + line_index * line_height), line, font=font, fill=(255, 255, 255, 255))
                        canvas = np.asarray(image)
                    rendered = av.VideoFrame.from_ndarray(canvas, format="rgb24")
                    for encoded in out_video.encode(rendered):
                        output.mux(encoded)
                    frame_count += 1
                elif stream_type == "audio" and out_audio is not None:
                    for encoded in out_audio.encode(frame):
                        output.mux(encoded)
                    audio_present = True
        for encoded in out_video.encode():
            output.mux(encoded)
        if out_audio is not None:
            for encoded in out_audio.encode():
                output.mux(encoded)
    finally:
        output.close()
        source.close()
    if frame_count == 0:
        raise ValueError("candidate range contained no video frames")
    return {
        "source_sha256": _sha256(source_path),
        "width": width,
        "height": height,
        "duration_ms": end_ms - start_ms,
        "audio_present": audio_present,
        "frame_count": frame_count,
        "settings_json": json.dumps({
            "style": style,
            "width": width,
            "height": height,
            "caption_count": len(captions or []),
        }, sort_keys=True),
    }
