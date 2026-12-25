"""Provider-neutral safety contracts for remote metered submissions."""

from __future__ import annotations

import re
from datetime import datetime
from enum import Enum
from typing import Literal, Protocol
from urllib.parse import urlsplit

from pydantic import ConfigDict, Field, field_validator, model_validator, model_serializer

from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production.hashing import canonical_sha256
from ai_video.production.models import ActorIdentity, StrictModel
from ai_video.production.grok_subscription import GrokSubscriptionBinding
from ai_video.production.paid_provider_budget_extension import PaidProviderBudgetCeilingExtension
from ai_video.production.paid_provider_no_effect_reconciliation import (
    PaidProviderNoEffectReconciliationPointer,
)
from ai_video.production.paid_provider_submit_quota import PaidProviderSubmitQuotaExtension


_SAFE_ID = re.compile(r"^[A-Za-z0-9._:/-]{1,512}$")
_SAFE_SHORT_ID = re.compile(r"^[A-Za-z0-9._:/-]{1,256}$")
_EXTERNAL_EFFECT_ID = re.compile(r"^[A-Za-z0-9._:/-]{1,512}$")


def _paid_error(code: ErrorCode, message: str) -> AiVideoError:
    return AiVideoError(code=code, user_message=message, retryable=False)


def _canonical_https_origin(value: str) -> str:
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("paid Provider destination must be a canonical HTTPS origin") from exc
    if (
        parsed.scheme != "https"
        or parsed.hostname is None
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("paid Provider destination must be a canonical HTTPS origin")
    host = parsed.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    canonical = f"https://{host}"
    if port is not None and port != 443:
        canonical = f"{canonical}:{port}"
    if value != canonical:
        raise ValueError("paid Provider destination must be a canonical HTTPS origin")
    return value


class _PaidStrictModel(StrictModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class SecretReference(_PaidStrictModel):
    kind: Literal["environment", "secret_store"]
    reference_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)


class PaidProviderEgressItem(_PaidStrictModel):
    item_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(strict=True, ge=0)
    mime_type: str = Field(pattern=r"^[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]+$")
    purpose: Literal["prompt", "reference", "script", "settings", "metadata"]


class PaidProviderCallPreview(_PaidStrictModel):
    attempt_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    operation: Literal["voice_generation", "video_generation", "ad_generation", "image_generation"]
    provider_kind: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    model_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    request_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    billing_mode: Literal["remote_metered", "minimax_speech_batch", "remote_subscription"]
    subscription_binding: GrokSubscriptionBinding | None = None
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    estimated_cost_upper_bound_microunits: int | None = Field(strict=True, ge=0)
    destination: str
    method: Literal["POST"]
    egress_items: tuple[PaidProviderEgressItem, ...] = Field(min_length=1)
    retention_mode: Literal["provider_standard", "zero_retention"]
    provider_policy_snapshot_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    secret_reference: SecretReference
    preview_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_serializer(mode="wrap")
    def _legacy_preview(self, handler):
        data = handler(self)
        if data.get("subscription_binding") is None:
            data.pop("subscription_binding", None)
        return data

    @field_validator("destination")
    @classmethod
    def _destination_is_canonical(cls, value: str) -> str:
        return _canonical_https_origin(value)

    @model_validator(mode="after")
    def _validate_seal(self) -> "PaidProviderCallPreview":
        if self.billing_mode == "remote_subscription":
            binding = self.subscription_binding
            if (binding is None or self.provider_kind != "grok"
                    or self.operation not in {"image_generation", "video_generation"}
                    or self.model_id != binding.model_id or self.destination != binding.destination
                    or self.secret_reference.kind != "secret_store"
                    or self.secret_reference.reference_id != binding.credential_reference_id
                    or self.currency != "USD" or self.estimated_cost_upper_bound_microunits != 0):
                raise ValueError("subscription preview requires the exact included-only media binding")
        elif self.subscription_binding is not None:
            raise ValueError("subscription binding cannot authorize another billing mode")
        if self.billing_mode == "minimax_speech_batch":
            if (self.operation != "voice_generation"
                    or self.provider_kind != "minimax-speech"
                    or self.model_id not in {"speech-2.8-hd", "speech-2.8-turbo"}
                    or self.destination not in {"https://api.minimax.io", "https://api.minimaxi.com"}
                    or self.estimated_cost_upper_bound_microunits is not None):
                raise ValueError("MiniMax Speech batch scope or unknown estimate is invalid")
        elif self.estimated_cost_upper_bound_microunits is None:
            raise ValueError("metered preview requires a monetary upper bound")
        if len({item.item_id for item in self.egress_items}) != len(self.egress_items):
            raise ValueError("paid Provider egress item IDs must be unique")
        data = self.model_dump(mode="json", exclude={"preview_fingerprint"})
        if canonical_sha256(data) != self.preview_fingerprint:
            raise ValueError("preview_fingerprint does not match paid Provider preview")
        return self

    @classmethod
    def create(cls, **values: object) -> "PaidProviderCallPreview":
        data = dict(values)
        candidate = cls.model_construct(**data, preview_fingerprint="0" * 64)
        data["preview_fingerprint"] = canonical_sha256(
            candidate.model_dump(
                mode="json", exclude={"preview_fingerprint"}, warnings=False
            )
        )
        return cls.model_validate(data)


class PaidProviderAuthorizationDecision(_PaidStrictModel):
    attempt_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    preview_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    explicit_opt_in: Literal[True]
    actor: ActorIdentity
    opt_in_policy_receipt_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    budget_policy_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    budget_currency: str = Field(pattern=r"^[A-Z]{3}$")
    project_budget_ceiling_microunits: int | None = Field(strict=True, ge=0)
    per_call_ceiling_microunits: int | None = Field(strict=True, ge=0)
    voice_batch_submit_limit: int | None = Field(default=None, strict=True, gt=0)
    subscription_submit_limit: int | None = Field(default=None, strict=True, gt=0)
    egress_authorized: Literal[True]
    egress_policy_receipt_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    live_test_authorized: Literal[True]
    live_authorization_receipt_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    issued_at: datetime
    expires_at: datetime
    max_submit_count: Literal[1]
    authorization_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_serializer(mode="wrap")
    def _legacy_authorization(self, handler):
        data = handler(self)
        if self.voice_batch_submit_limit is None:
            data.pop("voice_batch_submit_limit", None)
        if self.subscription_submit_limit is None:
            data.pop("subscription_submit_limit", None)
        return data

    @model_validator(mode="after")
    def _validate_seal_and_time(self) -> "PaidProviderAuthorizationDecision":
        if self.subscription_submit_limit is not None:
            if (self.project_budget_ceiling_microunits is None
                    or self.per_call_ceiling_microunits != 0 or self.voice_batch_submit_limit is not None):
                raise ValueError("subscription authorization requires zero per-call cash and a finite count")
        elif self.project_budget_ceiling_microunits == 0:
            raise ValueError("zero project cash requires subscription count authority")
        if self.voice_batch_submit_limit is None:
            if (self.project_budget_ceiling_microunits is None
                    or self.per_call_ceiling_microunits is None):
                raise ValueError("monetary authorization requires ceilings")
        elif (self.project_budget_ceiling_microunits is not None
              or self.per_call_ceiling_microunits is not None):
            raise ValueError("voice batch count must not be represented as money")
        if self.issued_at.tzinfo is None or self.expires_at.tzinfo is None:
            raise ValueError("paid Provider authorization timestamps must be timezone-aware")
        if self.expires_at <= self.issued_at:
            raise ValueError("paid Provider authorization must expire after issue")
        data = self.model_dump(mode="json", exclude={"authorization_fingerprint"})
        if canonical_sha256(data) != self.authorization_fingerprint:
            raise ValueError("authorization_fingerprint does not match decision")
        return self

    @classmethod
    def create(cls, **values: object) -> "PaidProviderAuthorizationDecision":
        data = dict(values)
        candidate = cls.model_construct(**data, authorization_fingerprint="0" * 64)
        data["authorization_fingerprint"] = canonical_sha256(
            candidate.model_dump(
                mode="json", exclude={"authorization_fingerprint"}, warnings=False
            )
        )
        return cls.model_validate(data)


def validate_paid_provider_authorization(
    preview: PaidProviderCallPreview,
    authorization: PaidProviderAuthorizationDecision,
    *,
    now: datetime,
) -> PaidProviderAuthorizationDecision:
    if (
        authorization.attempt_id != preview.attempt_id
        or authorization.preview_fingerprint != preview.preview_fingerprint
    ):
        raise _paid_error(
            ErrorCode.PAID_PROVIDER_AUTHORIZATION_REQUIRED,
            "Paid Provider authorization does not match the exact preview.",
        )
    if authorization.budget_currency != preview.currency:
        raise _paid_error(
            ErrorCode.PAID_PROVIDER_BUDGET_REJECTED,
            "Paid Provider budget currency does not match the preview.",
        )
    batch = preview.billing_mode == "minimax_speech_batch"
    if (preview.billing_mode == "remote_subscription") != (authorization.subscription_submit_limit is not None):
        raise _paid_error(ErrorCode.PAID_PROVIDER_BUDGET_REJECTED,
                          "Subscription count authority does not match the billing mode.")
    if batch != (authorization.voice_batch_submit_limit is not None):
        raise _paid_error(ErrorCode.PAID_PROVIDER_BUDGET_REJECTED,
                          "Voice batch authorization does not match the billing mode.")
    if not batch and authorization.per_call_ceiling_microunits < (
        preview.estimated_cost_upper_bound_microunits
    ):
        raise _paid_error(
            ErrorCode.PAID_PROVIDER_BUDGET_REJECTED,
            "Paid Provider upper bound exceeds the authorized per-call ceiling.",
        )
    if now.tzinfo is None or now < authorization.issued_at or now >= authorization.expires_at:
        raise _paid_error(
            ErrorCode.PAID_PROVIDER_LIVE_AUTHORIZATION_REQUIRED,
            "Paid Provider live authorization is not current.",
        )
    return authorization


class BudgetReservationStatus(str, Enum):
    RESERVED = "reserved"
    SETTLED = "settled"
    RELEASED = "released"
    UNSETTLED = "unsettled"


class PaidProviderBudgetReservation(_PaidStrictModel):
    reservation_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    attempt_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    request_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    preview_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    upper_bound_microunits: int | None = Field(strict=True, ge=0)
    subscription_account_fingerprint: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    status: BudgetReservationStatus
    actual_cost_microunits: int | None = Field(default=None, strict=True, ge=0)
    submit_receipt_fingerprint: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$"
    )

    @model_serializer(mode="wrap")
    def _legacy_reservation(self, handler):
        data = handler(self)
        if data.get("subscription_account_fingerprint") is None:
            data.pop("subscription_account_fingerprint", None)
        return data

    @model_validator(mode="after")
    def _validate_state(self) -> "PaidProviderBudgetReservation":
        if self.subscription_account_fingerprint is not None and self.upper_bound_microunits != 0:
            raise ValueError("subscription reservation cannot authorize cash")
        if self.status is BudgetReservationStatus.SETTLED:
            if self.actual_cost_microunits is None:
                raise ValueError("settled reservation requires actual cost")
        elif self.status is BudgetReservationStatus.RELEASED:
            if self.actual_cost_microunits != 0:
                raise ValueError("released reservation requires exact zero actual cost")
        elif self.actual_cost_microunits is not None:
            raise ValueError("reserved or unsettled reservation cannot claim actual cost")
        return self


