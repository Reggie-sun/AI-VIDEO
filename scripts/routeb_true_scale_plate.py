#!/usr/bin/env python3
"""Build deterministic offline Route B true-scale reference plates.

Only two exact v5 references are read here. The opening plate is retained from
rb_01. The closing plate is derived from the same opening pixels with a fixed
OpenCV inpaint mask that removes the elder while protecting the yellow slipper
pair. rb_03 is used as the true-scale authority for a normalized slipper-bbox
measurement and is never used as a Provider input.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Iterable, Sequence

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[1]
RUN_DIR = REPO / "runs" / "city-clean-two-routeB-spatial-v6"
REF_DIR = REPO / "runs" / "city-clean-two-routeB-spatial-v5" / "refs"
OUT_DIR = RUN_DIR / "refs"

OPEN_SOURCE = REF_DIR / "rb_01_open_grounded_crouch.jpg"
AUTHORITY_SOURCE = REF_DIR / "rb_03_shot1b_open_f24.png"
OPEN_OUT = OUT_DIR / "true_scale_opening_plate.png"
CLOSE_OUT = OUT_DIR / "true_scale_closing_plate.png"
BINDINGS_OUT = RUN_DIR / "plate-bindings.json"
MEASUREMENTS_OUT = RUN_DIR / "plate-measurements.json"

OPEN_SHA = "dc0bf912971fc87f807542d3bf6ffe76c24a02f4fdf133f39f5602eebfaa6a64"
AUTHORITY_SHA = "0a6bd5d3c86cd7cd02008e19b09e7d3c15615743a6f4d93ce8879bfda26355af"

# Source-pixel boxes are fixed, half-open xyxy coordinates. They come from the
# read-only v5 measurement pass and are intentionally kept in the receipt.
SLIPPER_BBOX_OPEN = (580, 370, 914, 549)
FATHER_SHOE_PAIR_BBOX = (860, 410, 1176, 586)
AUTHORITY_SLIPPER_BBOX = (572, 204, 776, 284)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def area(box: Sequence[int]) -> int:
    x0, y0, x1, y1 = box
    return (x1 - x0) * (y1 - y0)


def pct(value: int, total: int) -> float:
    return round(value * 100.0 / total, 8)


def polygon(mask: np.ndarray, points: Iterable[tuple[int, int]]) -> None:
    cv2.fillPoly(mask, [np.asarray(tuple(points), dtype=np.int32)], 255)


def build_person_mask(shape: tuple[int, int, int], rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return (person mask, protected slipper mask).

    The polygons deliberately cover the visible head, sweater, trousers, brown
    shoes, sleeves, and hands. The pair silhouette is carved from the broad body
    mask. Hand pixels that are not yellow remain removable inside the pair area.
    """
    height, width = shape[:2]
    mask = np.zeros((height, width), dtype=np.uint8)
    pair = np.zeros((height, width), dtype=np.uint8)

    # Two outer slipper silhouettes, used only as a protection envelope.
    polygon(pair, [
        (580, 457), (582, 442), (590, 427), (605, 414), (628, 398),
        (654, 383), (679, 373), (704, 370), (730, 374), (755, 382),
        (780, 393), (807, 405), (835, 419), (856, 433), (868, 447),
        (870, 460), (862, 472), (846, 482), (823, 489), (796, 493),
        (764, 494), (730, 492), (696, 488), (663, 483), (631, 477),
        (603, 469), (587, 462),
    ])
    polygon(pair, [
        (620, 517), (624, 500), (635, 484), (654, 470), (678, 459),
        (704, 450), (732, 444), (760, 443), (789, 447), (817, 456),
        (844, 468), (867, 481), (888, 495), (902, 509), (908, 522),
        (905, 535), (894, 545), (875, 552), (850, 557), (821, 559),
        (789, 558), (758, 555), (727, 551), (697, 546), (670, 540),
        (647, 532), (630, 525),
    ])

    # Visible elder silhouette. These are conservative hand-traced masks. The
    # broad torso/leg regions are kept separate from the slipper envelope below.
    polygon(mask, [
        (820, 0), (1015, 0), (1080, 8), (1150, 20), (1210, 65),
        (1245, 130), (1260, 210), (1265, 260), (1245, 300), (1205, 330),
        (1150, 350), (1080, 345), (1030, 310), (990, 270), (950, 220),
        (900, 180), (850, 150), (810, 100),
    ])
    polygon(mask, [
        (838, 105), (875, 145), (840, 190), (805, 230), (775, 280),
        (755, 325), (735, 348), (715, 348), (700, 335), (707, 305),
        (722, 270), (735, 230), (755, 190), (780, 150), (810, 120),
    ])
    polygon(mask, [
        (1060, 70), (1105, 130), (1060, 175), (1020, 215), (980, 260),
        (945, 305), (905, 350), (870, 390), (840, 395), (820, 375),
        (815, 350), (840, 320), (875, 280), (900, 230), (940, 180),
        (980, 130), (1020, 85),
    ])
    polygon(mask, [
        (850, 205), (960, 205), (1010, 245), (1022, 300), (1005, 355),
        (985, 395), (1020, 435), (1028, 495), (1000, 515), (955, 500),
        (925, 470), (900, 430), (850, 405), (810, 350), (800, 290),
    ])
    polygon(mask, [
        (1080, 245), (1215, 245), (1255, 275), (1255, 330), (1215, 380),
        (1185, 420), (1182, 490), (1170, 540), (1145, 575), (1105, 585),
        (1060, 560), (1045, 520), (1055, 460), (1065, 390), (1040, 320),
    ])
    # Hands are explicit so hand pixels on the pair can be removed below.
    hand_mask = np.zeros_like(mask)
    polygon(hand_mask, [
        (707, 310), (738, 316), (750, 345), (738, 380), (735, 407),
        (720, 427), (700, 415), (693, 390), (687, 365), (695, 338),
    ])
    polygon(hand_mask, [
        (775, 360), (815, 360), (850, 380), (870, 412), (850, 450),
        (820, 470), (795, 460), (770, 435), (758, 410),
    ])

    # Keep the slipper object intact except where hands physically overlap it.
    # The full hand mask is intentional. It avoids leaving skin-colored hand
    # remnants in the closing plate, while the pair envelope protects the larger
    # slipper bodies from the broad torso/leg mask.
    mask[pair > 0] = 0
    mask = cv2.bitwise_or(mask, hand_mask)
    return mask, pair


