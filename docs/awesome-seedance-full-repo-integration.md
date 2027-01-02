# Full Pinned awesome-seedance Integration

Status `FULL_CORPUS_INTEGRATED_COMPATIBILITY`.

The entire pinned tree is present, hashed, cataloged and tested through
compatibility boundaries. It does not become a second production engine. The
repository has no independent video-provider runtime. Its scripts, skills,
catalogs and tests re-enter existing AI-VIDEO owners or remain isolated
evidence surfaces.

## Frozen source

- repository `https://github.com/LearnPrompt/awesome-seedance`
- commit `67df3707a4f25f860088790fb0a74d8f99a50cbb`
- exact mirror `third_party/awesome-seedance/67df3707a4f25f860088790fb0a74d8f99a50cbb`
- source inventory `third_party/awesome-seedance/FULL_INVENTORY-67df3707a4f25f860088790fb0a74d8f99a50cbb.json`
- expanded source manifest `third_party/awesome-seedance/FULL_SOURCE-67df3707a4f25f860088790fb0a74d8f99a50cbb.json`
- skill catalog `third_party/awesome-seedance/SKILL_CATALOG-67df3707a4f25f860088790fb0a74d8f99a50cbb.json` (36 entries)
- case catalog `third_party/awesome-seedance/CASE_CATALOG-67df3707a4f25f860088790fb0a74d8f99a50cbb.json` (976 entries, all rights-blocked)
- inventory SHA-256 `ac0766e83ae53c2ef1598b0294b095e2778fcfd9f1d167f199682ac7e982a322`
- tracked source files `197`

The full tree is retained as an immutable compatibility corpus. Every file has a
SHA-256, content class, rights status and integration disposition.

## Disposition

| Disposition | Meaning |
| --- | --- |
| `canonical_adapter` | Creative documents/templates map to existing Character, Scene, Shot, Storyboard and GenerationIntent owners. |
| `compatibility_wrapper` | Upstream scripts and workflow code run only in an isolated diagnostic lane and return typed evidence. |
| `catalog_only` | Cases, curation, docs and media are indexed with provenance and rights status. They are not auto-uploaded or production selectable. |
| `test_only` | Upstream tests run as compatibility evidence and cannot promote a Provider or QA verdict. |
| `blocked_with_reason` | Unclassified or rights-ambiguous files fail closed. |

## Canonical execution boundary

All generation still re-enters the existing chain

`Shot Router → ProviderBoundVideoRequest → JimengVideoProvider → JimengCliTransport → VideoGenerationService → ProductionStateCommitter`.

Upstream scripts cannot write Manifest, Registry, run-manifest, or lifecycle
state. Upstream cases/media remain `NOT_EVALUATED` until an explicit rights and
Registry import decision.

## Compatibility evidence

- `src/ai_video/production/awesome_seedance_full_repo.py` verifies the full tree and dispositions.
- `src/ai_video/production/awesome_seedance_compat.py` indexes all 36 upstream skills, catalogs cases with rights blockers, projects numeric upstream plans to canonical Shot rows, ports the upstream plan checks and can run `validate_plan.py` in a temporary isolated directory.
- `require_case_media_rights()` keeps every case/media entry blocked until an explicit rights `PASS` with source, creator, model and exact bytes evidence exists.
- `tests/test_awesome_seedance_full_repo.py` covers exact inventory, parity diagnostics, isolated validator execution, rights-blocked case catalog entries, skill catalog coverage, numeric plan projection and missing-script fail-closed behavior.
- Pinned upstream baseline tests passed with 120 Node tests and 13 Python tests.
- `npm run validate:submissions` completed with no submissions to validate.
- `npm run check:links` checked 101 files and 1520 internal links with 0 broken links.
- `scripts/run_awesome_seedance_full_repo_validation.py` wrote `FULL_VALIDATION_RECEIPT.json` with inventory, parity and upstream test evidence.
- `third_party/awesome-seedance/FULL_TYPED_CAPABILITY_RECEIPT-67df3707a4f25f860088790fb0a74d8f99a50cbb.json` records the raw focused-test, ruff, catalog, typed-field, unsupported-guard and fresh6 request-hash evidence.
- AI-VIDEO full-repo/adapter/open-video/Jimeng CLI suite passed with 190 tests after replacing the invalid `b"cli-image-bytes"` fixture with a valid 1280x720 PNG.

## Typed capability boundary

The adapter now carries typed `master_reference_prompt`, `storyboard_prompt`,
`control_structure`, `extension_plan`, `segment_handoff` and
`provider_capabilities` fields. Extension and segment-handoff requests fail
closed at the Shot Router bridge because the selected Jimeng CLI profile does
not expose those controls. They are never silently reduced to prose.

Motion-video references, spatial/clay references and native extension still
require an official typed capability in the selected Provider profile before
they can become executable. The full corpus is integrated as a compatibility,
catalog and test layer while this provider capability boundary remains explicit.
