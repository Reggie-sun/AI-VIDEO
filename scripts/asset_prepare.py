"""Prepare an unsigned generation intent from original shots and local images.

Run python -m scripts.asset_prepare manifest.json --root <media root>.
No Registry writes, provider calls, approvals, or inferred identity bindings.
"""

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

from pydantic import Field, ValidationError, model_validator

from ai_video.errors import AiVideoError
from ai_video.production.artifact_contracts import StrictModel
from ai_video.production.asset_observation import AssetObservation
from ai_video.production.asset_view_selection import select_views
from ai_video.production.reference_planning import reference_plan_report
from ai_video.production.shot_camera_reference import CameraPose
from ai_video.production.subject_view_coverage import SubjectPose, exposed_faces
from ai_video.production.video_requirement import GenerationIntent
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


class Request(StrictModel):
    intent: GenerationIntent
    images: list[Image]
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


def _tracked(root, req):
    data = req.intent.model_dump(mode="json")
    plan = data["reference_planning"]
    if not plan:
        raise ValueError("missing reference plan")
    plan["preview_approval"] = None
    cameras = {c.get("segment_id"): c for c in plan.get("camera_references", [])}
    for track in req.tracks:
        cam = cameras.get(track.segment_id)
        if cam is None:
            raise ValueError("missing camera segment")
        sample = _load(_file(root, track.samples))
        if sample.get("scale_assumed") is not False or not sample.get("subject_poses"):
            raise ValueError("missing calibrated subject samples")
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
    seen = set()
    catalog = defaultdict(list)
    versions = {}
    for item in req.images:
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
        if versions.setdefault(item.asset_id, obs.asset_sha256) != obs.asset_sha256:
            raise ValueError("conflicting asset bytes")
        catalog[item.anchor_id].append(obs)
    proposal, report = select_views(intent, catalog, max_images=req.max_images)
    bound = {r["need_id"]: r["asset_sha256"] for r in report["selected"]}
    coverage = reference_plan_report(proposal, bound_sha=bound)["camera_reference"]
    return {
        "schema": "asset-preparation/1",
        "status": "blocked" if report["gaps"] else "draft",
        "intent": None if report["gaps"] else proposal.model_dump(mode="json"),
        "selection": report,
        "coverage": coverage,
        "observations": {
            k: [{**obs.model_dump(mode="json"), "usable": obs.usable} for obs in rows]
            for k, rows in catalog.items()
        },
    }


def preparation_board(data, result, *, root):
    """Preview the same local pixels. Never grant production approval."""
    files = {(r["anchor_id"], r["asset_id"]): r["file"] for r in data["images"]}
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
    except ValueError as exc:
        print(f"asset preparation failed ({exc})", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return 1 if result["selection"]["gaps"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
