"""Prepare an unsigned generation intent from original shots and local images.

Run python -m scripts.asset_prepare manifest.json --root <media root>.
No Registry writes, provider calls, approvals, or inferred identity bindings.
"""

import argparse
import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

from pydantic import Field, ValidationError, model_validator

from ai_video.errors import AiVideoError
from ai_video.production.artifact_contracts import StrictModel
from ai_video.production.asset_observation import AssetObservation
from ai_video.production.asset_view_selection import pin_edition_views, select_views
from ai_video.production.reference_planning import reference_plan_report
from ai_video.production.shot_camera_reference import CameraPose
from ai_video.production.subject_view_coverage import SubjectPose, exposed_faces
from ai_video.production.video_requirement import GenerationIntent
from scripts.asset_edition_candidates import edition_candidates
from scripts.asset_image_probe import image_pixels, probe_image
from scripts.asset_preparation_board import render_board


class Image(StrictModel):
    anchor_id: str
    asset_id: str = Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")
    file: str
    subject: str | None = None
    render: str | None = None
    blend: str | None = None

    @model_validator(mode="after")
    def _source(self):
        if (self.render is None) != (self.blend is None) or (self.subject is None) == (
            self.render is None
        ):
            raise ValueError(
                "provide either a subject or a render record with its blend source"
            )
        return self


class Track(StrictModel):
    anchor_id: str
    samples: str
    segment_id: str | None = None


class EditionSource(StrictModel):
    project: str
    shot_id: str
    revision: int = Field(strict=True, ge=1)
    subjects: dict[str, str] = Field(min_length=1)


class Request(StrictModel):
    intent: GenerationIntent
    images: list[Image] = Field(default_factory=list)
    library: str | None = None
    edition: EditionSource | None = None
    tracks: list[Track] = Field(default_factory=list)
    max_images: int | None = Field(default=None, strict=True, ge=0)


