from pathlib import Path

import cv2
import numpy as np

from ai_video.production.motion_evidence import extract_motion_evidence


def _write_video(path: Path, moving: bool):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (64, 36))
    for i in range(20):
        frame = np.zeros((36, 64, 3), dtype=np.uint8)
        x = i * 2 if moving else 10
        frame[10:20, max(0, x):max(1, min(64, x + 8))] = (255, 255, 255)
        writer.write(frame)
    writer.release()


def test_motion_evidence_passes_for_moving_video(tmp_path):
    path = tmp_path / "moving.mp4"
    _write_video(path, True)
    report = extract_motion_evidence(path)
    assert report.evidence.verdict == "PASS"
    assert report.evidence.source_kind == "dynamic_media"


def test_motion_evidence_fails_for_static_video(tmp_path):
    path = tmp_path / "static.mp4"
    _write_video(path, False)
    report = extract_motion_evidence(path)
    assert report.evidence.verdict == "FAIL"
    assert report.evidence.blocking_findings