def video_reservation_has_cost_coverage(
    reservation: PaidProviderBudgetReservation | None,
) -> bool:
    """Keep an accepted video's sealed upper bound held until actual billing arrives.

    Callers still verify the successful media, accepted submit and exact identity.
    This does not settle, release, or authorize another Provider call.
    """
    if reservation is None or reservation.submit_receipt_fingerprint is None:
        return False
    if reservation.status is BudgetReservationStatus.SETTLED:
        return reservation.actual_cost_microunits is not None
    return (
        reservation.status is BudgetReservationStatus.RESERVED
        and reservation.upper_bound_microunits is not None
        and reservation.actual_cost_microunits is None
    )


class PaidProviderBudgetSnapshot(_PaidStrictModel):
    schema_version: Literal["1"] = "1"
    revision: int = Field(strict=True, ge=1)
    policy_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    project_ceiling_microunits: int | None = Field(strict=True, ge=0)
    voice_batch_submit_limit: int | None = Field(default=None, strict=True, gt=0)
    subscription_submit_limit: int | None = Field(default=None, strict=True, gt=0)
    reservations: tuple[PaidProviderBudgetReservation, ...] = ()
    ceiling_extensions: tuple[PaidProviderBudgetCeilingExtension, ...] = ()
    submit_quota_extensions: tuple[PaidProviderSubmitQuotaExtension, ...] = ()
    blocked: bool = Field(strict=True)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_serializer(mode="wrap")
    def _legacy_empty_extensions(self, handler):
        data = handler(self)
        if self.voice_batch_submit_limit is None:
            data.pop("voice_batch_submit_limit", None)
        if self.subscription_submit_limit is None:
            data.pop("subscription_submit_limit", None)
        if not self.ceiling_extensions:
            data.pop("ceiling_extensions", None)
        if not self.submit_quota_extensions:
            data.pop("submit_quota_extensions", None)
        return data

    @model_validator(mode="after")
    def _validate_seal_and_uniqueness(self) -> "PaidProviderBudgetSnapshot":
        subscription_reservations = tuple(r for r in self.reservations
            if r.subscription_account_fingerprint is not None)
        if self.subscription_submit_limit is not None:
            if (self.project_ceiling_microunits is None or self.voice_batch_submit_limit is not None
                    or len(subscription_reservations) > self.subscription_submit_limit):
                raise ValueError("subscription ledger must retain its finite count")
        elif subscription_reservations:
            raise ValueError("subscription reservations require finite count authority")
        elif self.project_ceiling_microunits == 0:
            raise ValueError("zero cash ledger requires subscription count authority")
        if self.voice_batch_submit_limit is None:
            if (self.project_ceiling_microunits is None
                    or any(r.upper_bound_microunits is None for r in self.reservations)):
                raise ValueError("monetary ledger requires monetary bounds")
        elif (self.project_ceiling_microunits is not None
              or self.ceiling_extensions or self.submit_quota_extensions
              or len(self.reservations) > self.voice_batch_submit_limit
              or any(r.upper_bound_microunits is not None for r in self.reservations)):
            raise ValueError("voice batch ledger must preserve its finite count and unknown estimate")
        reservation_ids = [item.reservation_id for item in self.reservations]
        attempt_ids = [item.attempt_id for item in self.reservations]
        quota_extension_ids = [item.extension_id for item in self.submit_quota_extensions]
        if len(reservation_ids) != len(set(reservation_ids)):
            raise ValueError("paid Provider reservation IDs must be unique")
        if len(attempt_ids) != len(set(attempt_ids)):
            raise ValueError("paid Provider attempts can reserve only once")
        if len(quota_extension_ids) != len(set(quota_extension_ids)):
            raise ValueError("paid Provider submit quota extension IDs must be unique")
        data = self.model_dump(mode="json", exclude={"content_hash"})
        if canonical_sha256(data) != self.content_hash:
            raise ValueError("paid Provider budget content hash does not match")
        return self

    @property
    def committed_microunits(self) -> int | None:
        if any(r.status in {BudgetReservationStatus.RESERVED, BudgetReservationStatus.UNSETTLED}
               and r.upper_bound_microunits is None for r in self.reservations):
            return None
        total = 0
        for reservation in self.reservations:
            if reservation.status is BudgetReservationStatus.SETTLED:
                assert reservation.actual_cost_microunits is not None
                total += reservation.actual_cost_microunits
            elif reservation.status in {
                BudgetReservationStatus.RESERVED,
                BudgetReservationStatus.UNSETTLED,
            }:
                total += reservation.upper_bound_microunits
        return total

    @property
    def available_microunits(self) -> int | None:
        if self.project_ceiling_microunits is None:
            return None
        return max(0, self.project_ceiling_microunits - self.committed_microunits)

    @classmethod
    def create(cls, **values: object) -> "PaidProviderBudgetSnapshot":
        data = dict(values)
        candidate = cls.model_construct(**data, content_hash="0" * 64)
        data["content_hash"] = canonical_sha256(
            candidate.model_dump(mode="json", exclude={"content_hash"})
        )
        return cls.model_validate(data)


