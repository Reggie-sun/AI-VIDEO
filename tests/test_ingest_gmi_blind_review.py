import hashlib
import json
import subprocess
import sys


def test_ingest_gmi_blind_review_binds_exact_artifact(tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video-bytes")
    sha = hashlib.sha256(video.read_bytes()).hexdigest()
    review = tmp_path / "review.json"
    review.write_text(json.dumps({
        "artifact_sha256": sha,
        "review_scope": "assembled",
        "verdict": "FAIL",
        "blocking_findings": ["time regression"],
        "time_ranges": ["00:20-00:33"],
        "audience_observations": ["the action repeats"],
        "context_provided": False,
    }), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "scripts/ingest_gmi_blind_review.py", str(video), str(review)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(result.stdout)["verdict"] == "FAIL"


def test_ingest_gmi_blind_review_rejects_mismatched_artifact(tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video-bytes")
    review = tmp_path / "review.json"
    review.write_text(json.dumps({
        "artifact_sha256": "0" * 64,
        "verdict": "PASS",
        "context_provided": False,
    }), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "scripts/ingest_gmi_blind_review.py", str(video), str(review)],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0


def test_ingest_rejects_missing_blind_fields(tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video-bytes")
    sha = hashlib.sha256(video.read_bytes()).hexdigest()
    review = tmp_path / "review.json"
    review.write_text(json.dumps({"artifact_sha256": sha, "verdict": "PASS"}), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "scripts/ingest_gmi_blind_review.py", str(video), str(review)],
        capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert "missing required fields" in result.stderr
