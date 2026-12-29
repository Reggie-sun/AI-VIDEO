import json

import pytest
from pydantic import ValidationError

from ai_video.production.rights_ledger import (
    RightsEvidenceStatus,
    RightsLedger,
    RightsOriginType,
    RightsRecord,
)


H = "a" * 64


def missing_record(**changes):
    values = {
        "rights_record_id": "rights-rb01",
        "asset_id": "rb01",
        "asset_sha256": H,
        "origin_type": RightsOriginType.UNKNOWN,
        "missing_evidence": (
            "source_origin",
            "license_or_rightsholder",
            "terms_snapshot",
        ),
        "rights_evidence_status": RightsEvidenceStatus.MISSING,
    }
    values.update(changes)
    return RightsRecord.create(**values)


def test_missing_rights_is_explicit_and_reopenable():
    record = missing_record()
    assert record.rights_evidence_status is RightsEvidenceStatus.MISSING
    assert RightsRecord.reopen(record.model_dump_json()) == record


def test_missing_requires_reason_and_pass_is_strict():
    with pytest.raises(ValidationError, match="missing_evidence"):
        missing_record(missing_evidence=())
    with pytest.raises(ValidationError, match="license_reference"):
        RightsRecord.create(
            rights_record_id="rights-licensed",
            asset_id="licensed",
            asset_sha256="b" * 64,
            origin_type=RightsOriginType.LICENSED_THIRD_PARTY,
            source_reference="source://licensed",
            allowed_scope=("offline_preview",),
            rights_evidence_status="PASS",
        )

    with pytest.raises(ValidationError, match="consent_release_reference"):
        RightsRecord.create(
            rights_record_id="rights-voice",
            asset_id="voice-reference",
            asset_sha256="c" * 64,
            origin_type=RightsOriginType.ORIGINAL,
            rightsholder="actor",
            source_reference="source://voice",
            allowed_scope=("offline_preview",),
            consent_required=True,
            rights_evidence_status="PASS",
        )


def test_ledger_aggregates_missing_and_rejects_tampering():
    ledger = RightsLedger.create([missing_record()])
    assert ledger.rights_evidence_status is RightsEvidenceStatus.MISSING
    payload = json.loads(ledger.model_dump_json())
    payload["records"][0]["asset_id"] = "tampered"
    with pytest.raises(ValidationError, match="content_hash"):
        RightsLedger.reopen(payload)


def test_empty_ledger_is_not_evaluated():
    ledger = RightsLedger.create()
    assert ledger.rights_evidence_status is RightsEvidenceStatus.NOT_EVALUATED


def test_unresolved_asset_can_remain_missing_without_a_fake_sha():
    record = missing_record(asset_sha256=None, missing_evidence=("asset_sha256",))
    assert record.asset_sha256 is None
    ledger = RightsLedger.create([record])
    assert ledger.rights_evidence_status is RightsEvidenceStatus.MISSING


def test_binding_sha_and_provider_ready_are_fail_closed():
    record = RightsRecord.create(
        rights_record_id="rights-original",
        asset_id="original",
        asset_sha256="d" * 64,
        origin_type=RightsOriginType.ORIGINAL,
        rightsholder="studio",
        source_reference="source://original",
        allowed_scope=("offline_preview",),
        rights_evidence_status="PASS",
    )
    ledger = RightsLedger.create([record])
    assert ledger.validate_binding(
        rights_record_id="rights-original",
        rights_evidence_status="PASS",
        asset_sha256="d" * 64,
    ) == record
    with pytest.raises(ValueError, match="asset_sha256"):
        ledger.validate_binding(
            rights_record_id="rights-original",
            rights_evidence_status="PASS",
            asset_sha256="e" * 64,
        )
    ledger.require_provider_ready()
    blocked = RightsLedger.create([missing_record()])
    with pytest.raises(ValueError, match="Provider submission"):
        blocked.require_provider_ready()
