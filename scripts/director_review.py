"""Read one local shot alongside its direction and hash-bound observations.

This diagnostic owns no playback timeline, submission or quality verdict.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field, ValidationError

from ai_video.errors import AiVideoError
from ai_video.production.director_camera_review import review_camera
from ai_video.production.director_timing_review import review_timing
from scripts.director_preflight import inspect_draft, _unique


class _Evidence(BaseModel, extra="forbid", strict=True):
    occurrence_id: str = Field(min_length=1)
    draft_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    media_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    timing: dict | None = None
    camera: dict | None = None
    measure_audio: bool = False
    kind: Literal["director-review/1"]


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _local_media(path, *, peaks):
    # Force the local MOV demuxer. No playlists, external tracks or URL inputs.
    source = [
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-f",
        "mov",
        "-enable_drefs",
        "0",
        "-i",
        str(path.resolve(strict=True)),
    ]
    fields = ["-show_entries", "stream=codec_type,duration,start_time", "-of", "json"]
    metadata = subprocess.check_output(
        ["ffprobe", *source, *fields], stderr=subprocess.DEVNULL, timeout=30
    )
    streams = json.loads(metadata)["streams"]
    video = [s for s in streams if s["codec_type"] == "video"]
    sound = [s for s in streams if s["codec_type"] == "audio"]
    if len(video) != 1:
        raise ValueError("expected a single video stream")
    duration = float(video[0]["duration"])
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("unknown duration")
    if not peaks:
        return duration, bool(sound), None
    if len(sound) != 1 or duration > 120:
        raise ValueError("audio measurement requires one track and a short shot")
    offset = float(sound[0]["start_time"]) - float(video[0]["start_time"])
    if not math.isfinite(offset):
        raise ValueError("unknown source offset")
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            *source,
            "-map",
            "0:a:0",
            "-t",
            str(duration),
            "-ac",
            "1",
            "-ar",
            "24000",
            "-f",
            "f32le",
            "pipe:1",
        ],
        stderr=subprocess.DEVNULL,
        timeout=60,
    )
    return (
        duration,
        True,
        [round(t + offset, 6) for t in _transients(raw) if 0 <= t + offset <= duration],
    )


def _transients(raw):
    """Candidate attacks only. 10 ms steps, flanking contrast and peak suppression."""
    samples = np.frombuffer(raw, dtype="<f4")
    if len(samples) < 720 or not np.isfinite(samples).all():
        raise ValueError("missing usable audio samples")
    diff = np.diff(samples.astype(np.float64))
    blocks = diff[: len(diff) // 240 * 240].reshape(-1, 240)
    levels = 10 * np.log10(np.mean(blocks * blocks, axis=1) + 1e-12)
    maxima = (
        np.flatnonzero(
            (levels[1:-1] > levels[:-2])
            & (levels[1:-1] >= levels[2:])
            & (levels[1:-1] >= -40)
        )
        + 1
    )
    selected = []
    for i in sorted(maxima.tolist(), key=levels.__getitem__, reverse=True):
        # Limit the baseline to the attack's neighbourhood.
        low = max(min(levels[max(0, i - 15) : i]), min(levels[i + 1 : i + 16]))
        if levels[i] - low >= 8 and all(abs(i - j) >= 8 for j in selected):
            selected.append(i)
    return [i / 100 for i in sorted(selected)]


def _timing(data, duration, has_audio, peaks):
    if peaks is not None:
        audio = data.get("audio")
        if not isinstance(audio, dict) or not audio:
            raise ValueError("identify the sound event to measure")
        for event in audio.values():
            if (
                not isinstance(event, dict)
                or "window_s" not in event
                or "transients_s" in event
            ):
                raise ValueError(
                    "automatic observations need an unpopulated sound window"
                )
            event["transients_s"] = peaks
    result = review_timing(data)
    stamps = list(data.get("events", {}).values())
    for item in data.get("audio", {}).values():
        if not has_audio and any(
            item.get(k) is not None for k in ("heard_s", "transients_s")
        ):
            raise ValueError("no audio stream for observations")
        stamps.extend(
            item.get(k) or () for k in ("window_s", "transients_s", "heard_s")
        )
    if any(t > duration for series in stamps for t in series):
        raise ValueError("observation outside the source shot")
    return result


def _camera(data, shot, duration):
    camera = shot["camera"]
    samples = camera["samples"]
    geometry = (
        samples[0].get("sampled_motion")
        if isinstance(samples, list) and len(samples) == 1
        else None
    )
    # Movement and lens scope must come from the same shot, never an override.
    scope = dict(
        movement_kind=(camera["movement"] or {}).get("movement_kind"),
        relation_kind=(camera["relation"] or {}).get("relation_kind"),
        orientation_lock=camera["endpoint"]["orientation_lock"],
        fixed_focal_length=bool(
            isinstance(geometry, dict)
            and geometry.get("translation")
            and geometry.get("lens_change") is False
            and geometry.get("rotation") is False
        ),
    )
    if set(scope).intersection(data):
        raise ValueError("camera intent must come from the shot")
    result = review_camera({**scope, **data})
    if any(row["t"] > duration for row in data["traces"]):
        raise ValueError("camera sample outside the source shot")
    return {**result, "scope": scope}


def inspect_shot(draft: Path, media: Path, evidence: Path):
    raw = evidence.read_bytes()
    obs = _Evidence.model_validate(json.loads(raw, object_pairs_hook=_unique))
    if obs.timing is None and (obs.camera is None or obs.measure_audio):
        raise ValueError("missing measurements or timing plan")
    source = draft.read_bytes()
    if (
        hashlib.sha256(source).hexdigest() != obs.draft_sha256
        or _digest(media) != obs.media_sha256
    ):
        raise ValueError("source identity mismatch")
    rehearsal = inspect_draft(json.loads(source, object_pairs_hook=_unique))
    shot = rehearsal["shots"][obs.occurrence_id]
    duration, sound, peaks = _local_media(media, peaks=obs.measure_audio)
    findings = []
    issues = rehearsal["design_gaps"]
    report = dict(
        scope="offline_observation_review",
        can_submit=False,
        actual_quality="NOT_EVALUATED",
        occurrence_id=obs.occurrence_id,
        media_sha256=obs.media_sha256,
        draft_sha256=obs.draft_sha256,
        observation_sha256=hashlib.sha256(raw).hexdigest(),
        video_seconds=duration,
        audio_stream=sound,
        design_gaps=issues,
    )
    if obs.timing is not None:
        timing = _timing(obs.timing, duration, sound, peaks)
        report["timing"] = timing
        report["measured_transients_s"] = peaks
        findings.extend(timing["findings"])
    if obs.camera is not None:
        camera = _camera(obs.camera, shot, duration)
        report["camera"] = camera
        findings.extend(camera["findings"])
        if camera["status"] != "OBSERVED":
            findings.append(
                {"code": "CAMERA_" + camera["status"], "reason": camera["reason"]}
            )
    if _digest(media) != obs.media_sha256:
        raise ValueError("source changed while inspecting")
    return {**report, "findings": findings}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("draft", "media", "evidence"):
        parser.add_argument(name, type=Path)
    try:
        report = inspect_shot(**vars(parser.parse_args(argv)))
        text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        OverflowError,
        subprocess.SubprocessError,
        AiVideoError,
    ) as error:
        message = {"can_submit": False, "error": type(error).__name__}
        if isinstance(error, ValidationError):
            message["fields"] = [item["loc"] for item in error.errors()]
        elif type(error) is ValueError:
            message["reason"] = str(error)
        print(json.dumps(message, ensure_ascii=False), file=sys.stderr)
        return 2
    print(text)
    return int(bool(report["findings"] or report["design_gaps"]))


if __name__ == "__main__":
    raise SystemExit(main())
