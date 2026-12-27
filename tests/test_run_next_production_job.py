import importlib.util
import json


def _worker_module():
    spec = importlib.util.spec_from_file_location(
        "run_next_production_job",
        "scripts/run_next_production_job.py",
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_worker_is_idempotent_when_queue_is_empty(tmp_path):
    worker = _worker_module()
    queue = tmp_path / "queue.json"
    job_input = tmp_path / "job.json"
    output = tmp_path / "worker-output.json"
    job_input.write_text("{}", encoding="utf-8")

    assert worker.run_next_job(queue_path=queue, job_input_path=job_input, output_path=output) == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["status"] == "no_op"


def test_worker_persists_unhandled_route_failure(tmp_path):
    worker = _worker_module()
    queue = tmp_path / "queue.json"
    queue.write_text(json.dumps({
        "active_job_id": "job-1",
        "jobs": [{
            "job_id": "job-1",
            "direction": "city",
            "action": "run_agent_repair",
            "status": "queued",
        }],
    }), encoding="utf-8")
    job_input = tmp_path / "job.json"
    job_input.write_text(json.dumps({"job_id": "job-1"}), encoding="utf-8")
    output = tmp_path / "worker-output.json"

    assert worker.run_next_job(queue_path=queue, job_input_path=job_input, output_path=output) == 2
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["status"] == "failed"
    queue_payload = json.loads(queue.read_text(encoding="utf-8"))
    assert queue_payload["jobs"][0]["status"] == "failed"
    assert "no local media handler" in queue_payload["jobs"][0]["error"]
