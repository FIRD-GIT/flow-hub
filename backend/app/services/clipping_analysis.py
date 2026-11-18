import json
import shutil
import subprocess
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.models.analysis_job import AnalysisJob
from app.models.clip_candidate import ClipCandidate
from app.models.clip_evidence import ClipEvidence
from app.models.fused_moment import FusedMoment
from app.models.gameplay_event import GameplayEvent
from app.models.media_asset import MediaAsset
from app.models.transcript_segment import TranscriptSegment
from app.models.visual_signal import VisualSignal
from app.models.render_output import RenderOutput
from app.models.render_quality_check import RenderQualityCheck
from app.models.render_quality_check import RenderQualityCheck
from app.services.media_processing import inspect_media, transcribe_local
from app.services.visual_analysis import extract_visual_signals
from app.services.rendering import render_vertical_clip
from pathlib import Path
import time


def rank_transcript(text: str, duration_ms: int) -> tuple[float, str]:
    keywords = ("bridge", "chase", "escape", "take", "move", "look", "wow")
    hits = [word for word in keywords if word in text.lower()]
    score = min(1.0, 0.35 + min(len(text) / 120.0, 0.25) + len(hits) * 0.08)
    reasons = [f"keyword:{word}" for word in hits]
    if 500 <= duration_ms <= 12_000:
        score = min(1.0, score + 0.1)
        reasons.append("duration:context-preserving")
    if not reasons:
        reasons.append("baseline:transcript-only")
    return round(score, 4), ", ".join(reasons)


def run_fixture_candidate_generation(job: AnalysisJob, db: Session) -> None:
    job.status = "running"
    job.checkpoint = "loading_transcript"
    job.attempts += 1
    db.flush()
    segments = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.asset_id == job.asset_id)
        .order_by(TranscriptSegment.start_ms.asc(), TranscriptSegment.id.asc())
        .all()
    )
    if not segments:
        job.status = "failed"
        job.checkpoint = "no_transcript"
        job.error_message = "No transcript segments are available for this asset"
        db.commit()
        return
    first = segments[0]
    db.add(
        ClipCandidate(
            asset_id=job.asset_id,
            start_ms=first.start_ms,
            end_ms=first.end_ms,
            title="Transcript-led moment",
            reason=f"Transcript evidence: {first.text}",
            confidence=first.confidence,
            state="draft",
        )
    )
    job.status = "completed"
    job.checkpoint = "completed"
    job.error_message = None
    db.commit()