def reserve_paid_provider_budget(
    snapshot: PaidProviderBudgetSnapshot | None,
    *,
    preview: PaidProviderCallPreview,
    authorization: PaidProviderAuthorizationDecision,
    reservation_id: str,
) -> tuple[PaidProviderBudgetSnapshot, PaidProviderBudgetReservation]:
    validate_paid_provider_authorization(preview, authorization, now=authorization.issued_at)
    if snapshot is None:
        snapshot = PaidProviderBudgetSnapshot.create(
            revision=1,
            policy_id=authorization.budget_policy_id,
            currency=authorization.budget_currency,
            project_ceiling_microunits=(
                authorization.project_budget_ceiling_microunits
            ),
            voice_batch_submit_limit=authorization.voice_batch_submit_limit,
            subscription_submit_limit=authorization.subscription_submit_limit,
            reservations=(),
            blocked=False,
        )
    if snapshot.blocked:
        raise _paid_error(
            ErrorCode.PAID_PROVIDER_BUDGET_REJECTED,
            "Paid Provider budget is blocked by unresolved or exceeded cost.",
        )
    if (
        snapshot.policy_id != authorization.budget_policy_id
        or snapshot.currency != authorization.budget_currency
        or snapshot.project_ceiling_microunits
        != authorization.project_budget_ceiling_microunits
        or snapshot.voice_batch_submit_limit != authorization.voice_batch_submit_limit
        or (authorization.subscription_submit_limit is not None
            and snapshot.subscription_submit_limit not in {None, authorization.subscription_submit_limit})
    ):
        raise _paid_error(
            ErrorCode.PAID_PROVIDER_BUDGET_REJECTED,
            "Paid Provider budget policy does not match the active ledger.",
        )
    if any(
        item.attempt_id == preview.attempt_id or item.reservation_id == reservation_id
        for item in snapshot.reservations
    ):
        raise _paid_error(
            ErrorCode.PAID_PROVIDER_BUDGET_REJECTED,
            "Paid Provider attempt or reservation was already recorded.",
        )
    upper_bound = preview.estimated_cost_upper_bound_microunits
    subscription_limit = snapshot.subscription_submit_limit or authorization.subscription_submit_limit
    if authorization.subscription_submit_limit is not None:
        if any(r.status is BudgetReservationStatus.UNSETTLED for r in snapshot.reservations):
            raise _paid_error(ErrorCode.PAID_PROVIDER_OUTCOME_UNKNOWN,
                              "Subscription has an unknown submit outcome.")
        if sum(r.subscription_account_fingerprint is not None for r in snapshot.reservations) >= subscription_limit:
            raise _paid_error(ErrorCode.PAID_PROVIDER_BUDGET_REJECTED,
                              "Subscription submit count is exhausted.")
    if snapshot.voice_batch_submit_limit is not None:
        if any(r.status is BudgetReservationStatus.UNSETTLED for r in snapshot.reservations):
            raise _paid_error(ErrorCode.PAID_PROVIDER_OUTCOME_UNKNOWN,
                              "Voice batch has an unknown submit outcome.")
        if len(snapshot.reservations) >= snapshot.voice_batch_submit_limit:
            raise _paid_error(ErrorCode.PAID_PROVIDER_BUDGET_REJECTED,
                              "Voice batch submit count is exhausted.")
    elif upper_bound > snapshot.available_microunits:
        raise _paid_error(
            ErrorCode.PAID_PROVIDER_BUDGET_REJECTED,
            "Paid Provider budget is insufficient for the declared upper bound.",
        )
    reservation = PaidProviderBudgetReservation(
        reservation_id=reservation_id,
        attempt_id=preview.attempt_id,
        request_fingerprint=preview.request_fingerprint,
        preview_fingerprint=preview.preview_fingerprint,
        upper_bound_microunits=upper_bound,
        subscription_account_fingerprint=(preview.subscription_binding.account_fingerprint
            if preview.subscription_binding is not None else None),
        status=BudgetReservationStatus.RESERVED,
    )
    updated = PaidProviderBudgetSnapshot.create(
        revision=snapshot.revision + 1,
        policy_id=snapshot.policy_id,
        currency=snapshot.currency,
        project_ceiling_microunits=snapshot.project_ceiling_microunits,
        voice_batch_submit_limit=snapshot.voice_batch_submit_limit,
        subscription_submit_limit=subscription_limit,
        reservations=snapshot.reservations + (reservation,),
        ceiling_extensions=snapshot.ceiling_extensions,
        submit_quota_extensions=snapshot.submit_quota_extensions,
        blocked=False,
    )
    return updated, reservation


