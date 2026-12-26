"""Find previously audited static regions in a still, independent of scene geometry.

This measures image similarity. It cannot establish object identity, stillness,
occlusion, depth, or creative acceptance. Never fill gaps with projected points.
"""

from __future__ import annotations

import hashlib
import io
from itertools import combinations

import numpy as np

from ai_video.errors import AiVideoError, ErrorCode

# The limits are conservative screening heuristics, not calibrated probabilities.
_MAX_SIDE = 768
_SCALES = (1.0, 0.97, 1.03, 0.94, 1.06, 0.90, 1.10)
_MIN_STD = 6.0
_MIN_SCORE = 0.84
_MIN_GAP = 0.08


def _decode(data: bytes):
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise AiVideoError(
            ErrorCode.CONFIG_INVALID, "Landmark matching requires Pillow."
        ) from None

    try:
        if not isinstance(data, bytes) or not 0 < len(data) <= 32 * 1024 * 1024:
            raise ValueError
        formats = ("PNG", "JPEG", "WEBP")
        with Image.open(io.BytesIO(data), formats=formats) as image:
            if image.width * image.height > 24_000_000 or getattr(
                image, "is_animated", False
            ):
                raise ValueError
            image.verify()
        with Image.open(io.BytesIO(data), formats=formats) as image:
            pixels = ImageOps.exif_transpose(image).convert("RGBA")
            # Never measure hidden RGB under transparent pixels.
            canvas = Image.new("L", pixels.size, 255)
            canvas.paste(pixels.convert("L"), mask=pixels.getchannel("A"))
            return canvas
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise AiVideoError(
            ErrorCode.IMAGE_ASSET_INVALID, "Invalid landmark still."
        ) from None


def _integers(value, count):
    return (
        isinstance(value, (tuple, list))
        and len(value) == count
        and all(type(x) is int and 0 <= x <= 24_000_000 for x in value)
    )


def _validate(rois, size):
    if not _integers(size, 2) or min(size) == 0:
        raise AiVideoError(ErrorCode.REVIEW_EVIDENCE_INVALID, "Invalid ROI frame size.")
    if not isinstance(rois, dict) or not 1 <= len(rois) <= 32:
        raise AiVideoError(
            ErrorCode.REVIEW_EVIDENCE_INVALID, "Expected 1 to 32 named ROIs."
        )
    for mark, box in rois.items():
        if not (
            isinstance(mark, str)
            and mark
            and mark.strip() == mark
            and mark.isprintable()
            and _integers(box, 4)
            and box[0] < box[2] <= size[0]
            and box[1] < box[3] <= size[1]
        ):
            raise AiVideoError(
                ErrorCode.REVIEW_EVIDENCE_INVALID, "Invalid named landmark ROI."
            )


def _integral(array):
    return np.pad(array.cumsum(axis=0).cumsum(axis=1), ((1, 0), (1, 0)))


def _sums(table, h, w):
    return table[h:, w:] - table[h:, :-w] - table[:-h, w:] + table[:-h, :-w]


