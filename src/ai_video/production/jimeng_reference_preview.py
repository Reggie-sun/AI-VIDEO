"""Observe one multimodal selection, without making a new execution decision."""
from hashlib import sha256

from ai_video.production.hashing import canonical_sha256
from ai_video.production.video_reference_controls import video_reference_control_report


_UNKNOWN = "NOT_EVALUATED"


def reference_rows_sha256(rows):
    """Keep the core comparison separate from optional captions and review notes."""
    fields = ("index", "kind", "asset_id", "sha256", "size_bytes", "markers", "native_role", "native_path")
    return canonical_sha256({"references": [{key: row.get(key) for key in fields} for row in rows]})


def compare_jimeng_references(*, request, expected_prompt, expected_inputs, materials, payloads,
                              requirement=None):
    """Compare preflight, resolved request, dispatch rows and already-read bytes.

    The caller supplies snapshots, never a transport, mutable path or a permit.
    A missing evidence source is unknown. A missing item in an observed source
    is an explicit mismatch. Neither verdict says anything about model quality.
    """
    preview = video_reference_control_report(request=request, requirement=requirement)
    refs = preview["references"]
    if not refs or any("native_index" not in ref for ref in refs):
        raise ValueError("Expected a Jimeng multimodal narrative request.")

    if request.media_bindings:
        raise ValueError("Mixed-media slots are available in the control report; image comparison is unsupported.")

    differences = []
    missing = [key for key, value in (("prompt", expected_prompt), ("inputs", expected_inputs),
               ("materials", materials), ("bytes", payloads)) if value is None]

    def compare(index, field, expected, actual):
        if expected != actual or type(expected) is not type(actual):
            if actual is None:
                missing.append(f"{field}[{index}]")
            differences.append(dict(index=index, field=field, expected=expected, actual=actual))

    prompt_digest = sha256(request.prompt_text.encode()).hexdigest()
    if expected_prompt is not None:
        compare(None, "prompt.sha256", sha256(expected_prompt.encode()).hexdigest(), prompt_digest)
    references = []
    for ref in refs:
        index = ref["native_index"]
        item = dict(index=index, kind=ref["kind"], asset_id=ref["asset_id"],
                    sha256=ref["asset_sha256"], size_bytes=ref["size_bytes"])
        references.append({**item, "markers": ref["markers"], "native_role": ref["native_role"],
                           "native_path": ref["native_path"]})
        for source, rows, fields in (("inputs", expected_inputs, ("asset_id", "sha256")),
                                     ("materials", materials, tuple(item))):
            if rows is None:
                continue
            if index >= len(rows):
                compare(index, source, item["asset_id"], None)
                continue
            for field in fields:
                compare(index, f"{source}.{field}", item[field], rows[index].get(field))
        if payloads is not None:
            raw = payloads.get(item["asset_id"])
            compare(index, "bytes.sha256", item["sha256"], sha256(raw).hexdigest() if raw is not None else None)
            compare(index, "bytes.size_bytes", item["size_bytes"], len(raw) if raw is not None else None)

    for source, rows in (("inputs", expected_inputs), ("materials", materials)):
        if rows is not None:
            for index in range(len(refs), len(rows)):
                compare(index, source, None, rows[index].get("asset_id") or "unexpected")
    return {
        "schema_version": "jimeng-reference-comparison/1",
        "mapping": "FAIL" if differences else _UNKNOWN if missing else "PASS",
        "evidence": _UNKNOWN if missing else "PASS",
        "missing_sources": missing, "differences": differences,
        "references": references, "references_sha256": reference_rows_sha256(references),
        "prompt_sha256": prompt_digest,
        "quality": _UNKNOWN, "approval": _UNKNOWN,
    }
