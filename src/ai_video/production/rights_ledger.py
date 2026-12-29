"""Content-addressed rights and authorization evidence for production assets.

This contract records evidence availability. It does not grant rights, infer a
license, or contact a provider. Missing evidence is represented explicitly and
kept fail-closed for downstream submission gates.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import Enum
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator, model_validator

from ai_video.production.artifact_contracts import StrictModel
from ai_video.production.hashing import canonical_sha256

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)]


class RightsEvidenceStatus(str, Enum):
    PASS = "PASS"
    MISSING = "MISSING"
    NOT_EVALUATED = "NOT_EVALUATED"
    CONFLICT = "CONFLICT"


class RightsOriginType(str, Enum):
    ORIGINAL = "original"
    LICENSED_THIRD_PARTY = "licensed_third_party"
    PUBLIC_DOMAIN = "public_domain"
    AI_GENERATED = "ai_generated"
    AI_EDITED = "ai_edited"
    UNKNOWN = "unknown"


class RightsRecord(StrictModel):
    """Rights evidence for one exact asset SHA.

    ``PASS`` is deliberately strict. A record with missing proof must use
    ``MISSING`` and list the absent evidence fields instead of carrying a
    permissive placeholder.
    """

    schema_version: Literal["rights-record/1"] = "rights-record/1"
    rights_record_id: Identifier
    asset_id: Identifier
    asset_sha256: Digest | None = None
    origin_type: RightsOriginType
    rightsholder: Text | None = None
    source_reference: Text | None = None
    license_reference: Text | None = None
    consent_release_reference: Text | None = None
    terms_snapshot_reference: Text | None = None
    consent_required: bool = False
    lineage_parent_sha256: Digest | None = None
    evidence_references: tuple[Text, ...] = ()
    allowed_scope: tuple[Text, ...] = ()
    missing_evidence: tuple[Text, ...] = ()
    rights_evidence_status: RightsEvidenceStatus = RightsEvidenceStatus.MISSING
    content_hash: Digest

    @field_validator(
        "allowed_scope", "missing_evidence", "evidence_references", mode="before"
    )
    @classmethod
    def _coerce_tuples(cls, value):
        if value is None:
            return ()
        return (value,) if isinstance(value, str) else value

    @model_validator(mode="after")
    def _validate_status_and_hash(self) -> "RightsRecord":
        if len(self.allowed_scope) != len(set(self.allowed_scope)):
            raise ValueError("allowed_scope must be unique")
        if len(self.missing_evidence) != len(set(self.missing_evidence)):
            raise ValueError("missing_evidence must be unique")
        if len(self.evidence_references) != len(set(self.evidence_references)):
            raise ValueError("evidence_references must be unique")
        if self.rights_evidence_status is RightsEvidenceStatus.MISSING:
            if not self.missing_evidence:
                raise ValueError("MISSING rights evidence requires missing_evidence")
        elif self.missing_evidence:
            raise ValueError("missing_evidence is only valid for MISSING status")

        if self.rights_evidence_status is RightsEvidenceStatus.PASS:
            if self.asset_sha256 is None:
                raise ValueError("PASS rights evidence requires asset_sha256")
            if self.origin_type is RightsOriginType.UNKNOWN:
                raise ValueError("PASS rights evidence cannot use unknown origin_type")
            if not self.source_reference:
                raise ValueError("PASS rights evidence requires source_reference")
            if not self.allowed_scope:
                raise ValueError("PASS rights evidence requires allowed_scope")
            if self.origin_type is RightsOriginType.LICENSED_THIRD_PARTY and not self.license_reference:
                raise ValueError("licensed_third_party PASS requires license_reference")
            if self.origin_type in {RightsOriginType.AI_GENERATED, RightsOriginType.AI_EDITED}:
                if not self.terms_snapshot_reference:
                    raise ValueError("AI rights PASS requires terms_snapshot_reference")
            if self.consent_required and not self.consent_release_reference:
                raise ValueError("rights PASS requires consent_release_reference")

        expected = canonical_sha256(self.model_dump(mode="json", exclude={"content_hash"}))
        if self.content_hash != expected:
            raise ValueError("rights record content_hash does not match")
        return self

    @classmethod
    def create(cls, **values: object) -> "RightsRecord":
        data = dict(values)
        data.setdefault("schema_version", "rights-record/1")
        if isinstance(data.get("origin_type"), str):
            data["origin_type"] = RightsOriginType(data["origin_type"])
        if isinstance(data.get("rights_evidence_status"), str):
            data["rights_evidence_status"] = RightsEvidenceStatus(data["rights_evidence_status"])
        for field in ("allowed_scope", "missing_evidence", "evidence_references"):
            if isinstance(data.get(field), str):
                data[field] = (data[field],)
        data.pop("content_hash", None)
        provisional = cls.model_construct(**data, content_hash="0" * 64)
        body = provisional.model_dump(mode="json", exclude={"content_hash"})
        return cls.model_validate({**body, "content_hash": canonical_sha256(body)})

    @classmethod
    def reopen(cls, payload: bytes | str | Mapping[str, object]) -> "RightsRecord":
        if isinstance(payload, Mapping):
            return cls.model_validate(payload)
        if isinstance(payload, bytes):
            return cls.model_validate_json(payload)
        return cls.model_validate_json(payload)


class RightsLedger(StrictModel):
    """A sealed collection of rights records for one offline admission."""

    schema_version: Literal["rights-ledger/1"] = "rights-ledger/1"
    records: tuple[RightsRecord, ...] = ()
    rights_evidence_status: RightsEvidenceStatus = RightsEvidenceStatus.NOT_EVALUATED
    content_hash: Digest

    @model_validator(mode="after")
    def _validate_ledger(self) -> "RightsLedger":
        record_ids = [record.rights_record_id for record in self.records]
        asset_shas = [
            record.asset_sha256 for record in self.records if record.asset_sha256 is not None
        ]
        if len(record_ids) != len(set(record_ids)):
            raise ValueError("rights_record_id must be unique")
        if len(asset_shas) != len(set(asset_shas)):
            raise ValueError("asset_sha256 must be unique in a rights ledger")
        expected_status = self._status_for(self.records)
        if self.rights_evidence_status is not expected_status:
            raise ValueError(
                "rights_evidence_status does not match contained records"
            )
        expected_hash = canonical_sha256(
            self.model_dump(mode="json", exclude={"content_hash"})
        )
        if self.content_hash != expected_hash:
            raise ValueError("rights ledger content_hash does not match")
        return self

    @staticmethod
    def _status_for(records: tuple[RightsRecord, ...]) -> RightsEvidenceStatus:
        if not records:
            return RightsEvidenceStatus.NOT_EVALUATED
        statuses = {record.rights_evidence_status for record in records}
        if RightsEvidenceStatus.CONFLICT in statuses:
            return RightsEvidenceStatus.CONFLICT
        if RightsEvidenceStatus.MISSING in statuses:
            return RightsEvidenceStatus.MISSING
        if RightsEvidenceStatus.NOT_EVALUATED in statuses:
            return RightsEvidenceStatus.NOT_EVALUATED
        return RightsEvidenceStatus.PASS

    @classmethod
    def create(cls, records: tuple[RightsRecord, ...] | list[RightsRecord] = ()) -> "RightsLedger":
        normalized = tuple(
            record if isinstance(record, RightsRecord) else RightsRecord.model_validate(record)
            for record in records
        )
        body = {
            "schema_version": "rights-ledger/1",
            "records": [record.model_dump(mode="json") for record in normalized],
            "rights_evidence_status": cls._status_for(normalized).value,
        }
        return cls.model_validate({**body, "content_hash": canonical_sha256(body)})

    @classmethod
    def reopen(cls, payload: bytes | str | Mapping[str, object]) -> "RightsLedger":
        if isinstance(payload, Mapping):
            return cls.model_validate(payload)
        if isinstance(payload, bytes):
            return cls.model_validate_json(payload)
        return cls.model_validate_json(payload)

    def record_for_asset(self, asset_sha256: str) -> RightsRecord | None:
        return next(
            (record for record in self.records if record.asset_sha256 == asset_sha256),
            None,
        )

    def record_for_id(self, rights_record_id: str) -> RightsRecord | None:
        return next(
            (record for record in self.records if record.rights_record_id == rights_record_id),
            None,
        )

    def validate_binding(
        self,
        *,
        rights_record_id: str | None,
        rights_evidence_status: str | None,
        asset_sha256: str | None = None,
    ) -> RightsRecord:
        """Validate a denormalized binding against this ledger.

        ``asset_sha256`` is optional only for planning entries whose evidence
        is explicitly MISSING. A non-null ledger SHA must never be reused for a
        different bound SHA.
        """

        if rights_record_id is None:
            raise ValueError("rights binding requires rights_record_id")
        record = self.record_for_id(rights_record_id)
        if record is None:
            raise ValueError(f"unknown rights_record_id: {rights_record_id}")
        expected_status = record.rights_evidence_status.value
        if rights_evidence_status != expected_status:
            raise ValueError("rights binding status does not match ledger")
        if (
            asset_sha256 is not None
            and record.asset_sha256 is not None
            and asset_sha256 != record.asset_sha256
        ):
            raise ValueError("rights binding asset_sha256 does not match ledger")
        if record.asset_sha256 is not None and asset_sha256 is None:
            raise ValueError("rights binding omitted ledger asset_sha256")
        return record

    def require_provider_ready(self) -> None:
        if self.rights_evidence_status is not RightsEvidenceStatus.PASS:
            raise ValueError(
                "Provider submission requires rights_evidence_status=PASS"
            )