class PaidProviderGateReceipt(_PaidStrictModel):
    preview: PaidProviderCallPreview
    authorization: PaidProviderAuthorizationDecision
    reservation_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    budget_snapshot_revision: int = Field(strict=True, ge=1)
    budget_snapshot_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    budget_snapshot_file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    gate_receipt_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _validate_seal_and_binding(self) -> "PaidProviderGateReceipt":
        if (
            self.authorization.attempt_id != self.preview.attempt_id
            or self.authorization.preview_fingerprint != self.preview.preview_fingerprint
        ):
            raise ValueError("paid Provider Gate receipt identities do not match")
        data = self.model_dump(mode="json", exclude={"gate_receipt_fingerprint"})
        if canonical_sha256(data) != self.gate_receipt_fingerprint:
            raise ValueError("paid Provider Gate receipt fingerprint does not match")
        return self

    @classmethod
    def create(cls, **values: object) -> "PaidProviderGateReceipt":
        data = dict(values)
        candidate = cls.model_construct(**data, gate_receipt_fingerprint="0" * 64)
        data["gate_receipt_fingerprint"] = canonical_sha256(
            candidate.model_dump(mode="json", exclude={"gate_receipt_fingerprint"})
        )
        return cls.model_validate(data)


class PaidProviderSubmitOutcome(str, Enum):
    ACCEPTED = "accepted"
    KNOWN_NO_EFFECT = "known_no_effect"
    OUTCOME_UNKNOWN = "outcome_unknown"