def run_local_vod_processing(job: AnalysisJob, db: Session) -> None:
    asset = db.get(MediaAsset, job.asset_id)
    if asset is None:
        raise ValueError("Media asset not found")
    if asset.rights_status == "blocked":
        raise ValueError("Media rights status blocks processing")
    if settings.CLIPPING_PROVIDER != "local":
        if not settings.CLIPPING_EXTERNAL_PROVIDER_ENABLED:
            raise ValueError("External transcription provider is disabled")
        if settings.CLIPPING_MONTHLY_BUDGET_USD <= 0:
            raise ValueError("External transcription requires a positive monthly budget")
        raise ValueError("External transcription provider adapter is not configured")
    job.status = "running"
    job.attempts += 1
    job.error_message = None
    job.checkpoint = "validating_media"
    db.flush()
    metadata = inspect_media(asset.source_path, settings.CLIPPING_MAX_ASSET_BYTES)
    asset.sha256 = metadata.sha256
    asset.size_bytes = metadata.size_bytes
    asset.mime_type = metadata.mime_type
    asset.duration_ms = metadata.duration_ms
    asset.container = metadata.container
    asset.audio_codec = metadata.audio_codec
    asset.video_codec = metadata.video_codec
    asset.status = "validated"
    job.checkpoint = "transcribing"
    db.flush()

    provider_version, segments = transcribe_local(
        asset.source_path,
        settings.CLIPPING_WHISPER_MODEL,
        settings.CLIPPING_WHISPER_DEVICE,
        settings.CLIPPING_WHISPER_COMPUTE_TYPE,
        settings.CLIPPING_MODEL_DIR or None,
    )
    if not db.query(TranscriptSegment).filter(
        TranscriptSegment.asset_id == asset.id,
        TranscriptSegment.provider_version == provider_version,
    ).count():
        for segment in segments:
            start_ms = int(float(segment.start) * 1000)
            end_ms = int(float(segment.end) * 1000)
            text = segment.text.strip()
            if text and end_ms > start_ms:
                db.add(TranscriptSegment(
                    asset_id=asset.id,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    text=text,
                    provider="faster-whisper",
                    provider_version=provider_version,
                    completeness="complete",
                ))
        db.flush()

    transcript = db.query(TranscriptSegment).filter(
        TranscriptSegment.asset_id == asset.id,
        TranscriptSegment.provider_version == provider_version,
    ).order_by(TranscriptSegment.start_ms.asc(), TranscriptSegment.id.asc()).first()
    if transcript is None:
        job.status = "failed"
        job.checkpoint = "no_speech"
        job.error_message = "Transcription produced no speech segments"
        db.commit()
        return

    reason = f"Local transcription evidence: {transcript.text}"
    score, score_reasons = rank_transcript(transcript.text, transcript.end_ms - transcript.start_ms)
    if not db.query(ClipCandidate).filter(
        ClipCandidate.asset_id == asset.id,
        ClipCandidate.reason == reason,
    ).first():
        candidate = ClipCandidate(
            asset_id=asset.id,
            start_ms=transcript.start_ms,
            end_ms=transcript.end_ms,
            title="Local transcription moment",
            reason=reason,
            confidence=transcript.confidence,
            score=score,
            score_reasons=score_reasons,
            state="draft",
        )
        db.add(candidate)
        db.flush()
        db.add(ClipEvidence(
            candidate_id=candidate.id,
            start_ms=transcript.start_ms,
            end_ms=transcript.end_ms,
            source="faster-whisper",
            label="transcript",
            explanation=transcript.text,
            confidence=transcript.confidence,
            analysis_version=provider_version,
        ))
    job.status = "completed"
    job.checkpoint = "completed"
    asset.status = "processed"
    db.commit()


def run_live_stream_capture(job: AnalysisJob, db: Session) -> None:
    asset = db.get(MediaAsset, job.asset_id)
    if asset is None:
        raise ValueError("Media asset not found")
    if asset.source_type != "live":
        raise ValueError("Live capture requires a source asset marked as live")
    if asset.rights_status == "blocked":
        raise ValueError("Media rights status blocks processing")
    if not asset.source_url:
        raise ValueError("Live capture requires a source_url")

    source_url = asset.source_url.lower()
    if not any(host in source_url for host in ("twitch.tv", "youtube.com", "youtu.be", "kick.com")):
        raise ValueError("Unsupported live source; use Twitch, YouTube Live, or Kick")

    yt_dlp = shutil.which("yt-dlp")
    ffmpeg = shutil.which("ffmpeg")
    if not yt_dlp or not ffmpeg:
        raise RuntimeError(
            "Live capture dependencies unavailable: yt-dlp and ffmpeg must be installed"
        )

    job.status = "running"
    job.attempts += 1
    job.error_message = None
    job.checkpoint = "resolving_live_stream"
    db.flush()

    resolved = subprocess.run(
        [yt_dlp, "--no-warnings", "--no-part", "-g", "--format", "best", asset.source_url],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if resolved.returncode != 0:
        raise RuntimeError(resolved.stderr.strip() or "Unable to resolve live stream")

    stream_url = next((line.strip() for line in resolved.stdout.splitlines() if line.strip()), None)
    if not stream_url:
        raise RuntimeError("Live stream resolver returned no playable URL")

    output_dir = Path(settings.CLIPPING_OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output_path = output_dir / f"live-{asset.id}-{timestamp}.mp4"

    job.checkpoint = "recording"
    db.flush()
    captured = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            stream_url,
            "-t",
            str(settings.CLIPPING_LIVE_CAPTURE_SECONDS),
            "-c",
            "copy",
            "-bsf:a",
            "aac_adtstoasc",
            "-y",
            str(output_path),
        ],
        capture_output=True,
        text=True,
        timeout=settings.CLIPPING_LIVE_CAPTURE_SECONDS + 120,
        check=False,
    )
    if captured.returncode != 0 or not output_path.is_file():
        raise RuntimeError(captured.stderr.strip() or "Live capture failed")

    metadata = inspect_media(str(output_path), settings.CLIPPING_MAX_ASSET_BYTES)
    asset.source_path = str(output_path)
    asset.sha256 = metadata.sha256
    asset.size_bytes = metadata.size_bytes
    asset.mime_type = metadata.mime_type
    asset.duration_ms = metadata.duration_ms
    asset.container = metadata.container
    asset.audio_codec = metadata.audio_codec
    asset.video_codec = metadata.video_codec
    asset.status = "captured"
    job.status = "completed"
    job.checkpoint = "completed"
    db.commit()