def _file(root, name):
    path = Path(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("expected a relative media path")
    path = (root / path).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("media must be a regular file inside the root")
    return path


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON field")
    return result


def _load(path):
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


def _digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _measurement(root, image, path):
    record = _load(_file(root, image.render))
    if (
        record.get("schema") != "blender-asset-view/1"
        or record.get("scale_assumed") is not False
        or record.get("subject_anchor_id") != image.anchor_id
        or record.get("blend_sha256") != _digest(_file(root, image.blend))
        or record.get("asset_sha256") != _digest(path)
    ):
        raise ValueError("unbound Blender measurement")
    # Successful hashing alone does not establish that this is a decodable still.
    digest, _ = image_pixels(path)
    if digest != record["asset_sha256"]:
        raise ValueError("render changed during inspection")
    camera = CameraPose.model_validate(record["camera"])
    subject = SubjectPose.model_validate(record["subject"])
    if camera.progress != subject.progress:
        raise ValueError("unsynchronized Blender measurement")
    visible = record["visibility"] == "sampled_visible" and record["reason"] is None
    faces = exposed_faces(camera, subject) if visible else ()
    if list(faces) != record["faces"]:
        raise ValueError("surface evidence conflicts with Blender geometry")
    return AssetObservation(
        asset_id=image.asset_id,
        asset_sha256=record["asset_sha256"],
        subject=record["subject_name"],
        source="blender",
        faces=faces,
        confidence=1.0 if faces else 0.0,
        details=(record["camera_name"], record["reason"] or record["visibility"]),
    )


def _sample_context(sample):
    """Compare Blender export context across subjects in one camera segment."""
    fields = ("scene", "frames", "fps", "meters_per_unit")
    if not any(k in sample for k in fields):
        return None  # Compatibility with one unannotated camera track.
    scene, frames, fps, unit = (sample.get(k) for k in fields)
    if (
        not isinstance(scene, str)
        or not scene.strip()
        or not isinstance(frames, list)
        or not frames
        or not all(type(f) is int for f in frames)
        or frames != sorted(set(frames))
        or len(frames) != len(sample["poses"])
        or any(
            type(n) not in (int, float) or not math.isfinite(n) or n <= 0
            for n in (fps, unit)
        )
    ):
        raise ValueError("invalid camera sampling context")
    span = max(1, frames[-1] - frames[0])
    for frame, pose in zip(frames, sample["poses"], strict=True):
        if not math.isclose(
            CameraPose.model_validate(pose).progress,
            (frame - frames[0]) / span,
            abs_tol=1e-6,
        ):
            raise ValueError("sampling context does not match frame progress")
    return scene, tuple(frames), fps, unit


def _tracked(root, req):
    data = req.intent.model_dump(mode="json")
    plan = data["reference_planning"]
    if not plan:
        raise ValueError("missing reference plan")
    plan["preview_approval"] = None
    cameras = {c.get("segment_id"): c for c in plan.get("camera_references", [])}
    contexts = {}
    for track in req.tracks:
        cam = cameras.get(track.segment_id)
        if cam is None:
            raise ValueError("missing camera segment")
        sample = _load(_file(root, track.samples))
        if sample.get("scale_assumed") is not False or not sample.get("subject_poses"):
            raise ValueError("missing calibrated subject samples")
        context = _sample_context(sample)
        if track.segment_id in contexts and (
            context is None or contexts[track.segment_id] != context
        ):
            raise ValueError("incompatible camera sampling context")
        contexts[track.segment_id] = context
        poses = sample["poses"]
        if not poses or (
            cam.get("poses")
            and [CameraPose.model_validate(p) for p in poses]
            != [CameraPose.model_validate(p) for p in cam["poses"]]
        ):
            raise ValueError("white model camera does not match the shot")
        cam["poses"] = poses
        cam.setdefault("subjects", []).append(
            {"anchor_id": track.anchor_id, "poses": sample["subject_poses"]}
        )
    return GenerationIntent.model_validate(data)


def _render_key(root, item):
    """Only reuse renders of the same subject in the exact same art file."""
    record = _load(_file(root, item.render))
    return (
        item.anchor_id,
        record["blend_sha256"],
        record["subject_name"],
        record.get("scene"),
        record.get("subject_front"),
        record.get("subject_up"),
    )


def _sources(req, root, intent, tracked):
    images = list(req.images)
    added, expected, pins = [], {}, defaultdict(list)
    if req.edition:
        src = req.edition
        if not src.subjects.keys() <= tracked:
            raise ValueError("edition supply requires tracked character anchors")
        if any(i.anchor_id in src.subjects for i in images):
            raise ValueError("cannot mix loose images with the selected edition")
        rows = edition_candidates(
            root=root,
            project_path=_file(root, src.project),
            intent=intent,
            shot_id=src.shot_id,
            revision=src.revision,
            subjects=src.subjects,
        )
        for r in rows:
            item = Image(
                **{key: r[key] for key in ("anchor_id", "asset_id", "file", "subject")}
            )
            expected[item.anchor_id, item.asset_id] = r["sha256"]
            if r["pinned"]:
                pins[item.anchor_id].append(item.asset_id)
            images.append(item)
            added.append(dict(r, source="edition"))
    if req.library:
        library = _load(_file(root, req.library))
        if not isinstance(library.get("images"), list):
            raise ValueError("library needs an images list")
        keys = {_render_key(root, i) for i in req.images if i.render is not None}
        known = {(i.anchor_id, i.asset_id): i for i in images}
        for row in library["images"]:
            item = Image.model_validate(row)
            if item.render is None or item.anchor_id not in tracked:
                continue
            identity = _render_key(root, item)
            if identity not in keys:
                continue
            key = item.anchor_id, item.asset_id
            if key in known:
                if known[key] != item:
                    raise ValueError("conflicting library image")
                continue
            known[key] = item
            images.append(item)
            added.append(
                dict(
                    source="blender",
                    anchor_id=item.anchor_id,
                    asset_id=item.asset_id,
                    file=item.file,
                    blend_sha256=identity[1],
                )
            )
    return images, added, expected, pins


def _handoff(proposal, plan, report, image_ids):
    """Expose declared inputs separately from downstream Registry/adapter checks."""
    selections = {s.need_id: s.asset_id for s in proposal.reference_planning.selections}
    duties = [
        {**need, "asset_id": selections.get(need["need_id"])} for need in plan["needs"]
    ]
    report["gaps"].extend(plan.get("asset_interaction", {}).get("gaps", ()))
    stills = set(image_ids) | {
        n["asset_id"]
        for n in duties
        if n["mechanism"] in ("reference", "first_frame", "last_frame", "exact_time")
        and n["asset_id"] is not None
    }
    for duty in duties:
        if duty["mechanism"] == "reference_video":
            if duty["asset_id"] in stills:
                report["gaps"].append(
                    "REFERENCE_MEDIA_TYPE_CONFLICT:" + duty["asset_id"]
                )
            if (
                duty["need_id"] == "auto:motion"
                and duty["priority"] == "required"
                and not duty["asset_id"]
            ):
                report["gaps"].append("MISSING_REQUIRED_MOTION_GUIDE:auto:motion")
    for guide in plan["camera_reference"]["guides"]:
        if guide["control"] == "required" and not guide["declared_asset_id"]:
            report["gaps"].append("MISSING_REQUIRED_CAMERA_GUIDE:" + guide["need_id"])
    report["gaps"] = sorted(set(report["gaps"]))
    planning = proposal.reference_planning
    performance = proposal.performance_intent
    return {
        "director": {
            "unit_id": planning.director_coverage.unit_id if planning.director_coverage else None,
            "directed_ids": [actor.character_id for actor in performance.character_directions]
            if performance else [],
            "composition_event_ids": [e.event_id for e in planning.events if e.kind == "composition"],
            "cast_coverage": "NOT_EVALUATED",
            "compiled_text": "NOT_EVALUATED",
            "drama_rehearsal": "python -m scripts.director_preflight draft.json",
            "can_submit": False,
        },
        "duties": duties,
        "pending_bindings": [
            n["need_id"]
            for n in duties
            if n["priority"] == "required"
            and n["asset_id"] is None
            and n["mechanism"] not in ("review_only", "composition", "previsualization")
        ],
        "provider_inputs": "NOT_EVALUATED",
        "output_match": "NOT_EVALUATED",
    }


def prepare(data, *, root: Path, endpoint=None, model=None):
    root = root.resolve(strict=True)
    req = Request.model_validate(data)
    intent = _tracked(root, req)
    tracked = {
        s.anchor_id
        for c in intent.reference_planning.camera_references
        for s in c.subjects
    }
    if not tracked or any(i.anchor_id not in tracked for i in req.images):
        raise ValueError(
            "require synchronized camera and subject tracks for candidate images"
        )
    images, added, expected, pins = _sources(req, root, intent, tracked)
    seen = set()
    catalog = defaultdict(list)
    versions = {}
    for item in images:
        key = item.anchor_id, item.asset_id
        if key in seen:
            raise ValueError("duplicate candidate")
        seen.add(key)
        path = _file(root, item.file)
        if item.render is not None:
            obs = _measurement(root, item, path)
        else:
            if not (endpoint and model):
                raise ValueError(
                    "ordinary images require an explicit local endpoint and model"
                )
            obs = AssetObservation.model_validate(
                probe_image(
                    path,
                    asset_id=item.asset_id,
                    endpoint=endpoint,
                    model=model,
                    subject=item.subject,
                    verify_side=True,
                )
            )
            if (
                obs.source != "vision"
                or obs.asset_id != item.asset_id
                or obs.asset_sha256 != _digest(path)
            ):
                raise ValueError("unbound vision measurement")
        if key in expected and obs.asset_sha256 != expected[key]:
            raise ValueError("observed bytes differ from pinned edition")
        if versions.setdefault(item.asset_id, obs.asset_sha256) != obs.asset_sha256:
            raise ValueError("conflicting asset bytes")
        catalog[item.anchor_id].append(obs)
    intent, pin_gaps = pin_edition_views(intent, catalog, pins)
    proposal, report = select_views(intent, catalog, max_images=req.max_images)
    bound = {r["need_id"]: r["asset_sha256"] for r in report["selected"]}
    report["gaps"].extend(pin_gaps)
    plan = reference_plan_report(proposal, bound_sha=bound)
    handoff = _handoff(proposal, plan, report, versions)
    coverage = plan["camera_reference"]
    return {
        "schema": "asset-preparation/1",
        "status": "blocked" if report["gaps"] else "draft",
        "intent": None if report["gaps"] else proposal.model_dump(mode="json"),
        "selection": report,
        "supply": {"added": added},
        "handoff": handoff,
        "coverage": coverage,
        "observations": {
            k: [{**obs.model_dump(mode="json"), "usable": obs.usable} for obs in rows]
            for k, rows in catalog.items()
        },
    }


def preparation_board(data, result, *, root):
    """Preview the same local pixels. Never grant production approval."""
    files = {
        (r["anchor_id"], r["asset_id"]): r["file"]
        for r in [*data.get("images", []), *result["supply"]["added"]]
    }
    selected = {
        (r["anchor_id"], r["asset_id"]) for r in result["selection"]["selected"]
    }
    cases = []
    root = root.resolve(strict=True)
    for camera in result["coverage"]["observations"]:
        for track in camera.get("subject_view_coverage") or ():
            if not isinstance(track, dict):
                continue
            anchor = track["anchor_id"]
            images = []
            for obs in result["observations"].get(anchor, ()):
                key = anchor, obs["asset_id"]
                digest, url = image_pixels(_file(root, files[key]))
                if digest != obs["asset_sha256"]:
                    raise ValueError("candidate changed after selection")
                images.append(
                    dict(
                        src=url,
                        label=obs["asset_id"],
                        selected=key in selected,
                        **{
                            k: obs[k]
                            for k in ("source", "confidence", "faces", "details")
                        },
                    )
                )
            cases.append(
                dict(
                    name=(camera["segment_id"] or "全镜") + " · " + anchor,
                    required_faces=list(track["exposure"]),
                    gaps=track["missing_faces"],
                    images=images,
                    summary="、".join(result["selection"]["gaps"])
                    or "视角草案，待核对素材归属与生成输入。",
                )
            )
    return render_board({"title": "资产自动选图", "cases": cases})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--endpoint")
    parser.add_argument("--model")
    parser.add_argument(
        "--board", type=Path, help="write a new offline inspection HTML"
    )
    args = parser.parse_args(argv)
    try:
        data = _load(args.manifest)
        result = prepare(
            data,
            root=args.root,
            endpoint=args.endpoint,
            model=args.model,
        )
        if args.board:
            html = preparation_board(data, result, root=args.root)
            with args.board.open("x", encoding="utf-8") as out:
                out.write(html)
    except (
        ValidationError,
        json.JSONDecodeError,
        OSError,
        KeyError,
        AiVideoError,
    ) as exc:
        print(f"asset preparation failed ({type(exc).__name__})", file=sys.stderr)
        return 2
    except (TypeError, OverflowError, RecursionError) as exc:
        print(f"asset preparation failed ({type(exc).__name__})", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"asset preparation failed ({exc})", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return 1 if result["selection"]["gaps"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