class JimengAcceptedEffectProof(_PaidStrictModel):
    """Exact readback that repairs one UNKNOWN without another paid submit."""

    provider_kind: Literal["jimeng"] = "jimeng"
    request_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    preview_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    dispatch_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    prior_unknown_receipt_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    base_budget_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    account_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    project_id: str = Field(pattern=r"^[0-9a-f-]{36}$")
    node_id: str = Field(pattern=r"^node_[A-Za-z0-9]{1,64}$")
    submit_id: str = Field(pattern=r"^[0-9a-f-]{36}$")
    resource_id: str | None = Field(default=None, pattern=r"^[0-9a-f-]{36}$")
    task_id: str = Field(pattern=r"^(?:[0-9]{1,32}|cli)$")
    params_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    observed_status: Literal[200, 1000, 1001, "pending", "running", "succeeded", "failed"]
    observed_at: datetime
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _validate_seal(self) -> "JimengAcceptedEffectProof":
        if self.observed_at.tzinfo is None or ((self.task_id == "cli") != isinstance(self.observed_status, str)) or (self.task_id != "cli" and self.resource_id is None):
            raise ValueError("Jimeng accepted readback requires an aware time")
        if canonical_sha256(self.model_dump(mode="json", exclude={"content_hash"})) != self.content_hash:
            raise ValueError("Jimeng accepted readback hash mismatch")
        return self

    @classmethod
    def create(cls, **values):
        data = dict(values)
        trial = cls.model_construct(**data, content_hash="0" * 64)
        data["content_hash"] = canonical_sha256(
            trial.model_dump(mode="json", exclude={"content_hash"})
        )
        return cls.model_validate(data)


