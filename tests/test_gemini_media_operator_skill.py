from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents/skills/gemini-media-operator/SKILL.md"
WRAPPER = ROOT / ".agents/skills/gemini-media-operator/scripts/run_operator.py"


def test_gemini_media_operator_is_execution_capable_but_canonical_state_bounded():
    text = SKILL.read_text(encoding="utf-8")
    assert "execution-capable operator skill" in text
    assert "one-use permit" in text
    assert "may not" in text
    assert "Manifest/Registry" in text
    assert "Jimeng" in text
    assert "1.0x HUMAN" in text


def test_operator_wrapper_exposes_audio_and_video_modes_without_credentials_in_help():
    result = subprocess.run(
        [sys.executable, str(WRAPPER), "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--mode" in result.stdout
    assert "audio" in result.stdout
    assert "video" in result.stdout
    assert "API_KEY" not in result.stdout
