from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest

from scripts.draft_preview_assemble import (
    PROVENANCE_SCHEMA,
    SPEC_SCHEMA,
    UNACTIVATED_STATUS,
    assemble_draft_preview,
    render_diegetic_overlay,
    validate_spec,
)


def _make_clip(path: Path, *, color: str, freq: int, duration_s: float = 1.5) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:s=320x568:d={duration_s}:r=24",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:duration={duration_s}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(path),
        ],
        check=True,
    )


def test_validate_spec_rejects_bad_inputs(tmp_path: Path) -> None:
    clip = tmp_path / "a.mp4"
    clip.write_bytes(b"placeholder")
    with pytest.raises(ValueError, match="schema_version"):
        validate_spec({"schema_version": "bad", "clips": []})
    with pytest.raises(ValueError, match="non-empty list"):
        validate_spec({"schema_version": SPEC_SCHEMA, "clips": []})
    with pytest.raises(ValueError, match="edge_fade_s"):
        validate_spec({"schema_version": SPEC_SCHEMA, "edge_fade_s": -0.1, "clips": [{"shot_id": "s1", "path": str(clip)}]})
    with pytest.raises(FileNotFoundError):
        validate_spec({"schema_version": SPEC_SCHEMA, "clips": [{"shot_id": "s1", "path": str(tmp_path / "missing.mp4")}]})
    with pytest.raises(ValueError, match="outside"):
        validate_spec({
            "schema_version": SPEC_SCHEMA,
            "width": 320,
            "height": 568,
            "clips": [{
                "shot_id": "s1",
                "path": str(clip),
                "diegetic_overlays": [{
                    "start_s": 0.0,
                    "end_s": 1.0,
                    "box": [200, 100, 200, 80],
                    "main_text": "终点站",
                    "color_rgb": [255, 110, 95],
                }],
            }],
        })


def test_render_diegetic_overlay_stays_within_bounds_and_draws_visible_pixels() -> None:
    overlay = {
        "box": (40, 120, 240, 96),
        "header_text": "下一站",
        "main_text": "终点站",
        "color_rgb": (255, 110, 95),
        "header_color_rgb": (155, 232, 255),
        "font_size": 30,
        "header_font_size": 14,
        "glow_radius": 4.0,
        "scanlines": True,
        "glass_sheen": True,
    }
    img = render_diegetic_overlay(overlay, width=320, height=568)
    assert img.size == (320, 568)
    assert img.mode == "RGBA"
    alpha_box = img.getchannel("A").getbbox()
    assert alpha_box is not None
    assert alpha_box[0] >= 40 and alpha_box[1] >= 120
    assert alpha_box[2] <= 280 and alpha_box[3] <= 216
    assert img.getpixel((5, 5))[3] == 0


def test_assemble_draft_preview_end_to_end_duration_and_provenance(tmp_path: Path) -> None:
    c1 = tmp_path / "s1.mp4"
    c2 = tmp_path / "s2.mp4"
    _make_clip(c1, color="0x112233", freq=330, duration_s=1.5)
    _make_clip(c2, color="0x223344", freq=440, duration_s=1.5)
    spec_path = tmp_path / "spec.json"
    out_mp4 = tmp_path / "preview.mp4"
    prov_path = tmp_path / "prov.json"
    spec = {
        "schema_version": SPEC_SCHEMA,
        "width": 320,
        "height": 568,
        "fps": 24,
        "audio_sample_rate": 44100,
        "bridge_tail_s": 0.25,
        "edge_fade_s": 0.04,
        "clips": [
            {"shot_id": "S1", "path": str(c1)},
            {
                "shot_id": "S2",
                "path": str(c2),
                "diegetic_overlays": [
                    {
                        "start_s": 0.0,
                        "end_s": 0.6,
                        "box": [40, 120, 240, 96],
                        "header_text": "下一站",
                        "main_text": "临江路",
                        "color_rgb": [165, 240, 255],
                        "flicker_windows": [[0.45, 0.52]],
                    },
                    {
                        "start_s": 0.65,
                        "end_s": 1.5,
                        "box": [40, 120, 240, 96],
                        "header_text": "下一站",
                        "main_text": "终点站",
                        "color_rgb": [255, 110, 95],
                    },
                ],
            },
        ],
    }
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")

    prov = assemble_draft_preview(spec_path, out_mp4, prov_path)

    assert out_mp4.is_file() and out_mp4.stat().st_size > 0
    assert prov_path.is_file()
    assert prov["schema_version"] == PROVENANCE_SCHEMA
    assert prov["status"] == UNACTIVATED_STATUS
    assert prov["cut_times_s"] == [pytest.approx(1.5, abs=0.05)]
    assert prov["output_duration_seconds"] == pytest.approx(3.0, abs=0.08)
    assert len(prov["output_sha256"]) == 64
    assert len(prov["sources"]) == 2
