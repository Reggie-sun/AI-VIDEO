"""Compare explicit shot observations with timing requests. No QA or timeline writes."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, model_validator

from ai_video.production.artifact_contracts import StrictModel

_UNKNOWN = "NOT_EVALUATED"
_Id = Annotated[str, Field(pattern=r"^\S+$")]
_Second = Annotated[float, Field(ge=0, allow_inf_nan=False)]


def _ordered(window):
    if window[0] > window[1]:
        raise ValueError("reversed event window")
    return window


_Window = Annotated[
    list[_Second], Field(min_length=2, max_length=2), AfterValidator(_ordered)
]


class _Audio(StrictModel):
    heard_s: list[_Second] | None = None
    transients_s: list[_Second] | None = None
    window_s: _Window | None = None

    @model_validator(mode="after")
    def _timestamps(self):
        for series in (self.heard_s, self.transients_s):
            if series and any(a >= b for a, b in zip(series, series[1:])):
                raise ValueError("expected distinct timestamps in increasing order")
        if self.window_s and self.heard_s:
            lo, hi = self.window_s
            if self.heard_s[0] < lo or self.heard_s[-1] > hi:
                raise ValueError("heard event outside its window")
        return self

    def candidates(self):
        if self.window_s is None or self.transients_s is None:
            return self.transients_s
        lo, hi = self.window_s
        return [t for t in self.transients_s if lo <= t <= hi]


class _Request(StrictModel):
    id: _Id
    basis: Literal["author", "review"]


class _Count(_Request):
    kind: Literal["audible_count"]
    event: _Id
    expected: int = Field(ge=0)


class _Endpoints(_Request):
    start: _Id
    end: _Id

    @model_validator(mode="after")
    def _distinct(self):
        if self.start == self.end:
            raise ValueError("start and end must identify different events")
        return self


class _Order(_Endpoints):
    kind: Literal["order"]


class _Duration(_Endpoints):
    kind: Literal["duration"]
    min_s: _Second | None = None
    max_s: _Second | None = None

    @model_validator(mode="after")
    def _bounds(self):
        if self.max_s is not None and (self.min_s or 0) > self.max_s:
            raise ValueError("reversed duration bounds")
        return self


_Constraint = Annotated[_Order | _Duration | _Count, Field(discriminator="kind")]


class _Timing(StrictModel):
    events: dict[_Id, _Window] = Field(default_factory=dict)
    audio: dict[_Id, _Audio] = Field(default_factory=dict)
    constraints: list[_Constraint] = Field(min_length=1)

    def onset(self, event):
        if event in self.events:
            return self.events[event], False
        audio = self.audio.get(event)
        if audio is None:
            return None, False
        proxy = audio.heard_s is None
        times = audio.candidates() if proxy else audio.heard_s
        return ([times[0], times[0]] if times else None), proxy


def _count(request, data):
    audio = data.audio.get(request.event)
    heard = audio.heard_s if audio else None
    peaks = audio.candidates() if audio else None
    result = {"heard_count": None, "heard_s": heard, "transients_s": peaks}
    if heard is None:
        excess = peaks is not None and len(peaks) > request.expected
        code = "TRANSIENT_EXCESS_REVIEW" if excess else "MISSING_LISTENING_EVIDENCE"
        return dict(result, status=_UNKNOWN, code=code)
    result["heard_count"] = len(heard)
    if len(heard) != request.expected:
        return dict(result, status="MISMATCH", code="AUDIBLE_COUNT_MISMATCH")
    return dict(result, status="MATCH")


def _compare(request, lo, hi):
    if request.kind == "order":
        if hi <= 0:
            return "MISMATCH", "ORDER_VIOLATION"
        if lo <= 0:
            return _UNKNOWN, "UNCERTAIN_ORDER"
    else:
        if request.min_s is None and request.max_s is None:
            return _UNKNOWN, "UNQUANTIFIED_DURATION"
        floor = request.min_s or 0
        ceiling = request.max_s
        if hi < floor or (ceiling is not None and lo > ceiling):
            return "MISMATCH", "DURATION_OUT_OF_RANGE"
        if lo < floor or (ceiling is not None and hi > ceiling):
            return _UNKNOWN, "UNCERTAIN_DURATION"
    return "MATCH", None


def _interval(request, data):
    start, proxy_start = data.onset(request.start)
    end, proxy_end = data.onset(request.end)
    if start is None or end is None:
        missing = [
            key for key, t in ((request.start, start), (request.end, end)) if t is None
        ]
        return {
            "status": _UNKNOWN,
            "code": "MISSING_TIMING_EVIDENCE",
            "missing": missing,
        }

    # Subtract opposite endpoints. Decimal preserves equality at authored boundaries.
    lo = float(Decimal(str(end[0])) - Decimal(str(start[1])))
    hi = float(Decimal(str(end[1])) - Decimal(str(start[0])))
    status, code = _compare(request, lo, hi)
    result = {"start_s": start, "end_s": end}
    if proxy_start or proxy_end:
        code = (
            f"PROXY_{request.kind.upper()}_REVIEW"
            if status == "MISMATCH"
            else "UNCONFIRMED_ONSET"
        )
        return dict(result, status=_UNKNOWN, code=code, proxy_delta_s=[lo, hi])
    if code:
        result["code"] = code
    return dict(result, status=status, delta_s=[lo, hi])


def review_timing(data: dict) -> dict:
    """Check one shot in source seconds. Caller verifies evidence and clip identity.

    Events are closed intervals for individual instants. Audio references use the
    first audible occurrence. Omit heard_s for unreviewed audio, use [] only for
    confirmed absence. Peaks can flag risks but cannot establish count or order.
    """
    timing = _Timing.model_validate(data, strict=True)
    if timing.events.keys() & timing.audio.keys():
        raise ValueError("ambiguous visual and sound event IDs")
    if len({r.id for r in timing.constraints}) != len(timing.constraints):
        raise ValueError("duplicate timing constraint ID")
    checks = []
    for request in timing.constraints:
        compare = _count if isinstance(request, _Count) else _interval
        checks.append(
            {**request.model_dump(exclude_none=True), **compare(request, timing)}
        )
    return {"checks": checks, "findings": [c for c in checks if c["status"] != "MATCH"]}
