"""Single-view evidence, before any shot, Registry or provider selection."""

from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from ai_video.production.artifact_contracts import StrictModel

Face = Literal["front", "rear", "left", "right", "top", "bottom"]
_Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)
]
MIN_VISION_CONFIDENCE = 0.8


class AssetObservation(StrictModel):
    """A candidate image's automatic observation. Never proof of final quality."""

    asset_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")]
    asset_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    source: Literal["blender", "vision"]
    faces: tuple[Face, ...]
    confidence: float = Field(strict=True, ge=0, le=1, allow_inf_nan=False)
    subject: _Label
    details: tuple[_Label, ...] = Field(default=(), max_length=32)

    @model_validator(mode="after")
    def _distinct(self):
        if len(set(self.faces)) != len(self.faces):
            raise ValueError("duplicate observed face")
        return self

    @property
    def usable(self) -> bool:
        # One camera view cannot establish both sides of a solid object.
        # Multi-view boards require separate, individually attributable crops.
        if self.source == "vision" and (
            not self.details or self.subject.casefold() == "unknown"
        ):
            return False
        return (
            bool(self.faces)
            and self.confidence >= MIN_VISION_CONFIDENCE
            and not any(
                a in self.faces and b in self.faces
                for a, b in (("front", "rear"), ("left", "right"), ("top", "bottom"))
            )
        )