class _Search:
    """Zero-mean normalized cross-correlation over every fully visible placement."""

    def __init__(self, target, source):
        from PIL import Image, ImageFilter

        factor = min(1, _MAX_SIDE / max(target.size))
        self.size = tuple(max(1, round(x * factor)) for x in target.size)
        if factor < 1:
            # A subpixel offset on the reduced grid must not make a duplicate
            # look unique. Filter both frames at the same normalized radius.
            target = target.filter(ImageFilter.GaussianBlur(0.75 / factor))
            source = source.filter(
                ImageFilter.GaussianBlur(0.75 * max(source.size) / _MAX_SIDE)
            )
        self.source = source
        pixels = np.asarray(
            target.resize(self.size, Image.Resampling.LANCZOS), dtype=float
        )
        self.spectrum = np.fft.rfft2(pixels)
        self.sums = _integral(pixels)
        self.squared = _integral(pixels**2)

    def _scores(self, patch):
        h, w = patch.shape
        shape = self.size[::-1]
        centered = patch - patch.mean()
        spectrum = np.fft.rfft2(centered, s=shape, axes=(0, 1))
        cross = np.fft.irfft2(self.spectrum * spectrum.conj(), s=shape, axes=(0, 1))
        # Discard all positions that would wrap around the FFT canvas.
        power = _sums(self.squared, h, w) - _sums(self.sums, h, w) ** 2 / patch.size
        score = np.full_like(power, -np.inf)
        norm = np.sqrt(np.maximum(power, 0) * np.sum(centered**2))
        np.divide(
            cross[: power.shape[0], : power.shape[1]],
            norm,
            out=score,
            where=power >= patch.size * _MIN_STD**2,
        )
        return np.minimum(score, 1.0)

    def peaks(self, box):
        from PIL import Image

        template = self.source.crop(box)
        seen = set()
        width, height = self.size
        for scale in _SCALES:
            w = round(scale * template.width * width / self.source.width)
            h = round(scale * template.height * height / self.source.height)
            if (w, h) in seen or min(w, h) < 8 or w > width or h > height:
                continue
            seen.add((w, h))
            patch = np.asarray(
                template.resize((w, h), Image.Resampling.LANCZOS), dtype=float
            )
            if patch.std() < _MIN_STD:
                continue
            scores = self._scores(patch)
            for _ in range(2):
                y, x = map(int, np.unravel_index(scores.argmax(), scores.shape))
                score = float(scores[y, x])
                if not np.isfinite(score):
                    break
                yield score, (x + w / 2) / width, (y + h / 2) / height, scale
                # Neighbouring offsets of the same detection are not rivals.
                scores[
                    max(0, y - h // 4) : y + h // 4 + 1,
                    max(0, x - w // 4) : x + w // 4 + 1,
                ] = -np.inf


def _match(search, source, box):
    result = dict(
        status="missing", x=None, y=None, score=None, runner_up=None, scale=None
    )
    if search is None:
        return dict(result, reason="same_as_template_source")
    template = source.crop(box)
    if min(template.size) < 8:
        return dict(result, reason="insufficient_resolution")
    # A single straight edge does not locate a point in two dimensions.
    template.thumbnail((_MAX_SIDE, _MAX_SIDE))
    pixels = np.asarray(template, dtype=float)
    if min(pixels.shape) < 2:
        return dict(result, reason="insufficient_resolution")
    gradients = np.reshape(np.gradient(pixels), (2, -1))
    if pixels.std() < _MIN_STD or np.linalg.eigvalsh(np.cov(gradients))[0] < 1:
        return dict(result, reason="weak_texture")
    peaks = sorted(search.peaks(box), key=lambda p: -p[0])
    if not peaks:
        return dict(result, reason="no_usable_window")
    score, x, y, scale = peaks[0]
    runner = next(
        (
            s
            for s, u, v, _ in peaks[1:]
            if abs(u - x) > (box[2] - box[0]) / source.width / 4
            or abs(v - y) > (box[3] - box[1]) / source.height / 4
        ),
        None,
    )
    result.update(score=score, runner_up=runner)
    if score < _MIN_SCORE:
        return dict(result, reason="weak_match")
    if runner is not None and score - runner < _MIN_GAP:
        return dict(result, status="ambiguous", reason="competing_peaks")
    return dict(result, status="visible", x=x, y=y, scale=scale, reason="unique_peak")


def match_reference_landmarks(
    image: bytes,
    *,
    source: bytes,
    rois: dict[str, list[int] | tuple[int, int, int, int]],
    roi_size: tuple[int, int] | list[int] | None = None,
) -> dict:
    """Locate the centres of named source templates in an independent still.

    Both inputs are encoded image bytes. Each existing audit box is a half-open
    pixel rectangle [left, top, right, bottom] in the oriented source frame or
    its resized copy of size (width, height). No target coordinates are needed.
    Returned x and y use the oriented target's width and height, respectively.
    """
    target = _decode(image)
    origin = _decode(source)
    size = origin.size if roi_size is None else roi_size
    _validate(rois, size)
    same = target.size == origin.size and target.tobytes() == origin.tobytes()
    search = None if same else _Search(target, origin)
    matches = {}
    for mark, roi in rois.items():
        box = tuple(
            round(v * origin.size[i % 2] / size[i % 2]) for i, v in enumerate(roi)
        )
        matches[mark] = dict(_match(search, origin, box), roi=list(roi))

    # Two labels assigned to one detection cannot supply independent evidence.
    duplicates = set()
    for (a, left), (b, right) in combinations(matches.items(), 2):
        if left["x"] is None or right["x"] is None:
            continue
        if all(
            abs(left[axis] - right[axis]) * size[i]
            <= min(rois[m][i + 2] - rois[m][i] for m in (a, b)) / 8
            for i, axis in enumerate(("x", "y"))
        ):
            duplicates.update((a, b))
    for mark in duplicates:
        matches[mark].update(
            status="ambiguous", x=None, y=None, scale=None, reason="shared_peak"
        )
    found = {
        name: item["x"] for name, item in matches.items() if item["status"] == "visible"
    }
    status = (
        "OBSERVED"
        if len(found) == len(rois)
        else "PARTIAL"
        if found
        else "NOT_EVALUATED"
    )
    return dict(
        status=status,
        image_sha256=hashlib.sha256(image).hexdigest(),
        source_sha256=hashlib.sha256(source).hexdigest(),
        width_px=target.width,
        height_px=target.height,
        source_width_px=origin.width,
        source_height_px=origin.height,
        search_size=list(search.size) if search else None,
        roi_size=list(size),
        matches=matches,
        observations=found,
    )
