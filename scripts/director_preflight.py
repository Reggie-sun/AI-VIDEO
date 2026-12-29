"""Offline drama rehearsal from a Canvas direction or an asset sequence draft."""

import argparse
import hashlib
from io import BytesIO
import json
import sys
from pathlib import Path
from typing import Annotated

from pydantic import AliasChoices, BaseModel, Field, ValidationError

from ai_video.errors import AiVideoError
from ai_video.production.director_preflight import rehearse_direction
from ai_video.production.director_handoff import DirectorHandoffDraft

_Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")]
_Coord = Annotated[float, Field(strict=True, allow_inf_nan=False)]


class _Shot(BaseModel, extra="allow"):
    character_ids: list[_Id] | None = None
    intent: str | None = None
    voice_routing: dict | None = None


class _Generation(BaseModel, extra="allow"):
    generation_intent: dict | None = None
    voice_routing: dict | None = None


_Label = Annotated[str, Field(strict=True, min_length=1, max_length=100, pattern=r"^\S(?:.*\S)?$")]
_Pixel = Annotated[int, Field(strict=True, ge=0)]


class _ActionCheck(BaseModel, extra="forbid"):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")
    actors: list[_Id] = Field(min_length=1, max_length=16)
    question: str = Field(min_length=1, max_length=500, pattern=r"\S")
    must_see: list[_Label] = Field(min_length=2, max_length=16)
    events: list[_Label] = Field(min_length=2, max_length=12)
    reference_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class _Frame(BaseModel, extra="forbid"):
    path: str = Field(min_length=1, max_length=1024)
    points: dict[_Label, tuple[_Pixel, _Pixel] | None] = Field(max_length=16)


class _Board(BaseModel, extra="forbid"):
    draft_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    frames: dict[_Id, _Frame] = Field(max_length=100)


class _Row(BaseModel, extra="allow"):
    occurrence_id: _Id
    action_checks: list[_ActionCheck] = Field(default_factory=list, max_length=100)
    shot: _Shot | None = None
    draft_expressions: list[dict] = Field(default_factory=list)
    generation: _Generation | None = None
    composition: dict | None = None


class _Draft(BaseModel):
    rows: list[_Row] = Field(
        validation_alias=AliasChoices("rows", "shots"), min_length=1
    )
    composition_order: list[_Id] | None = None
    coverage: dict | None = None
    assignments: dict[_Id, _Id] | None = None
    stage_marks: dict[_Id, dict[_Id, tuple[_Coord, _Coord, _Coord]]] | None = None


def _action_evidence(report, draft, board_path, raw):
    """Bind manual landmarks on one image to one question. No motion is inferred."""
    actions = {}
    for row in draft.rows:
        for item in row.action_checks:
            if item.id in actions or any(len(seq) != len(set(seq))
                                         for seq in (item.actors, item.events, item.must_see)):
                raise ValueError("duplicate action, actor, mark or event")
            if row.shot is None or not set(item.actors) <= set(row.shot.character_ids or []):
                raise ValueError("action actor absent from the shot")
            intent = (row.generation.generation_intent or {}) if row.generation else {}
            people = (intent.get("performance_intent") or {}).get("character_directions", [])
            if any(a.get("visibility") == "offscreen" and a.get("character_id") in item.actors
                   for a in people):
                raise ValueError("action requires an offscreen actor")
            actions[item.id] = (row.occurrence_id, item)
    if not actions and board_path is None:
        return
    if not actions or len(actions) > 100:
        raise ValueError("need 1 to 100 declared action checks")
    from scripts.director_alignment import _read
    from PIL import Image

    draft_hash = hashlib.sha256(raw).hexdigest()
    frames = {}
    if board_path is not None:
        board_path = Path(board_path).absolute()
        root = board_path.parent
        board = _Board.model_validate(json.loads(
            _read(root, board_path.name, 2**20), object_pairs_hook=_unique))
        if board.draft_sha256 != draft_hash or not board.frames.keys() <= actions.keys():
            raise ValueError("action board does not match the draft")
        frames = board.frames
    checks = []
    for key, (shot, item) in actions.items():
        frame = frames.get(key)
        missing = list(item.must_see)
        points = {}
        if frame:
            pixels = _read(root, frame.path, 32 * 1024**2, item.reference_sha256)
            with Image.open(BytesIO(pixels), formats=["PNG", "JPEG"]) as image:
                width, height = image.size
                if width * height > 40_000_000 or image.getexif().get(274, 1) != 1 or getattr(image, "is_animated", False):
                    raise ValueError("need a single upright reference frame")
                image.load()
            points = frame.points
            if not points.keys() <= set(item.must_see):
                raise ValueError("undeclared landmark")
            missing = [mark for mark in item.must_see if points.get(mark) is None]
            if any(pt is not None and (pt[0] >= width or pt[1] >= height) for pt in points.values()):
                raise ValueError("point outside reference pixels")
        if missing:
            issue = "action_checks." + key + ".missing_points"
            report["shots"][shot]["design_gaps"].append(issue)
            report["design_gaps"].append(shot + ":" + issue)
        checks.append(dict(**item.model_dump(mode="json"), occurrence_id=shot,
                           points=points, missing=missing, motion="NOT_EVALUATED"))
    report["action_review"] = dict(draft_sha256=draft_hash, checks=checks)


def inspect_draft(data, *, action_board=None, draft_bytes=None):
    if not isinstance(data, dict) or ("rows" in data and "shots" in data):
        raise ValueError("provide one shots or rows array")
    if "alignment" in data or "reference_alignment" in data:
        raise ValueError("pass image checks explicitly with --alignment")
    draft = _Draft.model_validate(data)
    order = draft.composition_order
    if order is None:
        order = [row.occurrence_id for row in draft.rows]
    report = rehearse_direction(
        [row.model_dump(exclude_none=True) for row in draft.rows],
        order,
        coverage=draft.coverage,
        assignments=draft.assignments,
        stage_marks=draft.stage_marks,
    )

    if draft_bytes is not None and json.loads(draft_bytes, object_pairs_hook=_unique) != data:
        raise ValueError("wrong draft bytes")
    _action_evidence(report, draft, action_board, draft_bytes or json.dumps(data, sort_keys=True).encode())
    return report


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", type=Path, help="local JSON only, no provider calls")
    parser.add_argument("--alignment", type=Path, help="check local reference frames against stage marks")
    parser.add_argument("--action-board", type=Path, help="Pinned reference and marked action points")
    parser.add_argument(
        "--handoff-contract",
        type=Path,
        required=True,
        help="director-handoff/v1 JSON required before the draft can proceed",
    )
    args = parser.parse_args(argv)
    try:
        raw = args.draft.read_bytes()
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        if args.handoff_contract is not None:
            DirectorHandoffDraft.model_validate(
                json.loads(args.handoff_contract.read_text(encoding="utf-8"))
            )
        report = inspect_draft(data, action_board=args.action_board, draft_bytes=raw)
        if args.alignment is not None:
            from scripts.director_alignment import check_frames

            check_frames(report, data, raw, args.alignment, object_pairs_hook=_unique)
    except ValidationError as error:
        paths = [".".join(map(str, item["loc"])) for item in error.errors()]
        print(
            json.dumps({"invalid_fields": paths, "can_submit": False}), file=sys.stderr
        )
        return 2
    except (OSError, ValueError, TypeError, KeyError, AiVideoError) as error:
        print(json.dumps({"error": str(error), "can_submit": False}), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    return int(bool(report["design_gaps"]))


if __name__ == "__main__":
    raise SystemExit(main())
