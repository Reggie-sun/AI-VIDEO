"""Development-only draft preview assembler with diegetic LED overlays and audio bridges.

Produces an explicitly unactivated preview MP4 plus immutable SHA-256 provenance JSON.
Never mutates source MP4s, never replaces HyperFrames/ResolvedTimeline Production renders,
and must never be imported by ``src/ai_video/**``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile
from typing import Any, Mapping, Sequence

from PIL import Image, ImageDraw, ImageFilter, ImageFont


SPEC_SCHEMA = "draft-preview-spec/1"
PROVENANCE_SCHEMA = "draft-preview-assembly/1"
UNACTIVATED_STATUS = "UNACTIVATED_DRAFT_PREVIEW_NOT_HYPERFRAMES_MASTER"
DEFAULT_FONT_CANDIDATES = (
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _probe_media(path: Path) -> dict[str, Any]:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(proc.stdout)
    streams = info.get("streams") or []
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    duration = float((info.get("format") or {}).get("duration") or 0.0)
    if duration <= 0 or not math.isfinite(duration):
        raise ValueError(f"invalid media duration for {path}: {duration}")
    return {"duration": duration, "has_audio": has_audio, "raw": info}


def _find_font(font_path: str | None) -> tuple[str, int]:
    candidates = (font_path,) if font_path else DEFAULT_FONT_CANDIDATES
    for candidate in candidates:
        if not candidate or not Path(candidate).is_file():
            continue
        for idx in range(6):
            try:
                font = ImageFont.truetype(candidate, 24, index=idx)
                name = str(font.getname())
                if "SC" in name or idx == 0:
                    if "SC" in name:
                        return candidate, idx
            except Exception:
                break
        return candidate, 0
    raise FileNotFoundError(f"no usable CJK font found in {candidates}")


def _validate_rgb(value: Any, label: str) -> tuple[int, int, int]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)) or len(value) != 3:
        raise ValueError(f"{label} must be an [R, G, B] triple")
    out = []
    for ch in value:
        if isinstance(ch, bool) or not isinstance(ch, int) or not (0 <= ch <= 255):
            raise ValueError(f"{label} channels must be integers in 0..255")
        out.append(ch)
    return out[0], out[1], out[2]


def validate_spec(spec: Mapping[str, Any]) -> dict[str, Any]:
    if spec.get("schema_version") != SPEC_SCHEMA:
        raise ValueError(f"schema_version must be {SPEC_SCHEMA!r}")
    width = int(spec.get("width", 480))
    height = int(spec.get("height", 854))
    fps = int(spec.get("fps", 24))
    sample_rate = int(spec.get("audio_sample_rate", 44100))
    bridge_tail_s = float(spec.get("bridge_tail_s", 0.35))
    edge_fade_s = float(spec.get("edge_fade_s", 0.04))
    if width <= 0 or height <= 0 or fps <= 0 or sample_rate <= 0:
        raise ValueError("width, height, fps, and audio_sample_rate must be positive")
    if not (0.0 <= bridge_tail_s <= 1.0):
        raise ValueError("bridge_tail_s must be within [0.0, 1.0]")
    if not (0.0 <= edge_fade_s <= 0.25):
        raise ValueError("edge_fade_s must be within [0.0, 0.25]")
    raw_clips = spec.get("clips")
    if not isinstance(raw_clips, list) or not raw_clips:
        raise ValueError("clips must be a non-empty list")

    clips: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, raw in enumerate(raw_clips):
        if not isinstance(raw, Mapping):
            raise ValueError(f"clips[{idx}] must be an object")
        shot_id = str(raw.get("shot_id") or "").strip()
        if not shot_id or shot_id in seen_ids:
            raise ValueError(f"clips[{idx}].shot_id must be non-empty and unique")
        seen_ids.add(shot_id)
        clip_path = Path(str(raw.get("path") or ""))
        if not clip_path.is_file():
            raise FileNotFoundError(f"clips[{idx}].path does not exist: {clip_path}")
        trim_start_s = float(raw.get("trim_start_s", 0.0))
        trim_duration_raw = raw.get("trim_duration_s")
        trim_duration_s = None if trim_duration_raw is None else float(trim_duration_raw)
        if trim_start_s < 0 or (trim_duration_s is not None and trim_duration_s <= 0):
            raise ValueError(f"clips[{idx}] has invalid trim values")

        overlays: list[dict[str, Any]] = []
        for oidx, raw_ov in enumerate(raw.get("diegetic_overlays") or []):
            if not isinstance(raw_ov, Mapping):
                raise ValueError(f"clips[{idx}].diegetic_overlays[{oidx}] must be an object")
            start_s = float(raw_ov.get("start_s", -1))
            end_s = float(raw_ov.get("end_s", -1))
            if start_s < 0 or end_s <= start_s:
                raise ValueError(f"overlay {oidx} requires 0 <= start_s < end_s")
            box = raw_ov.get("box")
            if not isinstance(box, list) or len(box) != 4 or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in box):
                raise ValueError(f"overlay {oidx} box must be [x, y, w, h]")
            bx, by, bw, bh = (int(box[0]), int(box[1]), int(box[2]), int(box[3]))
            if bw <= 0 or bh <= 0 or bx < 0 or by < 0 or bx + bw > width or by + bh > height:
                raise ValueError(f"overlay {oidx} box {box} falls outside {width}x{height}")
            main_text = str(raw_ov.get("main_text") or "").strip()
            if not main_text:
                raise ValueError(f"overlay {oidx} main_text must be non-empty")
            flickers: list[tuple[float, float]] = []
            for fw in raw_ov.get("flicker_windows") or []:
                if not isinstance(fw, list) or len(fw) != 2 or float(fw[1]) <= float(fw[0]):
                    raise ValueError(f"overlay {oidx} invalid flicker_window: {fw}")
                flickers.append((float(fw[0]), float(fw[1])))
            overlays.append(
                {
                    "start_s": start_s,
                    "end_s": end_s,
                    "box": (bx, by, bw, bh),
                    "header_text": str(raw_ov.get("header_text") or "").strip(),
                    "main_text": main_text,
                    "color_rgb": _validate_rgb(raw_ov.get("color_rgb"), f"overlay {oidx}.color_rgb"),
                    "header_color_rgb": _validate_rgb(
                        raw_ov.get("header_color_rgb", [155, 232, 255]),
                        f"overlay {oidx}.header_color_rgb",
                    ),
                    "font_size": int(raw_ov.get("font_size", max(14, int(bh * 0.44)))),
                    "header_font_size": int(raw_ov.get("header_font_size", max(10, int(bh * 0.18)))),
                    "glow_radius": float(raw_ov.get("glow_radius", 5.0)),
                    "scanlines": bool(raw_ov.get("scanlines", True)),
                    "glass_sheen": bool(raw_ov.get("glass_sheen", True)),
                    "flicker_windows": flickers,
                }
            )
        clips.append(
            {
                "shot_id": shot_id,
                "path": clip_path,
                "trim_start_s": trim_start_s,
                "trim_duration_s": trim_duration_s,
                "diegetic_overlays": overlays,
            }
        )
    return {
        "schema_version": SPEC_SCHEMA,
        "width": width,
        "height": height,
        "fps": fps,
        "audio_sample_rate": sample_rate,
        "bridge_tail_s": bridge_tail_s,
        "edge_fade_s": edge_fade_s,
        "font_path": spec.get("font_path"),
        "clips": clips,
    }


def render_diegetic_overlay(
    overlay: Mapping[str, Any],
    *,
    width: int,
    height: int,
    font_path: str | None = None,
) -> Image.Image:
    """Render a transparent RGBA diegetic LED display overlay with glow, scanlines, and sheen."""
    fpath, fidx = _find_font(font_path)
    bx, by, bw, bh = overlay["box"]
    color = overlay["color_rgb"]
    hcolor = overlay["header_color_rgb"]
    f_main = ImageFont.truetype(fpath, overlay["font_size"], index=fidx)
    f_head = ImageFont.truetype(fpath, overlay["header_font_size"], index=fidx)

    # Draw text onto an isolated layer so blur halo, scanlines, and glass sheen stay scoped to box.
    text_layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    td = ImageDraw.Draw(text_layer)
    header = overlay["header_text"]
    main_text = overlay["main_text"]
    if header:
        hb = td.textbbox((0, 0), header, font=f_head)
        hw, hh = hb[2] - hb[0], hb[3] - hb[1]
        mb = td.textbbox((0, 0), main_text, font=f_main)
        mw, mh = mb[2] - mb[0], mb[3] - mb[1]
        gap = max(3, int(bh * 0.06))
        y0 = max(2, (bh - (hh + gap + mh)) // 2)
        td.text(((bw - hw) // 2 - hb[0], y0 - hb[1]), header, font=f_head, fill=(*hcolor, 215))
        td.text(((bw - mw) // 2 - mb[0], y0 + hh + gap - mb[1]), main_text, font=f_main, fill=(*color, 248))
    else:
        mb = td.textbbox((0, 0), main_text, font=f_main)
        mw, mh = mb[2] - mb[0], mb[3] - mb[1]
        td.text(((bw - mw) // 2 - mb[0], (bh - mh) // 2 - mb[1]), main_text, font=f_main, fill=(*color, 248))

    glow = text_layer.filter(ImageFilter.GaussianBlur(radius=max(0.5, overlay["glow_radius"])))
    panel = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    panel = Image.alpha_composite(panel, glow)
    panel = Image.alpha_composite(panel, glow)
    panel = Image.alpha_composite(panel, text_layer)

    if overlay["scanlines"]:
        # Darken every 3rd row slightly only where text/glow alpha exists (subtle LED matrix feel).
        px = panel.load()
        for y in range(0, bh, 3):
            for x in range(bw):
                r, g, b, a = px[x, y]
                if a > 0:
                    px[x, y] = (int(r * 0.80), int(g * 0.80), int(b * 0.80), int(a * 0.86))

    if overlay["glass_sheen"]:
        sheen = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sheen)
        sd.polygon([(int(bw * 0.08), 0), (int(bw * 0.34), 0), (int(bw * 0.14), bh), (0, bh)], fill=(255, 255, 255, 18))
        sd.polygon([(int(bw * 0.42), 0), (int(bw * 0.50), 0), (int(bw * 0.30), bh), (int(bw * 0.22), bh)], fill=(255, 255, 255, 10))
        panel = Image.alpha_composite(panel, sheen)

    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    canvas.alpha_composite(panel, (bx, by))
    return canvas


def _overlay_enable_expr(ov: Mapping[str, Any]) -> str:
    base = f"between(t,{ov['start_s']:.3f},{ov['end_s']:.3f})"
    for t0, t1 in ov["flicker_windows"]:
        base = f"{base}*not(between(t,{t0:.3f},{t1:.3f}))"
    return base


def _run_ffmpeg(args: list[str]) -> None:
    proc = subprocess.run(["ffmpeg", "-y", "-v", "error", *args], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr.strip()}")


def assemble_draft_preview(
    spec_path: Path,
    output_path: Path,
    provenance_path: Path,
) -> dict[str, Any]:
    raw_spec = json.loads(spec_path.read_text(encoding="utf-8"))
    cfg = validate_spec(raw_spec)
    w, h, fps, sr = cfg["width"], cfg["height"], cfg["fps"], cfg["audio_sample_rate"]
    bridge_tail_s, edge_fade_s = cfg["bridge_tail_s"], cfg["edge_fade_s"]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    provenance_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="draft_preview_") as tmpdir:
        tmp = Path(tmpdir)
        norm_clips: list[Path] = []
        source_records: list[dict[str, Any]] = []
        cut_times_s: list[float] = []
        cursor_s = 0.0

        for i, clip in enumerate(cfg["clips"]):
            probe = _probe_media(clip["path"])
            if not probe["has_audio"]:
                raise ValueError(f"clip {clip['shot_id']} has no audio stream: {clip['path']}")
            max_dur = probe["duration"] - clip["trim_start_s"]
            dur = max_dur if clip["trim_duration_s"] is None else min(max_dur, clip["trim_duration_s"])
            if dur <= 0.1:
                raise ValueError(f"clip {clip['shot_id']} effective duration too short: {dur}")

            norm_out = tmp / f"clip_{i:02d}.mp4"
            ff_inputs = ["-ss", f"{clip['trim_start_s']:.3f}", "-i", str(clip["path"])]
            vchain = [f"[0:v]fps={fps},scale={w}:{h},setsar=1,format=yuv420p[v0]"]
            last_v = "v0"
            for oi, ov in enumerate(clip["diegetic_overlays"]):
                ov_png = tmp / f"ov_{i:02d}_{oi:02d}.png"
                render_diegetic_overlay(ov, width=w, height=h, font_path=cfg["font_path"]).save(ov_png)
                ff_inputs.extend(["-loop", "1", "-t", f"{dur:.3f}", "-i", str(ov_png)])
                next_v = f"v{oi + 1}"
                enable = _overlay_enable_expr(ov)
                vchain.append(f"[{last_v}][{oi + 1}:v]overlay=0:0:enable='{enable}'[{next_v}]")
                last_v = next_v

            ef = min(edge_fade_s, dur * 0.25)
            achain = f"[0:a]aresample={sr},aformat=sample_fmts=fltp:channel_layouts=stereo"
            if ef > 0:
                achain += f",afade=t=in:st=0:d={ef:.3f},afade=t=out:st={max(0.0, dur - ef):.3f}:d={ef:.3f}"
            achain += "[aout]"
            _run_ffmpeg([
                *ff_inputs, "-filter_complex", ";".join([*vchain, achain]),
                "-map", f"[{last_v}]", "-map", "[aout]", "-t", f"{dur:.3f}",
                "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", str(sr), "-ac", "2", str(norm_out),
            ])
            norm_clips.append(norm_out)
            if i > 0:
                cut_times_s.append(round(cursor_s, 3))
            source_records.append(
                {
                    "shot_id": clip["shot_id"],
                    "path": str(clip["path"]),
                    "sha256": _sha256_file(clip["path"]),
                    "start_s": round(cursor_s, 3),
                    "duration_s": round(dur, 3),
                    "overlay_count": len(clip["diegetic_overlays"]),
                }
            )
            cursor_s += dur

        concat_mp4 = tmp / "concat.mp4"
        in_args: list[str] = []
        v_refs, concat_parts = [], []
        for idx, nc in enumerate(norm_clips):
            in_args.extend(["-i", str(nc)])
            concat_parts.append(f"[{idx}:v][{idx}:a]")
            v_refs.append(nc)
        _run_ffmpeg([
            *in_args, "-filter_complex", f"{''.join(concat_parts)}concat=n={len(norm_clips)}:v=1:a=1[v][a]",
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", str(sr), "-ac", "2", str(concat_mp4),
        ])

        if bridge_tail_s > 0 and len(norm_clips) >= 2:
            mix_inputs = ["-i", str(concat_mp4)]
            mix_filters: list[str] = []
            mix_labels = ["[0:a]"]
            for bi, cut_s in enumerate(cut_times_s):
                tail_wav = tmp / f"bridge_{bi:02d}.wav"
                tail_d = min(bridge_tail_s, source_records[bi]["duration_s"] * 0.4)
                ss = max(0.0, source_records[bi]["duration_s"] - tail_d)
                _run_ffmpeg([
                    "-ss", f"{ss:.3f}", "-i", str(norm_clips[bi]), "-t", f"{tail_d:.3f}", "-vn",
                    "-af", f"aresample={sr},aformat=sample_fmts=fltp:channel_layouts=stereo,afade=t=out:st=0:d={tail_d:.3f},volume=0.82",
                    str(tail_wav),
                ])
                delay_ms = int(round(cut_s * 1000))
                mix_inputs.extend(["-i", str(tail_wav)])
                lbl = f"b{bi}"
                mix_filters.append(f"[{bi + 1}:a]adelay={delay_ms}|{delay_ms}[{lbl}]")
                mix_labels.append(f"[{lbl}]")
            mix_filters.append(
                f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0,volume={len(mix_labels)}[aout]"
            )
            _run_ffmpeg([
                *mix_inputs, "-filter_complex", ";".join(mix_filters),
                "-map", "0:v", "-map", "[aout]", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k", "-ar", str(sr), "-ac", "2", "-movflags", "+faststart", str(output_path),
            ])
        else:
            _run_ffmpeg(["-i", str(concat_mp4), "-c", "copy", "-movflags", "+faststart", str(output_path)])

    out_probe = _probe_media(output_path)
    provenance = {
        "schema_version": PROVENANCE_SCHEMA,
        "status": UNACTIVATED_STATUS,
        "spec_path": str(spec_path),
        "spec_sha256": _sha256_file(spec_path),
        "output_path": str(output_path),
        "output_sha256": _sha256_file(output_path),
        "output_duration_seconds": round(out_probe["duration"], 3),
        "resolution": f"{w}x{h}",
        "fps": fps,
        "audio_bridge": {"bridge_tail_s": bridge_tail_s, "edge_fade_s": edge_fade_s},
        "cut_times_s": cut_times_s,
        "sources": source_records,
    }
    provenance_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return provenance


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--provenance", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = assemble_draft_preview(args.spec, args.output, args.provenance)
    except Exception as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps({"status": "ok", "output": result["output_path"], "duration_s": result["output_duration_seconds"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
