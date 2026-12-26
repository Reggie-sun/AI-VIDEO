"""Print a local F1 comparison. Read retained snapshots only, never start a run."""
import argparse
import json
from pathlib import Path

from ai_video.canvas_authoring import direction_reference
from ai_video.canvas_preflight import canvas_reference_preflight
from ai_video.errors import AiVideoError
from ai_video.production._generation_feedback_reader import load_generation_experience
from ai_video.production._sequence_source import compile_with_sequence_expression
from ai_video.production._video_project_reader import (
    load_generation_execution_binding, load_video_fetch_receipt, load_video_request_receipt,
)
from ai_video.production.jimeng import JimengVideoProvider
from ai_video.production.jimeng_contracts import JimengProfile, dispatch_matches_request
from ai_video.production.jimeng_reference_preview import compare_jimeng_references
from ai_video.production.paths import _read_regular_file_nofollow
from ai_video.production.project import (
    _verify_manifest_snapshot_identity, load_production_project, load_production_project_candidate,
)
from ai_video.production.reference_strategy import reference_strategy_report
from ai_video.production.state_commit import ProductionStateCommitter
from scripts.jimeng_replay_board import render_board


def _read(path, root):
    return _read_regular_file_nofollow(path, contained_by=root).data


def _reopen_base(current, attempt):
    project, registry = attempt.base_project, attempt.base_registry
    for pointer in (project, registry):
        snapshot = _read_regular_file_nofollow(current.root / pointer.path, contained_by=current.root)
        if snapshot.file_sha256 != pointer.file_sha256:
            raise ValueError("Historical base snapshot changed.")
    base = load_production_project_candidate(current.root, current.manifest, project.path, registry.path)
    _verify_manifest_snapshot_identity(base, project, registry)
    return base


def _review(root, state, request, gate):
    fetch = load_video_fetch_receipt(root, state.fetch_receipt)
    pointer, = (p for p in state.generation_experiences if p.path.as_posix() == gate["evaluation_receipt"])
    experience = load_generation_experience(root, pointer)
    evidence, = (entry for entry in experience.evidence if entry.attempt_id == gate["attempt_id"])
    findings = {finding.requirement_id: finding.verdict for finding in evidence.findings}
    if (evidence.request_hash != request.request_input_hash or evidence.shot_id != gate["shot_id"]
            or evidence.artifact_sha256 != fetch.artifact_sha256 or fetch.artifact_sha256 != gate["artifact_sha256"]
            or findings != gate["findings"]):
        raise ValueError("Review does not belong to the selected request, artifact and findings.")
    return findings


def replay(*, project_root, profile, packet, direction, preflight, gate):
    """Read the selected attempt's project and Registry even after a later revision."""
    current = load_production_project(project_root / "project.yaml")
    attempt, = (a for a in current.manifest.attempts if a.attempt_id == gate["attempt_id"])
    base = _reopen_base(current, attempt)
    state = attempt.video_generation_state
    binding = load_generation_execution_binding(base.root, state.execution_binding)
    request = load_video_request_receipt(base.root, state.request)
    requirement = binding.projection.requirement
    dispatch = ProductionStateCommitter(base.root).read_jimeng_dispatch(attempt.attempt_id)
    if (request != binding.compiled_request or request.resolved_generation_hash != preflight["request_hash"]
            or binding.binding_hash != preflight["binding_hash"]
            or binding.lifecycle.base_project != attempt.base_project
            or binding.lifecycle.base_registry != attempt.base_registry
            or requirement.target_shot not in base.shots or requirement.target_shot.shot_id != gate["shot_id"]
            or dispatch.request_fingerprint != request.resolved_generation_hash
            or dispatch.preview_fingerprint != preflight["paid_preview"]["preview_fingerprint"]
            or direction_reference(packet, direction) not in base.project.source_provenance):
        raise ValueError("Mismatched historical selection.")
    provider = JimengVideoProvider(profile=profile, transport=None, reference_resolver=None, committer=None)
    compilation = compile_with_sequence_expression(provider, binding.decision.routing.provider_bound_request,
        requirement, loaded=base, routing=binding.continuity_routing,
        expected_request=request.activation_scope.request)
    if compilation.outcome != "compiled" or provider.resolve(compilation.request) != request:
        raise ValueError("Exact adapter replay differs from the retained request.")

    canvas = canvas_reference_preflight(packet=packet, direction=direction, registry=base.registry)
    shot, = (s for s in canvas["shots"] if s["shot_id"] == gate["shot_id"])
    plan = reference_strategy_report(requirement)
    if shot["authored_text"] != requirement.target_shot.intent or plan["execution_gaps"]:
        raise ValueError("Authoring or reference plan differs from the retained selection.")
    inputs = {entry["asset_id"]: entry["identity"]["sha256"] for entry in shot["references"]}
    needs = {n["need_id"]: n for n in plan["needs"]}
    payloads = {asset.asset_id: _read(base.asset_paths[asset.asset_id], base.root / "assets")
                for asset in requirement.asset_evidence}
    report = compare_jimeng_references(request=request, requirement=requirement,
        expected_prompt=preflight.get("prompt"), expected_inputs=preflight.get("inputs_in_binding_order"),
        materials=[dict(index=m.index, kind=m.kind, asset_id=m.asset_id, sha256=m.asset_sha256,
                        size_bytes=m.size_bytes) for m in dispatch.materials], payloads=payloads)
    if report["mapping"] == "PASS" and not dispatch_matches_request(dispatch, request):
        raise ValueError("Dispatch material metadata differs from the sealed request.")
    for row in report["references"]:
        if inputs.get(row["asset_id"]) != row["sha256"]:
            raise ValueError("Input absent from the exact Canvas selection.")
        row["duties"] = [needs[item["need_id"]] for item in plan["selected_inputs"]
                         if item["asset_id"] == row["asset_id"]]
    output = request.effective_output
    report.update(source="historical_replay", title=base.project.title, shot_id=shot["shot_id"],
        revision=base.project.revision, request_sha256=request.resolved_generation_hash,
        dispatch_sha256=dispatch.content_hash, artifact_sha256=gate["artifact_sha256"],
        author={"order": list(inputs), "subject_action": shot["generation_intent"]["subject_action"],
                "route_at_preflight": shot["selected_route"], "text_matches_final": shot["authored_text"] == request.prompt_text},
        adapter={"model_id": request.model_id, "mode": profile.input_mode, "aspect_ratio": output.ratio,
                 "duration_seconds": output.duration_seconds, "resolution": output.resolution_label,
                 "audio": "原声" if output.native_audio else "无原声",
                 "compiler": f"{request.adapter_compiler_id} / {request.adapter_compiler_version}",
                 "prompt": request.prompt_text},
        findings=_review(base.root, state, request, gate))
    return report, payloads


