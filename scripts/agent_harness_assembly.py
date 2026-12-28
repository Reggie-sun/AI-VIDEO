"""Read-only assembly evidence entry; the existing junction Gate owns verdicts.

No decoder, generation, timeline derivation or Product state mutation. This
checks an existing renderer's exact output binding and explicit observations;
it cannot establish whether a declared human playback actually happened.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Literal

from pydantic import Field

from ai_video.production.artifact_contracts import StrictModel
from ai_video.production.deterministic_pipeline import (
    DeterministicPipelineInput,
    build_deterministic_pipeline_plan,
)
from ai_video.production.junction_review import (
    JunctionFinding, derive_junction_inventory, evaluate_junction_review,
    junction_inventory_sha256, validate_timeline_and_report,
    junction_source_selection,
)
from ai_video.production.models import EvidenceStrength


class AssemblyReviewAnswers(StrictModel):
    schema_version: Literal["assembly-review/1", "assembly-review/2"] = "assembly-review/2"
    authority: Literal["development_only"] = "development_only"
    video_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    timeline_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    render_report_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    inventory_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evaluator_name: str = Field(min_length=1)
    strength: EvidenceStrength
    junction_findings: tuple[JunctionFinding, ...] = ()


def _hash(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _video_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _current(*, video: Path, timeline: Path, render_report: Path):
    video = video.resolve(strict=True)
    video_sha = _video_hash(video)
    timeline_bytes, report_bytes = timeline.read_bytes(), render_report.read_bytes()
    resolved, _ = validate_timeline_and_report(timeline_bytes, report_bytes,
        video_path=video, video_sha256=video_sha, video_size_bytes=video.stat().st_size)
    cuts = derive_junction_inventory(resolved)
    identity = dict(video_sha256=video_sha, timeline_sha256=_hash(timeline_bytes),
        render_report_sha256=_hash(report_bytes), inventory_sha256=junction_inventory_sha256(cuts))
    return identity, cuts, resolved


def prepare_assembly(*, video: Path, timeline: Path, render_report: Path) -> dict:
    identity, cuts, _ = _current(video=video, timeline=timeline, render_report=render_report)
    action_instructions = {
        "repetition": "检查前后完整动作是否重复；对有意复现记录叙事理由。",
        "state_continuity": "检查动作阶段、人物视线、持物与接触支撑是否合理衔接。",
        "pacing": "检查动作速度、重复停顿、响应时机及切镜节奏。",
    }
    editing_instructions = {
        "action_match": "核对实际出入动作阶段、方向、速度和重复；Match Cut 须有可见对应。",
        "axis_eyeline_space": "对照场景地理、机位工作侧、视线对象及过轴重定位，不能只看脸朝向。",
        "scale_reaction": "景别改变是否给出所需信息，反应是否可读，是否近似机位跳切。",
        "rhythm_reveal": "原速检查完整事件、情绪停顿、悬念及揭示时机，是否实现切镜理由。",
        "sound_bridge": "实际聆听原句、呼吸和环境声；J/L 声桥的来源及方向须与意图一致。",
    }
    findings = tuple(JunctionFinding(
        junction_id=cut.junction_id, inventory_sha256=identity["inventory_sha256"],
        edit_decision=None, edit_reason="待审看后决定修剪或说明保留理由",
        visual_verdict="not_evaluated", visual_observation="待正常速度观看前后完整行动与反应",
        audio_verdict="not_evaluated", audio_observation="待实际聆听接点是否重复、截断或跳变",
        audio_basis="not_listened", action_review={key: dict(verdict="not_evaluated", observation=value)
            for key, value in action_instructions.items()}, source_selection=junction_source_selection(cut),
        editing_review={key: dict(verdict="not_evaluated", observation=value)
            for key, value in editing_instructions.items()}) for cut in cuts)
    return AssemblyReviewAnswers(**identity, evaluator_name="pending",
        strength=EvidenceStrength.EXPLICIT_EVALUATOR, junction_findings=findings).model_dump(mode="json")


def _ordered_timeline_spans(resolved, cuts):
    """Return exact sequential visual spans for one non-composited cut chain."""
    if not cuts:
        return [resolved.visual_spans[0]] if len(resolved.visual_spans) == 1 else None
    spans = []
    for index, cut in enumerate(cuts):
        selection = junction_source_selection(cut)
        if selection is None:
            return None
        if index == 0:
            spans.append(selection.outgoing)
        elif selection.outgoing != spans[-1]:
            return None
        spans.append(selection.incoming)
    return spans


def _check_deterministic_plan(plan_path: Path, resolved, cuts) -> tuple[str, str, list[str]]:
    """Validate spatial compatibility and exact timeline bindings of a deterministic plan."""
    plan_bytes = plan_path.read_bytes()
    plan_sha = _hash(plan_bytes)
    try:
        plan_input = DeterministicPipelineInput.model_validate_json(plan_bytes)
        strict_plan = plan_input.model_copy(update={"require_spatial_continuity": True})
        build_deterministic_pipeline_plan(strict_plan)
    except ValueError as exc:
        text = str(exc)
        if "NOT_EVALUATED" in text:
            return plan_sha, "not_evaluated", [f"deterministic_plan_not_evaluated:{text}"]
        return plan_sha, "fail", [f"deterministic_plan_incompatible:{text}"]
    gaps: list[str] = []
    if plan_input.target_duration_frames != resolved.total_frames:
        gaps.append(
            f"deterministic_plan_total_frames_mismatch:expected_{resolved.total_frames}_got_{plan_input.target_duration_frames}"
        )
    spans = _ordered_timeline_spans(resolved, cuts)
    if spans is None:
        gaps.append("deterministic_plan_timeline_spans_ambiguous")
        return plan_sha, "fail", gaps
    if len(plan_input.segments) != len(spans):
        gaps.append(
            f"deterministic_plan_segment_count_mismatch:expected_{len(spans)}_got_{len(plan_input.segments)}"
        )
        return plan_sha, "fail", gaps
    for seg, span in zip(plan_input.segments, spans, strict=True):
        if seg.source_sha256 != span.asset_sha256:
            gaps.append(f"deterministic_plan_source_sha_mismatch:{seg.segment_id}")
        if seg.start_frame != span.trim_start_frame:
            gaps.append(f"deterministic_plan_start_frame_mismatch:{seg.segment_id}")
        expected_dur = span.trim_duration_frames or span.duration_frames
        if (seg.end_frame - seg.start_frame) != expected_dur:
            gaps.append(f"deterministic_plan_duration_mismatch:{seg.segment_id}")
    return plan_sha, ("fail" if gaps else "pass"), gaps


def verify_assembly(*, video: Path, timeline: Path, render_report: Path,
                    answers: Path | None = None,
                    deterministic_plan: Path | None = None,
                    require_spatial_plan: bool = False) -> dict:
    paths = dict(video=video, timeline=timeline, render_report=render_report)
    identity, cuts, resolved = _current(**paths)
    if answers is None:
        strength, findings = EvidenceStrength.EXPLICIT_EVALUATOR, ()
        answers_sha, evaluator = None, None
    else:
        answer_bytes = answers.read_bytes()
        answers_sha = _hash(answer_bytes)
        review = AssemblyReviewAnswers.model_validate_json(answer_bytes)
        if any(getattr(review, key) != value for key, value in identity.items()):
            raise ValueError("Assembly observations do not bind the current exact output")
        strength, findings = review.strength, review.junction_findings
        evaluator = review.evaluator_name
    result = evaluate_junction_review(cuts, findings,
        inventory_sha256=identity["inventory_sha256"], strength=strength,
        require_action_review=True, require_editing_review=True)
    plan_sha: str | None = None
    spatial_verdict: str | None = None
    spatial_gaps: list[str] = []
    if deterministic_plan is not None:
        plan_sha, spatial_verdict, spatial_gaps = _check_deterministic_plan(
            deterministic_plan, resolved, cuts
        )
    elif require_spatial_plan and cuts:
        spatial_verdict = "not_evaluated"
        spatial_gaps = ["missing_deterministic_spatial_plan"]
    # Reopen current bytes again; a concurrent export cannot inherit an old result.
    if _current(**paths)[0] != identity:
        raise ValueError("Assembly inputs changed during verification")
    if answers is not None and _hash(answers.read_bytes()) != answers_sha:
        raise ValueError("Assembly observations changed during verification")
    if deterministic_plan is not None and _hash(deterministic_plan.read_bytes()) != plan_sha:
        raise ValueError("Deterministic plan changed during verification")
    verdict = result.verdict
    if answers is None and not cuts:
        verdict = "not_evaluated"
    junction_payload = result.model_dump(mode="json")
    if spatial_verdict is not None:
        if verdict == "fail" or spatial_verdict == "fail":
            verdict = "fail"
        elif verdict == "not_evaluated" or spatial_verdict == "not_evaluated":
            verdict = "not_evaluated"
        else:
            verdict = "pass"
        if spatial_gaps:
            existing_gaps = list(junction_payload.get("evidence_gaps", ()))
            junction_payload["evidence_gaps"] = existing_gaps + [
                gap for gap in spatial_gaps if gap not in existing_gaps
            ]
    report = dict(authority="development_only", purpose="assembly_review_evidence",
        verdict=verdict, production_acceptance="NOT_EVALUATED", **identity,
        answers_sha256=answers_sha, evaluator_name=evaluator, strength=strength.value,
        junction_review=junction_payload,
        limitation="Validates exact bindings and declared evidence, not semantic detection or human acceptance")
    if spatial_verdict is not None:
        report["deterministic_plan_sha256"] = plan_sha
        report["spatial_compatibility"] = {
            "verdict": spatial_verdict,
            "gaps": spatial_gaps,
        }
    return report
