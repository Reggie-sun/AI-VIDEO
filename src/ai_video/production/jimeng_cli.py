"""Official dreamina-canvas CLI transport for Jimeng Seedance generation.

No browser/CDP session, raw HTTP call, or persisted token/PII lives here.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import uuid
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, BinaryIO

from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production.jimeng_contracts import (
    JIMENG_CLI_SECRET_ID, JimengMaterial, JimengProfile, JimengSubmitNotDispatched,
)
from ai_video.production.jimeng_models import JIMENG_MODEL_SPECS

CLI_BINARY = "dreamina-canvas"
_MARKER = re.compile(r"\{\{(image|audio|video):([0-9]+)\}\}")
_ANY_MARKER = re.compile(r"\{\{[^{}]*\}\}")
_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_RESOURCE_ID_RE = re.compile(r"^(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|resource_[0-9]+(?:-[0-9]+)?)$")
_STRIP_KEYS = frozenset({
    "creditconfirmationtoken", "credit_confirmation_token", "credittoken",
    "userid", "user_id", "displayname", "display_name",
    "requestid", "request_id", "invocationid", "invocation_id",
    "consumptionsubject", "consumption_subject",
    "downloadurl", "download_url", "signedurl", "signed_url",
    "accesstoken", "access_token", "token", "cookie", "cookies",
    "authorization", "coverurl", "cover_url", "thumbnailurl", "thumbnail_url",
    "playurl", "play_url", "previewurl", "preview_url", "url",
})
_MIME_SUFFIX = {
    "image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp",
    "audio/wav": ".wav", "audio/mpeg": ".mp3", "audio/mp4": ".m4a",
    "video/mp4": ".mp4", "video/quicktime": ".mov",
}
_CLI_MODE = {
    "text_to_video": "t2v",
    "first_frame": "first_last_frame",
    "first_last_frame": "first_last_frame",
    "multimodal": "m2v",
}
_PROVEN_CLI_STATES = frozenset({"pending", "running", "succeeded", "failed"})

CliRunner = Callable[[tuple[str, ...], float], tuple[int, str, str]]


def _fail(code: ErrorCode, message: str) -> AiVideoError:
    return AiVideoError(code=code, user_message=message, retryable=False)


def _default_runner(argv: tuple[str, ...], timeout_seconds: float) -> tuple[int, str, str]:
    proc = subprocess.run(
        list(argv), capture_output=True, text=True, timeout=timeout_seconds, check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


def sanitize_cli_node_show(data: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively remove PII, tokens, request IDs, and signed URLs."""

    def _clean(value: Any) -> Any:
        if isinstance(value, Mapping):
            out: dict[str, Any] = {}
            for key, item in value.items():
                if not isinstance(key, str) or key.lower() in _STRIP_KEYS:
                    continue
                if isinstance(item, str) and item.startswith(("http://", "https://")):
                    continue
                out[key] = _clean(item)
            return out
        if isinstance(value, list):
            return [_clean(item) for item in value]
        if isinstance(value, tuple):
            return [_clean(item) for item in value]
        return value

    cleaned = _clean(data)
    if not isinstance(cleaned, dict):
        raise _fail(ErrorCode.VIDEO_PROVIDER_FAILED, "Jimeng CLI node show payload is invalid.")
    return cleaned


