#!/usr/bin/env python3
"""Consume one persistent production-queue job without hiding failures.

The deterministic route is intentionally the only media executor here. It
renders the exact plan, runs the assembled blind GMI gate, extracts technical
motion evidence, and routes the resulting candidate back through the control
plane. Provider generation remains an explicit owner outside this worker.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from ai_video.production.auto_production_control_plane import AutoProductionInput
from ai_video.production.continuous_production_orchestrator import (
    ProductionQueueItem,
    append_continuation,
    claim_next_job,
    plan_continuation,
    record_job_result,
    requeue_running_jobs,
)
from ai_video.production.motion_evidence import extract_motion_evidence


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected a JSON object at {path}")
    return payload


def _resolve_job_path(job_input: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (job_input.parent / path)


def _job_attempt(job: dict[str, Any]) -> int:
    value = job.get("attempt")
    if value is not None:
        return int(value)
    suffix = str(job.get("job_id", "")).rsplit(":", 1)[-1]
    return int(suffix) if suffix.isdigit() else 1


def _run(command: list[str]) -> None:
    subprocess.run(command, check=True, cwd=REPO_ROOT)


def _route_candidate(
    *,
    job: dict[str, Any],
    job_input: Path,
    state_path: Path,
    review_path: Path,
    video_path: Path,
) -> tuple[dict[str, Any], Any]:
    state = _read_json(state_path)
    review = _read_json(review_path)
    candidate_payload = dict(state)
    candidate_payload.update({
        "artifact_sha256": _sha256(video_path),
        "required_review_scope": "assembled",
        "gmi_review": review,
        "motion_evidence": extract_motion_evidence(video_path).evidence.model_dump(mode="json"),
        "require_motion_evidence": True,
    })
    candidate = AutoProductionInput.model_validate(candidate_payload)
    item = ProductionQueueItem(
        job_id=str(job["job_id"]),
        direction=str(job.get("direction", "unspecified")),
        attempt=_job_attempt(job),
        candidate=candidate,
    )
    return candidate_payload, plan_continuation(item)


def run_next_job(*, queue_path: Path, job_input_path: Path, output_path: Path, recover_running: bool = False) -> int:
    if recover_running:
        requeue_running_jobs(queue_path)
    queue_state, job = claim_next_job(queue_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if job is None:
        output_path.write_text(
            json.dumps({"status": "no_op", "queue": queue_state.model_dump(mode="json")}, ensure_ascii=False, indent=2)
            + "\n",
            encoding="utf-8",
        )
        return 0

    job_id = str(job["job_id"])
    result: dict[str, Any] = {"job_id": job_id, "status": "running"}
    try:
        specification = _read_json(job_input_path)
        if specification.get("job_id", job_id) != job_id:
            raise ValueError(
                f"job input belongs to {specification.get('job_id')!r}, claimed {job_id!r}"
            )
        action = str(job.get("action", ""))
        if action != "run_deterministic_pipeline":
            raise RuntimeError(
                f"no local media handler for queue action {action!r}; provider repair must be explicit"
            )
        required = ("plan_json", "state_json", "video_output", "decision_output")
        missing = [key for key in required if not specification.get(key)]
        if missing:
            raise ValueError(f"deterministic job input missing {', '.join(missing)}")

        plan_path = _resolve_job_path(job_input_path, str(specification["plan_json"]))
        state_path = _resolve_job_path(job_input_path, str(specification["state_json"]))
        video_path = _resolve_job_path(job_input_path, str(specification["video_output"]))
        decision_path = _resolve_job_path(job_input_path, str(specification["decision_output"]))
        review_value = specification.get("review_json")
        review_path = _resolve_job_path(job_input_path, str(review_value)) if review_value else decision_path.with_name(decision_path.stem + ".gmi.json")
        if video_path.exists():
            raise FileExistsError(f"refusing to overwrite existing exact video {video_path}")

        _run([
            sys.executable,
            str(REPO_ROOT / "scripts/execute_deterministic_pipeline.py"),
            str(plan_path),
            "--output", str(video_path),
        ])
        gate_command = [
            sys.executable,
            str(REPO_ROOT / "scripts/run_assembled_gmi_gate.py"),
            str(video_path),
            str(state_path),
            "--output", str(decision_path),
        ]
        if review_value:
            gate_command.extend(["--review-json", str(review_path)])
        _run(gate_command)
        decision = _read_json(decision_path)
        candidate_payload, continuation = _route_candidate(
            job=job,
            job_input=job_input_path,
            state_path=state_path,
            review_path=review_path,
            video_path=video_path,
        )
        result.update({
            "video": str(video_path),
            "artifact_sha256": candidate_payload["artifact_sha256"],
            "decision": continuation.decision.model_dump(mode="json"),
            "assembled_gate": decision,
            "review": str(review_path),
        })
        if continuation.action == "send_to_user_review":
            result["status"] = "awaiting_user_review"
            queue_state = record_job_result(
                queue_path,
                job_id,
                status="awaiting_user_review",
                result=result,
            )
        else:
            result["status"] = "completed_and_routed"
            queue_state = record_job_result(
                queue_path,
                job_id,
                status="completed",
                result=result,
            )
            queue_state = append_continuation(queue_path, continuation)
        result["queue"] = queue_state.model_dump(mode="json")
        output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        result.update({"status": "failed", "error": error})
        try:
            queue_state = record_job_result(queue_path, job_id, status="failed", result=result, error=error)
            result["queue"] = queue_state.model_dump(mode="json")
        except Exception as queue_exc:
            result["queue_error"] = f"{type(queue_exc).__name__}: {queue_exc}"
        output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--job-input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--recover-running",
        action="store_true",
        help="explicitly requeue jobs left running by an interrupted worker",
    )
    args = parser.parse_args()
    return run_next_job(
        queue_path=args.queue,
        job_input_path=args.job_input,
        output_path=args.output,
        recover_running=args.recover_running,
    )


if __name__ == "__main__":
    raise SystemExit(main())