def first_take_example(root):
    """F1 editorial notes are scoped to these exact retained inputs and first take."""
    canvas = root / "canvas-preflight/confirmed-v2-local-20261207"
    take = root / "jimeng-s13-20261207"
    report, images = replay(project_root=canvas / "project",
        profile=JimengProfile.model_validate_json(_read(take / "profile.json", take)),
        packet=json.loads(_read(canvas / "packet.json", canvas)),
        direction=json.loads(_read(take / "jimeng-direction-v3.json", take)),
        preflight=json.loads(_read(take / "compiled-preflight-cn.json", take)),
        gate=json.loads(_read(take / "post-media-gate.json", take)))
    if (report["dispatch_sha256"] != "b2ba16d8769b39b425afd76055af2602716a9fbe8c3af1bd86c4b07c76b60c71"
            or report["artifact_sha256"] != "46bd367f00c9057e8932c4c8b0dd7d2e9c78eabb8f5f19580ac30f013f25df02"):
        raise ValueError("Editorial notes are specific to the first take.")
    labels = {"carriage": ("夜间车厢", "场景", "scene"), "linyan": ("林砚", "身份基准", "character"),
              "s13": ("双人构图", "中段噤声", "composition"), "suyao": ("苏遥", "身份基准", "character")}
    for row in report["references"]:
        label, purpose, role = labels[row["asset_id"]]
        row.update(label=label, purpose=purpose, role=role, focus=role == "composition")
        # F1's director wrote an explicit marker and its exact duty on the same line.
        if not row["duties"]:
            raise ValueError("Missing first-take reference duty.")
        for duty in row["duties"]:
            if not any(f'{m["literal"]} {duty["purpose"]}' in report["adapter"]["prompt"].splitlines()
                       for m in row["markers"]):
                raise ValueError("A first-take marker no longer carries the authored purpose.")
    findings = report["findings"]
    report.update(action=findings["S13-main-action"], exit=findings["S13-exit"],
        quality="FAIL" if "FAIL" in findings.values() else "NOT_EVALUATED",
        risk="双人构图中，苏遥已经把右食指举到唇边。这是中段的噤声动作。首拍从这里开始，缺了抬手的起势。",
        beats=[{"label": "起势", "note": "希望先看见抬手。首拍 0.00 秒手指已在唇边，直至 0.36 秒。"},
               {"label": "噤声", "note": "苏遥示意安静，林砚轻收下颌。构图参考对应这一拍。"},
               {"label": "指窗", "note": "3.60 秒苏遥指窗，4.40 秒林砚已转头跟看。"},
               {"label": "收尾", "note": "苏遥放下右手，两人看向右侧车窗，车门保持关闭。"}],
        unknowns=["本次创作认可", "对白与口型听审", "实际模型遵循原因"],
        provenance={"author": "Canvas / Shot / reference_strategy", "adapter": "Jimeng compile + resolve",
                    "findings": "retained GenerationExperience", "risk": "first-take review note"})
    return report, images


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("html", "json"), default="json")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / "runs/drama-p1-jieshi-s13-s15-20261206"
    try:
        report, images = first_take_example(root)
        print(render_board(report, images) if args.format == "html" else
              json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    except (OSError, ValueError, AiVideoError, KeyError, TypeError, AttributeError):
        parser.error("Cannot verify this first take. Check the original project, inputs and receipts.")


if __name__ == "__main__":
    main()