def write_png(path: Path, bgr: np.ndarray) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, encoded = cv2.imencode(".png", bgr, [cv2.IMWRITE_PNG_COMPRESSION, 9])
    if not ok:
        raise RuntimeError(f"could not encode {path}")
    path.write_bytes(encoded.tobytes())
    return sha256_file(path)


def main() -> None:
    for path, expected in ((OPEN_SOURCE, OPEN_SHA), (AUTHORITY_SOURCE, AUTHORITY_SHA)):
        actual = sha256_file(path)
        if actual != expected:
            raise RuntimeError(f"source SHA mismatch for {path.name}: {actual}")

    open_bgr = cv2.imread(str(OPEN_SOURCE), cv2.IMREAD_COLOR)
    authority_bgr = cv2.imread(str(AUTHORITY_SOURCE), cv2.IMREAD_COLOR)
    if open_bgr is None or authority_bgr is None:
        raise RuntimeError("source decode failed")
    open_height, open_width = open_bgr.shape[:2]
    authority_height, authority_width = authority_bgr.shape[:2]
    if (open_width, open_height) != (1344, 756):
        raise RuntimeError(f"unexpected rb_01 dimensions {(open_width, open_height)}")
    if (authority_width, authority_height) != (854, 480):
        raise RuntimeError(f"unexpected rb_03 dimensions {(authority_width, authority_height)}")

    # Opening intentionally remains the exact rb_01 pixel composition.
    opening_sha = write_png(OPEN_OUT, open_bgr)

    rgb_open = cv2.cvtColor(open_bgr, cv2.COLOR_BGR2RGB)
    person_mask, protected_pair = build_person_mask(open_bgr.shape, rgb_open)
    # A 5px Telea pass is deterministic and local. It is a diagnostic plate,
    # so mask coverage and inpaint limitations are recorded below.
    closing_bgr = cv2.inpaint(open_bgr, person_mask, 5, cv2.INPAINT_TELEA)
    # Restore the source slipper pixels everywhere inside the envelope except
    # the two hand-overlap polygons. This keeps the prop identical in both
    # plates while still removing visible skin where the hands cross it.
    hand_only = np.zeros_like(person_mask)
    polygon(hand_only, [
        (707, 310), (738, 316), (750, 345), (738, 380), (735, 407),
        (720, 427), (700, 415), (693, 390), (687, 365), (695, 338),
    ])
    polygon(hand_only, [
        (775, 360), (815, 360), (850, 380), (870, 412), (850, 450),
        (820, 470), (795, 460), (770, 435), (758, 410),
    ])
    restore_pair = cv2.bitwise_and(protected_pair, cv2.bitwise_not(hand_only))
    closing_bgr[restore_pair > 0] = open_bgr[restore_pair > 0]
    closing_sha = write_png(CLOSE_OUT, closing_bgr)

    total_open = open_width * open_height
    total_authority = authority_width * authority_height
    source_records = {
        "rb_01_open_grounded_crouch": {
            "path": "runs/city-clean-two-routeB-spatial-v5/refs/rb_01_open_grounded_crouch.jpg",
            "sha256": OPEN_SHA,
            "role": "opening_plate_source_and_shared_geometry",
            "dimensions_px": [open_width, open_height],
        },
        "rb_03_shot1b_open_f24": {
            "path": "runs/city-clean-two-routeB-spatial-v5/refs/rb_03_shot1b_open_f24.png",
            "sha256": AUTHORITY_SHA,
            "role": "true_scale_authority_only",
            "dimensions_px": [authority_width, authority_height],
        },
    }
    opening_record = {
        "path": "runs/city-clean-two-routeB-spatial-v6/refs/true_scale_opening_plate.png",
        "sha256": opening_sha,
        "dimensions_px": [open_width, open_height],
        "operation": "deterministic PNG encode of exact rb_01 pixels, no resize, no mask",
    }
    closing_record = {
        "path": "runs/city-clean-two-routeB-spatial-v6/refs/true_scale_closing_plate.png",
        "sha256": closing_sha,
        "dimensions_px": [open_width, open_height],
        "operation": "copy rb_01 then cv2.INPAINT_TELEA radius=5 over fixed elder mask; restore source slipper envelope outside hand-overlap polygons",
    }
    bindings = {
        "schema_version": "routeB-v6-true-scale-plate-bindings/1",
        "candidate_id": "city-clean-two-routeB-spatial-v6",
        "provider_submission": "FORBIDDEN",
        "sources": source_records,
        "outputs": {"opening": opening_record, "closing": closing_record},
        "shared_plate_contract": {
            "same_dimensions": opening_record["dimensions_px"] == closing_record["dimensions_px"],
            "same_slipper_bbox_xyxy": list(SLIPPER_BBOX_OPEN),
            "same_slipper_scale_basis": "both plates use the rb_01 slipper pixels; rb_03 supplies authority measurement only",
        },
        "operations": [
            "verify exact rb_01 and rb_03 SHA-256 before decode",
            "write opening from rb_01 unchanged as PNG",
            "build fixed elder mask from hand-traced polygons, carve the slipper pair envelope",
            "inpaint closing with OpenCV Telea radius 5",
            "write both PNGs with deterministic PNG compression level 9",
        ],
        "mask_inpaint_risks": [
            "Large contiguous elder mask has no complete background donor in rb_01 and may leave texture smearing or geometry seams.",
            "The hand-traced polygon can under-mask fingers or over-mask adjacent terrazzo near the slipper pair.",
            "The protected slipper envelope preserves same-scale pixels but does not prove semantic segmentation of every sole/lining pixel.",
            "This is an offline diagnostic plate and does not authorize Provider submission or visual acceptance.",
        ],
    }
    BINDINGS_OUT.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n")

    measurements = {
        "schema_version": "routeB-v6-true-scale-plate-measurements/1",
        "authority": "offline_diagnostic_only",
        "bbox_coordinate_convention": "source and output pixels, xyxy half-open",
        "source_sha256": {"rb_01_open_grounded_crouch": OPEN_SHA, "rb_03_shot1b_open_f24": AUTHORITY_SHA},
        "output_sha256": {"opening": opening_sha, "closing": closing_sha},
        "frames": {
            "opening": {
                "path": opening_record["path"],
                "dimensions_px": [open_width, open_height],
                "slipper_bbox_xyxy": list(SLIPPER_BBOX_OPEN),
                "slipper_bbox_area_px": area(SLIPPER_BBOX_OPEN),
                "slipper_bbox_area_pct": pct(area(SLIPPER_BBOX_OPEN), total_open),
                "father_shoe_pair_bbox_xyxy": list(FATHER_SHOE_PAIR_BBOX),
                "father_shoe_pair_bbox_area_px": area(FATHER_SHOE_PAIR_BBOX),
                "father_shoe_pair_bbox_area_pct": pct(area(FATHER_SHOE_PAIR_BBOX), total_open),
                "elder_mask_px": int(np.count_nonzero(person_mask)),
                "elder_mask_pct": pct(int(np.count_nonzero(person_mask)), total_open),
            },
            "closing": {
                "path": closing_record["path"],
                "dimensions_px": [open_width, open_height],
                "slipper_bbox_xyxy": list(SLIPPER_BBOX_OPEN),
                "slipper_bbox_area_px": area(SLIPPER_BBOX_OPEN),
                "slipper_bbox_area_pct": pct(area(SLIPPER_BBOX_OPEN), total_open),
                "father_shoe_pair_bbox_xyxy": None,
                "father_shoe_pair_bbox_area_px": 0,
                "father_shoe_pair_bbox_area_pct": 0.0,
                "elder_mask_px": int(np.count_nonzero(person_mask)),
                "elder_mask_pct": pct(int(np.count_nonzero(person_mask)), total_open),
            },
            "rb_03_authority": {
                "path": "runs/city-clean-two-routeB-spatial-v5/refs/rb_03_shot1b_open_f24.png",
                "dimensions_px": [authority_width, authority_height],
                "slipper_bbox_xyxy": list(AUTHORITY_SLIPPER_BBOX),
                "slipper_bbox_area_px": area(AUTHORITY_SLIPPER_BBOX),
                "slipper_bbox_area_pct": pct(area(AUTHORITY_SLIPPER_BBOX), total_authority),
                "measurement_method": "fixed RGB proxy component bbox from v5 authority pass",
            },
        },
        "scale_check": {
            "opening_slipper_width_norm": round((SLIPPER_BBOX_OPEN[2] - SLIPPER_BBOX_OPEN[0]) / open_width, 8),
            "authority_slipper_width_norm": round((AUTHORITY_SLIPPER_BBOX[2] - AUTHORITY_SLIPPER_BBOX[0]) / authority_width, 8),
            "width_ratio_open_to_authority": round(((SLIPPER_BBOX_OPEN[2] - SLIPPER_BBOX_OPEN[0]) / open_width) / ((AUTHORITY_SLIPPER_BBOX[2] - AUTHORITY_SLIPPER_BBOX[0]) / authority_width), 8),
            "basis": "same rb_01 slipper pixels are retained in opening and closing; authority is recorded for comparison, not composited",
        },
        "mask": {
            "protected_slipper_envelope_px": int(np.count_nonzero(protected_pair)),
            "inpaint_method": "cv2.inpaint INPAINT_TELEA radius=5; restore protected slipper envelope outside hand-overlap polygons",
            "risk_status": "REVIEW_REQUIRED",
        },
    }
    MEASUREMENTS_OUT.write_text(json.dumps(measurements, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({
        "opening_sha256": opening_sha,
        "closing_sha256": closing_sha,
        "opening_dimensions": [open_width, open_height],
        "closing_dimensions": [open_width, open_height],
        "slipper_bbox": list(SLIPPER_BBOX_OPEN),
        "father_shoe_pair_bbox": list(FATHER_SHOE_PAIR_BBOX),
        "elder_mask_px": int(np.count_nonzero(person_mask)),
        "authority_slipper_bbox": list(AUTHORITY_SLIPPER_BBOX),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