def translate_prompt_to_cli(
    prompt: str, materials: tuple[JimengMaterial, ...], *, input_mode: str,
) -> tuple[str, list[str]]:
    """Convert canonical {{kind:N}} markers into CLI {{res:<id>}} and --ref list."""

    if input_mode == "text_to_video":
        if materials or _ANY_MARKER.search(prompt):
            raise _fail(ErrorCode.VIDEO_REQUEST_INVALID,
                        "Jimeng CLI text_to_video rejects reference materials and markers.")
        return prompt, []
    if input_mode in {"first_frame", "first_last_frame"}:
        if _ANY_MARKER.search(prompt):
            raise _fail(ErrorCode.VIDEO_REQUEST_INVALID,
                        "Jimeng CLI frame modes reject multimodal markers.")
        expected = ("first_frame",) if input_mode == "first_frame" else ("first_frame", "last_frame")
        if tuple(m.image_role for m in materials) != expected:
            raise _fail(ErrorCode.VIDEO_REQUEST_INVALID,
                        "Jimeng CLI frame materials do not match endpoint roles.")
        return prompt, [f"res:{m.storage_id}" for m in materials]
    if input_mode != "multimodal":
        raise _fail(ErrorCode.VIDEO_REQUEST_INVALID, "Jimeng CLI input mode is unsupported.")
    used: set[int] = set()
    parts: list[str] = []
    cursor = 0
    for match in _MARKER.finditer(prompt):
        if match.start() > cursor:
            parts.append(prompt[cursor:match.start()])
        kind, idx = match.group(1), int(match.group(2))
        if idx >= len(materials) or materials[idx].kind != kind:
            raise _fail(ErrorCode.VIDEO_REQUEST_INVALID,
                        "Jimeng CLI marker does not match native material index.")
        parts.append(f"{{{{res:{materials[idx].storage_id}}}}}")
        used.add(idx)
        cursor = match.end()
    if cursor < len(prompt):
        parts.append(prompt[cursor:])
    stripped = re.sub(r"\{\{res:[^}]+\}\}", "", "".join(parts))
    if _ANY_MARKER.search(stripped):
        raise _fail(ErrorCode.VIDEO_REQUEST_INVALID, "Jimeng CLI prompt contains an invalid marker.")
    if used != set(range(len(materials))):
        raise _fail(ErrorCode.VIDEO_REQUEST_INVALID,
                    "Jimeng CLI prompt must reference every bound material.")
    return "".join(parts), [f"res:{m.storage_id}" for m in materials]


def cli_video_params(
    *, profile: JimengProfile, prompt: str, materials: tuple[JimengMaterial, ...],
) -> dict[str, object]:
    cli_prompt, refs = translate_prompt_to_cli(prompt, materials, input_mode=profile.input_mode)
    return {
        "transport": "cli",
        "mode": _CLI_MODE[profile.input_mode],
        "prompt": cli_prompt,
        "model": profile.model_id,
        "ratio": profile.aspect_ratio,
        "resolution": profile.resolution,
        "duration": profile.duration_seconds,
        "refs": refs,
    }