def run_visual_analysis(job: AnalysisJob, db: Session) -> None:
    asset = db.get(MediaAsset, job.asset_id)
    if asset is None:
        raise ValueError("Media asset not found")
    job.status = "running"
    job.attempts += 1
    job.error_message = None
    job.checkpoint = "validating_video"
    db.flush()
    metadata = inspect_media(asset.source_path, settings.CLIPPING_MAX_ASSET_BYTES)
    if not metadata.video_codec:
        raise ValueError("Visual analysis requires a video stream")
    asset.container = metadata.container
    asset.video_codec = metadata.video_codec
    asset.duration_ms = metadata.duration_ms
    asset.status = "visual_analyzing"
    job.checkpoint = "extracting_frames"
    db.flush()
    version = "frame-diff-v1"
    if not db.query(VisualSignal).filter(
        VisualSignal.asset_id == asset.id,
        VisualSignal.analysis_version == version,
    ).count():
        for signal in extract_visual_signals(asset.source_path, settings.CLIPPING_VISUAL_SAMPLE_INTERVAL_MS):
            db.add(VisualSignal(
                asset_id=asset.id,
                timestamp_ms=signal.timestamp_ms,
                frame_index=signal.frame_index,
                activity_score=signal.activity_score,
                scene_change_score=signal.scene_change_score,
                method="frame_difference",
                analysis_version=version,
            ))
        db.flush()
    asset.status = "visual_analyzed"
    job.status = "completed"
    job.checkpoint = "completed"
    db.commit()