class JimengAcceptedArtifacts(_PaidStrictModel):
    """Hashes owned by one accepted Jimeng receipt, including its saved canvas."""

    provider_kind: Literal["jimeng"] = "jimeng"
    dispatch_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    canvas_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class PaidProviderSubmitReceipt(_PaidStrictModel):
    attempt_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    request_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    preview_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    gate_receipt_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    reservation_id: str = Field(pattern=_SAFE_SHORT_ID.pattern)
    outcome: PaidProviderSubmitOutcome
    external_effect_id: str | None = None
    no_effect_reconciliation: PaidProviderNoEffectReconciliationPointer | None = None
    jimeng_accepted_effect: JimengAcceptedEffectProof | None = None
    jimeng_accepted_artifacts: JimengAcceptedArtifacts | None = None
    jimeng_unknown_dispatch_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    jimeng_unknown_canvas_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    recorded_at: datetime
    submit_receipt_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_serializer(mode="wrap")
    def _serialize_optional_reconciliation(self, handler):
        data = handler(self)
        if self.no_effect_reconciliation is None:
            data.pop("no_effect_reconciliation", None)
        if self.jimeng_accepted_effect is None:
            data.pop("jimeng_accepted_effect", None)
        if self.jimeng_accepted_artifacts is None:
            data.pop("jimeng_accepted_artifacts", None)
        if self.jimeng_unknown_dispatch_hash is None:
            data.pop("jimeng_unknown_dispatch_hash", None)
        if self.jimeng_unknown_canvas_hash is None:
            data.pop("jimeng_unknown_canvas_hash", None)
        return data

    @field_validator("external_effect_id")
    @classmethod
    def _validate_effect_id(cls, value: str | None) -> str | None:
        if value is not None and _EXTERNAL_EFFECT_ID.fullmatch(value) is None:
            raise ValueError("external effect ID is invalid")
        return value

    @model_validator(mode="after")
    def _validate_seal_and_outcome(self) -> "PaidProviderSubmitReceipt":
        if self.recorded_at.tzinfo is None:
            raise ValueError("paid Provider submit receipt time must be timezone-aware")
        if self.outcome is PaidProviderSubmitOutcome.ACCEPTED:
            if self.external_effect_id is None:
                raise ValueError("accepted paid submit requires exact external effect ID")
        elif self.external_effect_id is not None:
            raise ValueError("non-accepted paid submit cannot claim an external effect ID")
        if (
            self.no_effect_reconciliation is not None
            and self.outcome is not PaidProviderSubmitOutcome.KNOWN_NO_EFFECT
        ):
            raise ValueError("only known-no-effect submits may link a reconciliation")
        proof = self.jimeng_accepted_effect
        artifacts = self.jimeng_accepted_artifacts
        if artifacts is not None and self.outcome is not PaidProviderSubmitOutcome.ACCEPTED:
            raise ValueError("Jimeng artifacts require an accepted submit")
        if (self.jimeng_unknown_dispatch_hash is not None
                and self.outcome is not PaidProviderSubmitOutcome.OUTCOME_UNKNOWN):
            raise ValueError("Jimeng dispatch anchor requires an unknown submit")
        if (self.jimeng_unknown_canvas_hash is not None
                and (self.outcome is not PaidProviderSubmitOutcome.OUTCOME_UNKNOWN
                     or self.jimeng_unknown_dispatch_hash is None)):
            raise ValueError("Jimeng canvas anchor requires a dispatched unknown submit")
        if proof is not None and (
            self.outcome is not PaidProviderSubmitOutcome.ACCEPTED
            or self.external_effect_id != f"{proof.submit_id if proof.task_id == 'cli' else proof.resource_id}:{proof.task_id}"
            or self.request_fingerprint != proof.request_fingerprint
            or self.preview_fingerprint != proof.preview_fingerprint
            or artifacts is None
            or artifacts.dispatch_hash != proof.dispatch_hash
        ):
            raise ValueError("Jimeng accepted readback does not match submit receipt")
        data = self.model_dump(mode="json", exclude={"submit_receipt_fingerprint"})
        if canonical_sha256(data) != self.submit_receipt_fingerprint:
            raise ValueError("paid Provider submit receipt fingerprint does not match")
        return self

    @classmethod
    def create(cls, **values: object) -> "PaidProviderSubmitReceipt":
        data = dict(values)
        candidate = cls.model_construct(**data, submit_receipt_fingerprint="0" * 64)
        data["submit_receipt_fingerprint"] = canonical_sha256(
            candidate.model_dump(mode="json", exclude={"submit_receipt_fingerprint"})
        )
        return cls.model_validate(data)