class JimengCliTransport:
    """Subprocess wrapper over dreamina-canvas with strict pre-admit safety."""

    transport_kind = "cli"
    secret_reference_id = JIMENG_CLI_SECRET_ID

    def __init__(
        self, *, binary: str = CLI_BINARY, profile_name: str | None = None,
        region: str | None = None, timeout_seconds: float = 120.0,
        runner: CliRunner | None = None, node_title: str | None = None,
        update_id: str | None = None,
    ):
        self._binary = binary
        self._profile_name = profile_name
        self._region = region
        self._timeout_seconds = timeout_seconds
        self._runner = runner or _default_runner
        self._node_title = node_title
        self._update_id = update_id

    def _build_argv(self, *args: str) -> tuple[str, ...]:
        argv = [self._binary, *args, "--format", "json", "--non-interactive"]
        if self._profile_name:
            argv.extend(["--profile", self._profile_name])
        if self._region:
            argv.extend(["--region", self._region])
        return tuple(argv)

    def _invoke(self, *args: str, timeout: float | None = None) -> tuple[int, dict[str, Any]]:
        argv = self._build_argv(*args)
        rc, stdout, _ = self._runner(argv, self._timeout_seconds if timeout is None else timeout)
        try:
            payload = json.loads(stdout)
        except (TypeError, ValueError) as exc:
            raise _fail(ErrorCode.VIDEO_PROVIDER_FAILED,
                        "Jimeng CLI returned non-JSON output.") from exc
        if not isinstance(payload, dict):
            raise _fail(ErrorCode.VIDEO_PROVIDER_FAILED,
                        "Jimeng CLI returned an invalid envelope.")
        return rc, payload

    def verify_account(self, *, profile: JimengProfile) -> None:
        try:
            rc, env = self._invoke("auth", "account")
        except (OSError, subprocess.TimeoutExpired, AiVideoError):
            raise _fail(ErrorCode.VIDEO_PROVIDER_FAILED,
                        "Jimeng CLI account verification failed.") from None
        data = env.get("data")
        user_id = data.get("userId") if isinstance(data, Mapping) else None
        if rc != 0 or env.get("ok") is not True or user_id in (None, ""):
            raise _fail(ErrorCode.VIDEO_PROVIDER_FAILED,
                        "Jimeng CLI account is unavailable or not logged in.")
        digest = hashlib.sha256(str(user_id).encode("utf-8")).hexdigest()
        if digest != profile.account_sha256:
            raise _fail(ErrorCode.VIDEO_PROVIDER_FAILED,
                        "Jimeng CLI signed-in account does not match profile.account_sha256.")

    def upload(self, *, profile: JimengProfile, kind: str, payload: bytes, mime_type: str) -> str:
        if kind not in {"image", "audio", "video"}:
            raise _fail(ErrorCode.VIDEO_REQUEST_INVALID, "Jimeng CLI upload kind is invalid.")
        self.verify_account(profile=profile)
        suffix = _MIME_SUFFIX.get(mime_type, ".bin")
        fd, name = tempfile.mkstemp(prefix="ai-video-jimeng-cli-", suffix=suffix)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            rc, env = self._invoke(
                "resource", "upload", "--file", name, "--type", kind,
                "--project-id", profile.project_id,
            )
            data = env.get("data")
            resource_id = data.get("resourceId") if isinstance(data, Mapping) else None
            if (rc != 0 or env.get("ok") is not True
                    or not isinstance(resource_id, str) or not _RESOURCE_ID_RE.fullmatch(resource_id)):
                raise _fail(ErrorCode.VIDEO_PROVIDER_FAILED,
                            "Jimeng CLI upload returned no valid resourceId.")
            return resource_id
        finally:
            Path(name).unlink(missing_ok=True)

    def submit_cli(
        self, *, profile: JimengProfile, cli_params: Mapping[str, object],
        materials: tuple[JimengMaterial, ...], admit: Callable[[str], None],
    ) -> Mapping[str, object]:
        del materials
        # Pre-admit phase: no generation run has started; failures raise JimengSubmitNotDispatched.
        try:
            self.verify_account(profile=profile)
            create_args = [
                "node", "create", "video",
                "--project-id", profile.project_id,
                "--node-id", profile.node_id,
                "--mode", str(cli_params["mode"]),
                "--model", str(cli_params["model"]),
                "--ratio", str(cli_params["ratio"]),
                "--resolution", str(cli_params["resolution"]),
                "--duration", str(cli_params["duration"]),
                "--prompt", str(cli_params["prompt"]),
            ]
            if self._update_id:
                create_args.extend(["--update-id", self._update_id])
            if self._node_title:
                create_args.extend(["--title", self._node_title])
            for ref in cli_params.get("refs", ()):  # type: ignore[union-attr]
                create_args.extend(["--ref", str(ref)])
            rc, create_env = self._invoke(*create_args)
            if rc != 0 or create_env.get("ok") is not True:
                raise JimengSubmitNotDispatched()
            rc, quote_env = self._invoke(
                "node", "quote", "--project-id", profile.project_id, "--node-id", profile.node_id,
            )
            qdata = quote_env.get("data")
            total = qdata.get("totalMaxCredits") if isinstance(qdata, Mapping) else None
            if (rc != 0 or quote_env.get("ok") is not True
                    or type(total) is not int or total < 0 or total > profile.credit_upper_bound):
                raise JimengSubmitNotDispatched()
            credit_token: str | None = None
            if qdata.get("confirmationRequired") is True:
                rc, conf_env = self._invoke(
                    "node", "confirm", "--project-id", profile.project_id,
                    "--node-id", profile.node_id,
                    "--credit-ceiling", str(profile.credit_upper_bound),
                )
                cdata = conf_env.get("data")
                token = cdata.get("creditConfirmationToken") if isinstance(cdata, Mapping) else None
                if rc != 0 or conf_env.get("ok") is not True or not isinstance(token, str) or not token:
                    raise JimengSubmitNotDispatched()
                credit_token = token
        except JimengSubmitNotDispatched:
            raise
        except Exception:
            raise JimengSubmitNotDispatched() from None

        submit_id = str(uuid.uuid4())
        admit(submit_id)

        run_args = [
            "node", "run", "--project-id", profile.project_id,
            "--node-id", profile.node_id, "--submit-id", submit_id,
        ]
        if credit_token is not None:
            run_args.extend(["--credit-token", credit_token])
            credit_token = None
        try:
            rc, run_env = self._invoke(*run_args)
        except Exception:
            raise _fail(ErrorCode.VIDEO_PROVIDER_OUTCOME_UNKNOWN,
                        "Jimeng CLI run outcome is unknown; query the sealed submit_id and never retry.") from None
        finally:
            del run_args
        data = run_env.get("data")
        items = data.get("items") if isinstance(data, Mapping) else None
        if rc != 0 or run_env.get("ok") is not True or not isinstance(items, list) or len(items) != 1:
            raise _fail(ErrorCode.VIDEO_PROVIDER_OUTCOME_UNKNOWN,
                        "Jimeng CLI run returned no confirmed item; query only.")
        item = items[0]
        if (not isinstance(item, Mapping) or item.get("nodeId") != profile.node_id
                or item.get("submitId") != submit_id or item.get("error") is not None):
            raise _fail(ErrorCode.VIDEO_PROVIDER_OUTCOME_UNKNOWN,
                        "Jimeng CLI run acknowledgement identity mismatch; query only.")
        raw_state = str(item.get("state") or item.get("generationState") or "").lower()
        state = {"accepted": "pending", "queued": "pending", "submitted": "pending"}.get(raw_state, raw_state)
        if state not in _PROVEN_CLI_STATES:
            raise _fail(ErrorCode.VIDEO_PROVIDER_OUTCOME_UNKNOWN,
                        "Jimeng CLI run state is unconfirmed; query only.")
        res_id: str | None = None
        resources = item.get("resources")
        if isinstance(resources, list) and len(resources) == 1 and isinstance(resources[0], Mapping):
            candidate = resources[0].get("resourceId")
            if isinstance(candidate, str) and _UUID_RE.fullmatch(candidate):
                res_id = candidate
        return {"submit_id": submit_id, "resource_id": res_id, "state": state}

    def read_operation(self, *, profile: JimengProfile, submit_id: str) -> dict[str, object]:
        rc, env = self._invoke("operation", "status", submit_id, "--project-id", profile.project_id)
        data = env.get("data")
        if rc != 0 or env.get("ok") is not True or not isinstance(data, Mapping):
            raise _fail(ErrorCode.VIDEO_PROVIDER_FAILED, "Jimeng CLI operation status failed.")
        raw_resources = data.get("resources")
        resources: list[dict[str, object]] = []
        if isinstance(raw_resources, list):
            for entry in raw_resources:
                if isinstance(entry, Mapping):
                    resources.append({
                        "resourceId": entry.get("resourceId"),
                        "sourceProjectId": entry.get("sourceProjectId"),
                        "state": entry.get("state"),
                    })
        return {
            "operationRef": data.get("operationRef"),
            "state": data.get("state"),
            "resources": resources,
            "submissionOutcome": data.get("submissionOutcome"),
            "submission": dict(data["submission"]) if isinstance(data.get("submission"), Mapping) else None,
        }

    def read_node(self, *, profile: JimengProfile) -> dict[str, object]:
        rc, env = self._invoke(
            "node", "show", "--project-id", profile.project_id, "--node-id", profile.node_id,
        )
        data = env.get("data")
        if rc != 0 or env.get("ok") is not True or not isinstance(data, Mapping):
            raise _fail(ErrorCode.VIDEO_PROVIDER_FAILED, "Jimeng CLI node show failed.")
        sanitized = sanitize_cli_node_show(data)
        nodes = sanitized.get("nodes")
        if sanitized.get("projectId") != profile.project_id or not isinstance(nodes, list):
            raise _fail(ErrorCode.VIDEO_PROVIDER_FAILED, "Jimeng CLI node show project mismatch.")
        matches = [
            entry["node"] for entry in nodes
            if isinstance(entry, Mapping) and entry.get("result") == "FOUND"
            and isinstance(entry.get("node"), Mapping)
            and entry["node"].get("nodeId") == profile.node_id
            and entry["node"].get("projectId") == profile.project_id
        ]
        if len(matches) != 1:
            raise _fail(ErrorCode.VIDEO_PROVIDER_FAILED, "Jimeng CLI node show did not find the node.")
        return {
            "draft_version": 0,
            "head_draft_version": 0,
            "draft_json": json.dumps(sanitized, ensure_ascii=False, sort_keys=True),
            "node": matches[0],
        }

    def download_resource(
        self, *, profile: JimengProfile, resource_id: str, sink: BinaryIO,
    ) -> tuple[int, str]:
        if not isinstance(resource_id, str) or not _RESOURCE_ID_RE.fullmatch(resource_id):
            raise _fail(ErrorCode.VIDEO_REQUEST_INVALID, "Jimeng CLI resourceId is invalid.")
        with tempfile.TemporaryDirectory(prefix="ai-video-jimeng-dl-") as tmp_dir:
            target = Path(tmp_dir) / "output.mp4"
            rc, env = self._invoke(
                "resource", "download", resource_id,
                "--project-id", profile.project_id, "--output", str(target),
            )
            data = env.get("data")
            if rc != 0 or env.get("ok") is not True or not isinstance(data, Mapping) or not target.is_file():
                raise _fail(ErrorCode.VIDEO_PROVIDER_FAILED, "Jimeng CLI resource download failed.")
            digest = hashlib.sha256()
            size = 0
            with target.open("rb") as handle:
                while chunk := handle.read(65536):
                    sink.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
            hex_digest = digest.hexdigest()
            reported_sha = data.get("sha256")
            reported_size = data.get("size")
            if (size <= 0
                    or (isinstance(reported_sha, str) and reported_sha.lower() != hex_digest)
                    or (type(reported_size) is int and reported_size != size)):
                raise _fail(ErrorCode.VIDEO_ARTIFACT_INVALID, "Jimeng CLI download checksum mismatch.")
            return size, hex_digest

    def promote_sample(
        self, *, profile: JimengProfile, resolution: str, credit_ceiling: int,
        submit_id: str | None = None, title: str | None = None,
    ) -> dict[str, object]:
        allowed = JIMENG_MODEL_SPECS[profile.model_id].draft_promotion_resolutions
        if resolution not in allowed:
            raise _fail(ErrorCode.VIDEO_REQUEST_INVALID,
                        "Jimeng CLI sample promotion resolution is unsupported for this model.")
        if type(credit_ceiling) is not int or credit_ceiling <= 0:
            raise _fail(ErrorCode.VIDEO_REQUEST_INVALID,
                        "Jimeng CLI sample promotion requires a positive integer credit ceiling.")
        self.verify_account(profile=profile)
        args = [
            "node", "promote", "video-sample",
            "--project-id", profile.project_id,
            "--node-id", profile.node_id,
            "--resolution", resolution,
            "--credit-ceiling", str(credit_ceiling),
        ]
        if submit_id:
            args.extend(["--submit-id", submit_id])
        if title:
            args.extend(["--title", title])
        rc, env = self._invoke(*args)
        data = env.get("data")
        if rc != 0 or env.get("ok") is not True or not isinstance(data, Mapping):
            raise _fail(ErrorCode.VIDEO_PROVIDER_FAILED, "Jimeng CLI sample promotion failed.")
        keep = (
            "sourceNodeId", "sourceResourceId", "submitId", "nodeId", "resourceIds",
            "state", "errorCode", "authorizedCredits", "totalMaxCredits", "creditsApproved",
        )
        return {k: data[k] for k in keep if k in data}


__all__ = [
    "CLI_BINARY", "CliRunner", "JimengCliTransport",
    "cli_video_params", "sanitize_cli_node_show", "translate_prompt_to_cli",
]