def run_render_candidate(job: AnalysisJob, db: Session, style: str = "story") -> None:
    candidate = db.get(ClipCandidate, job.candidate_id)
    if candidate is None:
        raise ValueError("Render candidate not found")
    asset = db.get(MediaAsset, candidate.asset_id)
    if asset is None:
        raise ValueError("Render media asset not found")
    job.status = "running"
    job.attempts += 1
    job.error_message = None
    job.checkpoint = "validating_boundaries"
    db.flush()
    if candidate.start_ms < 0 or candidate.end_ms <= candidate.start_ms:
        raise ValueError("Candidate boundaries are invalid")
    if asset.duration_ms is not None and candidate.end_ms > asset.duration_ms:
        raise ValueError("Candidate end exceeds media duration")
    output_dir = Path(settings.CLIPPING_OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"candidate-{candidate.id}-vertical-{style}-v3.mp4"
    existing = db.query(RenderOutput).filter(RenderOutput.output_path == str(output_path)).first()
    if existing and existing.status == "completed" and Path(existing.output_path).is_file():
        job.status = "completed"
        job.checkpoint = "completed"
        db.commit()
        return
    job.checkpoint = "rendering"
    db.flush()
    started = time.monotonic()
    transcripts = db.query(TranscriptSegment).filter(
        TranscriptSegment.asset_id == asset.id,
        TranscriptSegment.start_ms < candidate.end_ms,
        TranscriptSegment.end_ms > candidate.start_ms,
    ).order_by(TranscriptSegment.start_ms.asc()).all()
    metadata = render_vertical_clip(
        asset.source_path,
        str(output_path),
        candidate.start_ms,
        candidate.end_ms,
        style=style,
        captions=[
            {"start_ms": max(candidate.start_ms, segment.start_ms),
             "end_ms": min(candidate.end_ms, segment.end_ms),
             "text": segment.text}
            for segment in transcripts
        ],
    )
    render_seconds = time.monotonic() - started
    output = existing or RenderOutput(
        candidate_id=candidate.id,
        source_path=asset.source_path,
        output_path=str(output_path),
        style=style,
        width=metadata["width"],
        height=metadata["height"],
        duration_ms=metadata["duration_ms"],
        audio_present=metadata["audio_present"],
        source_sha256=metadata["source_sha256"],
        settings_json=metadata["settings_json"],
        status="completed",
    )
    output.render_seconds = round(render_seconds, 4)
    output.status = "completed"
    output.error_message = None
    db.add(output)
    db.flush()
    try:
        import av
        container = av.open(str(output_path))
        with container:
            video_stream = next((stream for stream in container.streams if stream.type == "video"), None)
            if video_stream is None:
                raise ValueError("render contains no video stream")
            actual_width = video_stream.width
            actual_height = video_stream.height
            db.add(RenderQualityCheck(
                render_output_id=output.id,
                check_name="playability",
                status="passed",
                measured_value=str(output_path),
                message="H.264 MP4 opened successfully",
            ))
            db.add(RenderQualityCheck(
                render_output_id=output.id,
                check_name="dimensions",
                status="passed" if (actual_width, actual_height) == (720, 1280) else "failed",
                measured_value=f"{actual_width}x{actual_height}",
                message="Expected 720x1280 vertical output",
            ))
            db.add(RenderQualityCheck(
                render_output_id=output.id,
                check_name="file",
                status="passed" if Path(output_path).stat().st_size > 0 else "failed",
                measured_value=str(Path(output_path).stat().st_size),
                message="Rendered file is present and non-empty",
            ))
    except Exception as exc:
        db.add(RenderQualityCheck(
            render_output_id=output.id,
            check_name="playability",
            status="failed",
            message=str(exc),
        ))
    job.status = "completed"
    job.checkpoint = "completed"
    db.commit()


def run_event_detection(job: AnalysisJob, db: Session) -> None:
    asset = db.get(MediaAsset, job.asset_id)
    if asset is None:
        raise ValueError("Media asset not found")
    job.status = "running"
    job.attempts += 1
    job.error_message = None
    job.checkpoint = "loading_visual_signals"
    db.flush()
    signals = db.query(VisualSignal).filter(
        VisualSignal.asset_id == asset.id,
        VisualSignal.scene_change_score >= 0.2,
    ).order_by(VisualSignal.timestamp_ms.asc()).all()
    if not signals:
        job.status = "failed"
        job.checkpoint = "no_visual_events"
        job.error_message = "No visual-change signals met the event threshold"
        db.commit()
        return
    version = "visual-unknown-event-v1"
    if not db.query(GameplayEvent).filter(
        GameplayEvent.asset_id == asset.id,
        GameplayEvent.analysis_version == version,
    ).count():
        for signal in signals:
            db.add(GameplayEvent(
                asset_id=asset.id,
                analysis_job_id=job.id,
                start_ms=max(0, signal.timestamp_ms - 1000),
                end_ms=min(asset.duration_ms or signal.timestamp_ms + 1000, signal.timestamp_ms + 1000),
                category="unknown",
                confidence=signal.scene_change_score,
                evidence_type="visual_change",
                detection_method="frame_difference",
                analysis_version=version,
                uncertainty="Visual change detected; gameplay meaning is unconfirmed.",
                context_before_ms=1000,
                context_after_ms=1000,
            ))
        db.flush()
    job.status = "completed"
    job.checkpoint = "completed"
    db.commit()


def run_evidence_fusion(job: AnalysisJob, db: Session) -> None:
    asset = db.get(MediaAsset, job.asset_id)
    if asset is None:
        raise ValueError("Media asset not found")
    job.status = "running"
    job.attempts += 1
    job.error_message = None
    job.checkpoint = "loading_evidence_timeline"
    db.flush()
    signals = db.query(VisualSignal).filter(
        VisualSignal.asset_id == asset.id,
        VisualSignal.scene_change_score >= 0.2,
    ).order_by(VisualSignal.timestamp_ms.asc()).all()
    if not signals:
        job.status = "failed"
        job.checkpoint = "no_fusion_anchors"
        job.error_message = "No visual anchors available for fusion"
        db.commit()


    version = "fusion-v1"
    if db.query(FusedMoment).filter(
        FusedMoment.asset_id == asset.id,
        FusedMoment.analysis_version == version,
    ).count():
        job.status = "completed"
        job.checkpoint = "completed"
        db.commit()
        return
    for signal in signals:
        anchor_start = max(0, signal.timestamp_ms - 1000)
        anchor_end = min(asset.duration_ms or signal.timestamp_ms + 1000, signal.timestamp_ms + 1000)
        transcripts = db.query(TranscriptSegment).filter(
            TranscriptSegment.asset_id == asset.id,
            TranscriptSegment.start_ms < anchor_end,
            TranscriptSegment.end_ms > anchor_start,
        ).order_by(TranscriptSegment.start_ms.asc()).all()
        events = db.query(GameplayEvent).filter(
            GameplayEvent.asset_id == asset.id,
            GameplayEvent.start_ms < anchor_end,
            GameplayEvent.end_ms > anchor_start,
        ).all()
        evidence = [{"type": "visual_signal", "id": signal.id, "timestamp_ms": signal.timestamp_ms, "scene_change_score": signal.scene_change_score}]
        evidence.extend({"type": "transcript", "id": item.id, "start_ms": item.start_ms, "end_ms": item.end_ms} for item in transcripts)
        evidence.extend({"type": "event_observation", "id": item.id, "category": item.category} for item in events)
        confidence = min(1.0, 0.45 + (0.2 if transcripts else 0) + (0.1 if events else 0) + signal.scene_change_score * 0.25)
        uncertainty = "Visual change meaning is unconfirmed."
        if not transcripts:
            uncertainty += " Missing evidence: transcript."
        context_before = 1500
        context_after = 3000
        start_ms = max(0, anchor_start - context_before)
        end_ms = min(asset.duration_ms or anchor_end + context_after, anchor_end + context_after)
        explanation = "Visual scene-change anchor"
        explanation += " overlaps transcript evidence." if transcripts else " has no overlapping transcript."
        if events:
            explanation += " overlaps uncertain event observations."
        moment = FusedMoment(
            asset_id=asset.id,
            analysis_job_id=job.id,
            start_ms=start_ms,
            end_ms=end_ms,
            evidence_json=json.dumps(evidence, sort_keys=True),
            context_explanation=explanation,
            boundary_rationale="Included configurable lead-in and aftermath around the visual anchor; no fixed short clip was imposed.",
            confidence=round(confidence, 4),
            uncertainty=uncertainty,
            analysis_version=version,
        )
        db.add(moment)
        db.flush()
        db.add(ClipCandidate(
            asset_id=asset.id,
            start_ms=start_ms,
            end_ms=end_ms,
            title="Fused evidence moment",
            reason=explanation,
            confidence=round(confidence, 4),
            score=round(min(1.0, confidence + (0.05 if transcripts else 0)), 4),
            score_reasons="visual:scene-change, " + ("transcript:overlap" if transcripts else "transcript:missing"),
            fused_moment_id=moment.id,
            evidence_json=moment.evidence_json,
            context_explanation=moment.context_explanation,
            boundary_rationale=moment.boundary_rationale,
            uncertainty=moment.uncertainty,
            state="draft",
        ))
    job.status = "completed"
    job.checkpoint = "completed"
    db.commit()