def _replace_reservation(
    snapshot: PaidProviderBudgetSnapshot,
    updated: PaidProviderBudgetReservation,
) -> PaidProviderBudgetSnapshot:
    reservations = tuple(
        updated if item.reservation_id == updated.reservation_id else item
        for item in snapshot.reservations
    )
    return PaidProviderBudgetSnapshot.create(
        revision=snapshot.revision + 1,
        policy_id=snapshot.policy_id,
        currency=snapshot.currency,
        project_ceiling_microunits=snapshot.project_ceiling_microunits,
        voice_batch_submit_limit=snapshot.voice_batch_submit_limit,
        subscription_submit_limit=snapshot.subscription_submit_limit,
        reservations=reservations,
        ceiling_extensions=snapshot.ceiling_extensions,
        submit_quota_extensions=snapshot.submit_quota_extensions,
        blocked=(
            snapshot.blocked
            or (snapshot.project_ceiling_microunits is not None and sum(
                item.actual_cost_microunits or 0
                for item in reservations
                if item.status is BudgetReservationStatus.SETTLED
            )
            > snapshot.project_ceiling_microunits)
        ),
    )


def apply_paid_provider_submit_receipt(
    snapshot: PaidProviderBudgetSnapshot,
    receipt: PaidProviderSubmitReceipt,
) -> PaidProviderBudgetSnapshot:
    reservation = next(
        (
            item
            for item in snapshot.reservations
            if item.reservation_id == receipt.reservation_id
        ),
        None,
    )
    if (
        reservation is None
        or reservation.attempt_id != receipt.attempt_id
        or reservation.request_fingerprint != receipt.request_fingerprint
        or reservation.preview_fingerprint != receipt.preview_fingerprint
        or reservation.status is not BudgetReservationStatus.RESERVED
        or reservation.submit_receipt_fingerprint is not None
    ):
        raise _paid_error(
            ErrorCode.PAID_PROVIDER_BUDGET_REJECTED,
            "Paid Provider submit receipt does not match an open reservation.",
        )
    if receipt.outcome is PaidProviderSubmitOutcome.ACCEPTED:
        status = BudgetReservationStatus.RESERVED
        actual = None
    elif receipt.outcome is PaidProviderSubmitOutcome.KNOWN_NO_EFFECT:
        status = BudgetReservationStatus.RELEASED
        actual = 0
    else:
        status = BudgetReservationStatus.UNSETTLED
        actual = None
    updated = PaidProviderBudgetReservation.model_validate(
        {
            **reservation.model_dump(mode="python"),
            "status": status,
            "actual_cost_microunits": actual,
            "submit_receipt_fingerprint": receipt.submit_receipt_fingerprint,
        }
    )
    return _replace_reservation(snapshot, updated)


