"""Explain a prepared request's bindings without resolving media or authorizing effects."""

from collections import Counter


_UNKNOWN = "NOT_EVALUATED"
_KIND = {"first_frame": "image", "last_frame": "image", "reference": "image",
         "reference_video": "video", "reference_audio": "audio"}


def _binding_rows(planned, actual):
    """Keep every position. An asset can serve several needs, or two different frame roles."""
    remaining = dict(enumerate(actual or ()))
    counts = Counter(item["asset_id"] for item in planned)
    for index, item in enumerate(planned):
        asset_id, role = item["asset_id"], item["native_role"]
        row = {"planned_index": index, "actual_index": None, "asset_id": asset_id,
               "planned_sha256": item["sha256"], "planned_role": role, "need_ids": item["need_ids"]}
        if actual is None:
            yield {**row, "status": _UNKNOWN}
            continue
        candidates = [i for i, ref in remaining.items() if ref["asset_id"] == asset_id]
        if counts[asset_id] > 1 or len(candidates) > 1:
            candidates = [i for i in candidates if remaining[i]["role"] == role]
        if len(candidates) != 1:
            yield {**row, "status": "MISSING" if not candidates else "AMBIGUOUS"}
            continue
        position = candidates[0]
        ref = remaining.pop(position)
        # Images omit kind in the request contract. Video and audio must supply it.
        kind = ref.get("kind", "image")
        changes = []
        if ref["role"] != role:
            changes.append("role")
        if ref["asset_sha256"] != item["sha256"]:
            changes.append("sha256")
        if ref["mime_type"] != item["mime_type"]:
            changes.append("mime_type")
        if kind != _KIND.get(ref["role"]) or not ref["mime_type"].startswith(f"{kind}/"):
            changes.append("kind")
        status = "MISMATCH" if changes else "MATCHED"
        if index != position:
            if not changes:
                status = "REORDERED"
            changes.append("order")
        yield {**row, "actual_index": position, "actual_role": ref["role"],
               "actual_sha256": ref["asset_sha256"], "kind": kind, "status": status,
               "changes": changes}
    for position, ref in remaining.items():
        yield {"planned_index": None, "actual_index": position, "asset_id": ref["asset_id"],
               "actual_role": ref["role"], "actual_sha256": ref["asset_sha256"],
               "kind": ref.get("kind", "image"), "status": "UNPLANNED", "need_ids": []}


def _expressed_duties(need, binding, objectives):
    """Use the existing compiler checks and semantic-to-native joins, never prompt keywords."""
    camera = need["role"] == "camera_path"
    for objective in objectives:
        if objective["input_coverage"] != "EXPRESSED_INPUT_ONLY":
            continue
        for duty in objective["reference_duties"]:
            if camera:
                if duty["purpose"] != "camera" or duty["scope_text"] != need["purpose"]:
                    continue
            elif duty["purpose"] not in {"motion", "whitebox"}:
                continue
            if any(ref["asset_id"] == binding["asset_id"]
                   and ref["asset_sha256"] == binding["actual_sha256"]
                   and ref["native_role"] == "reference_video" and ref["kind"] == "video"
                   for ref in duty["native_bindings"]):
                yield objective["requirement_id"]
                break


def _motion_references(needs, rows, compiled, objectives):
    # The planner reserves auto:motion for subject action only with a separate camera path.
    has_path = any(need["role"] == "camera_path" for need in needs)
    for need in needs:
        if need["role"] not in {"camera_path", "motion_camera_video"}:
            continue
        duty = ("camera_motion" if need["role"] == "camera_path" else
                "subject_motion" if has_path else "unspecified_motion")
        matches = [row for row in rows if need["need_id"] in row["need_ids"]
                   and row["status"] in {"MATCHED", "REORDERED"}
                   and row["actual_role"] == "reference_video"]
        index, expressions = None, []
        if need["mechanism"] == "review_only":
            status = "REVIEW_ONLY"
        elif not compiled:
            status = _UNKNOWN
        elif len(matches) != 1:
            status = "UNBOUND" if not matches else "AMBIGUOUS"
        else:
            status = "VIDEO_BOUND"
            index = matches[0]["actual_index"]
            expressions = list(_expressed_duties(need, matches[0], objectives))
        yield {"need_id": need["need_id"], "duty": duty, "priority": need["priority"],
               "binding_status": status, "actual_index": index,
               "expressed_requirement_ids": expressions}


def reference_delivery_report(planning, *, objectives=()):
    """Compare the two existing ordered input lists. Indices address those lists directly."""
    report = {"scope": "COMPILED_REQUEST_ONLY", "binding_status": _UNKNOWN, "bindings": [],
              "motion_references": [], "submission": _UNKNOWN, "actual_quality": _UNKNOWN}
    if planning == _UNKNOWN:
        return report
    actual = planning["actual_model_inputs"]
    compiled = actual != _UNKNOWN
    rows = list(_binding_rows(planning["planned_model_inputs"], actual if compiled else None))
    report["bindings"] = rows
    report["motion_references"] = list(_motion_references(planning["needs"], rows, compiled, objectives))
    if compiled:
        statuses = {row["status"] for row in rows}
        if not statuses:
            report["binding_status"] = "NO_MEDIA"
        elif statuses - {"MATCHED", "REORDERED"}:
            report["binding_status"] = "MISMATCH"
        else:
            report["binding_status"] = "REORDERED" if "REORDERED" in statuses else "MATCHED"
    return report
