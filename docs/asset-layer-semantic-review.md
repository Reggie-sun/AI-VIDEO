# Asset Layer Semantic Review

`asset_semantic_review.py` defines the offline identity contract for exact-output semantic review. It does not inspect media and it does not grant lifecycle approval.

Each contract covers four dimensions

- `spatial` for screen sides, axis, staging, and object relationships
- `performance` for trigger, expression, gaze, body, and emotional progression
- `audio` for dialogue, ambience, mechanical cues, and delivery timing
- `audience` for what a viewer can understand without director context

The contract binds `request_hash` and `constraint_package_hash`. The receipt binds the contract hash, request hash, exact output SHA, viewing mode, viewing speed, audio review state, and one finding per requirement. A receipt cannot pass when a finding is missing, when identity hashes differ, when full-speed playback is absent, or when required audio review is incomplete.

```python
verdict = adjudicate_asset_semantic_review(contract, receipt)
```

`PASS` means the exact output has complete findings and every finding passed. `FAIL` records an observed failure. `NOT_EVALUATED` records missing or mismatched evidence.


Production adoption should cross-check the receipt request hash and constraint package hash against the payload fidelity receipt and the selected revision patch. An exact-output receipt cannot be combined with a different request or package.