def reconcile_jimeng_unknown_as_accepted(
    snapshot: PaidProviderBudgetSnapshot,
    *,
    prior: PaidProviderSubmitReceipt,
    accepted: PaidProviderSubmitReceipt,
) -> PaidProviderBudgetSnapshot:
    """Keep the original reservation held after exact server readback."""

    proof = accepted.jimeng_accepted_effect
    reservation = next((item for item in snapshot.reservations
        if item.reservation_id == prior.reservation_id), None)
    if (prior.outcome is not PaidProviderSubmitOutcome.OUTCOME_UNKNOWN
            or accepted.outcome is not PaidProviderSubmitOutcome.ACCEPTED
            or proof is None
            or proof.prior_unknown_receipt_fingerprint != prior.submit_receipt_fingerprint
            or prior.jimeng_unknown_dispatch_hash != proof.dispatch_hash
            or (prior.jimeng_unknown_canvas_hash is not None
                and (accepted.jimeng_accepted_artifacts is None
                     or prior.jimeng_unknown_canvas_hash
                        != accepted.jimeng_accepted_artifacts.canvas_hash))
            or reservation is None
            or reservation.status is not BudgetReservationStatus.UNSETTLED
            or reservation.submit_receipt_fingerprint != prior.submit_receipt_fingerprint
            or any(getattr(prior, field) != getattr(accepted, field) for field in (
                "attempt_id", "request_fingerprint", "preview_fingerprint",
                "gate_receipt_fingerprint", "reservation_id"))):
        raise _paid_error(ErrorCode.PAID_PROVIDER_OUTCOME_UNKNOWN,
                          "Jimeng accepted readback cannot reconcile this unknown reservation.")
    updated = PaidProviderBudgetReservation.model_validate({
        **reservation.model_dump(mode="python"),
        "status": BudgetReservationStatus.RESERVED,
        "submit_receipt_fingerprint": accepted.submit_receipt_fingerprint,
    })
    return _replace_reservation(snapshot, updated)


def settle_paid_provider_budget(
    snapshot: PaidProviderBudgetSnapshot,
    *,
    reservation_id: str,
    actual_cost_microunits: int,
) -> PaidProviderBudgetSnapshot:
    if type(actual_cost_microunits) is not int or actual_cost_microunits < 0:
        raise _paid_error(
            ErrorCode.PAID_PROVIDER_BUDGET_REJECTED,
            "Paid Provider actual cost must be a non-negative integer.",
        )
    reservation = next(
        (item for item in snapshot.reservations if item.reservation_id == reservation_id),
        None,
    )
    if reservation is None:
        raise _paid_error(
            ErrorCode.PAID_PROVIDER_BUDGET_REJECTED,
            "Paid Provider reservation does not exist.",
        )
    if reservation.status is BudgetReservationStatus.UNSETTLED:
        raise _paid_error(
            ErrorCode.PAID_PROVIDER_OUTCOME_UNKNOWN,
            "Paid Provider outcome is unknown and cannot be settled automatically.",
        )
    if (
        reservation.status is not BudgetReservationStatus.RESERVED
        or reservation.submit_receipt_fingerprint is None
    ):
        raise _paid_error(
            ErrorCode.PAID_PROVIDER_BUDGET_REJECTED,
            "Paid Provider reservation has no accepted submit receipt to settle.",
        )
    updated = PaidProviderBudgetReservation.model_validate(
        {
            **reservation.model_dump(mode="python"),
            "status": BudgetReservationStatus.SETTLED,
            "actual_cost_microunits": actual_cost_microunits,
        }
    )
    next_snapshot = _replace_reservation(snapshot, updated)
    if (reservation.upper_bound_microunits is not None
            and actual_cost_microunits > reservation.upper_bound_microunits):
        next_snapshot = PaidProviderBudgetSnapshot.create(
            revision=next_snapshot.revision + 1,
            policy_id=next_snapshot.policy_id,
            currency=next_snapshot.currency,
            project_ceiling_microunits=next_snapshot.project_ceiling_microunits,
            subscription_submit_limit=next_snapshot.subscription_submit_limit,
            reservations=next_snapshot.reservations,
            ceiling_extensions=next_snapshot.ceiling_extensions,
            submit_quota_extensions=next_snapshot.submit_quota_extensions,
            blocked=True,
        )
    return next_snapshot


class DurablePaidProviderSubmitPermit(Protocol):
    def _validate_paid_provider_operation_permit(
        self, **binding: str
    ) -> bool: ...

    def _consume_paid_provider_operation_permit(
        self, **binding: str
    ) -> bool: ...
