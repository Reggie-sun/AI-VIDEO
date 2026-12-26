"""Offline drama rehearsal from a Canvas direction or an asset sequence draft."""

import argparse
import json
import sys
from pathlib import Path
from typing import Annotated

from pydantic import AliasChoices, BaseModel, Field, ValidationError

from ai_video.errors import AiVideoError
from ai_video.production.director_preflight import rehearse_direction

_Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")]
_Coord = Annotated[float, Field(strict=True, allow_inf_nan=False)]


class _Shot(BaseModel, extra="allow"):
    character_ids: list[_Id] | None = None
    intent: str | None = None
    voice_routing: dict | None = None


class _Generation(BaseModel, extra="allow"):
    generation_intent: dict | None = None
    voice_routing: dict | None = None


class _Row(BaseModel, extra="allow"):
    occurrence_id: _Id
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


def inspect_draft(data):
    if not isinstance(data, dict) or ("rows" in data and "shots" in data):
        raise ValueError("provide one shots or rows array")
    if "alignment" in data or "reference_alignment" in data:
        raise ValueError("pass image checks explicitly with --alignment")
    draft = _Draft.model_validate(data)
    order = draft.composition_order
    if order is None:
        order = [row.occurrence_id for row in draft.rows]
    return rehearse_direction(
        [row.model_dump(exclude_none=True) for row in draft.rows],
        order,
        coverage=draft.coverage,
        assignments=draft.assignments,
        stage_marks=draft.stage_marks,
    )


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", type=Path, help="local JSON only, no provider calls")
    parser.add_argument("--alignment", type=Path, help="check local reference frames against stage marks")
    args = parser.parse_args(argv)
    try:
        raw = args.draft.read_bytes()
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        report = inspect_draft(data)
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
