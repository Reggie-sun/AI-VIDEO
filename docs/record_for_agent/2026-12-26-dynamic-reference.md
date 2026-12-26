---
record_kind: architecture_implementation
topic_id: dynamic-reference-alignment
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Dynamic references in director rehearsal

## Changed boundary

The [director rehearsal](../director-shot-preflight.md) reports actor evidence needs,
camera and action choices, and optional measured frame alignment. The
[compiled preview](../canvas-production-harness.md#reference-control-preview)
compares selected inputs with actual compiled positions and exposes motion duties.
Neither surface approves or submits media. The recipe, provider routing and generation
permissions are unchanged. The skills describe how to inspect these existing boundaries.

## Evidence

The local SPM07 replay in `动态参考验证/排演检查.json` used the archived third draft,
its B first-frame image and an existing lamp patch from an earlier output.
The draft alone returned no design gaps. The explicit comparison observed the
matched patch at 0.72266 against projection 0.57619, a difference of 244.89 pixels
at 1672 pixels wide. Tolerances from 1% through 10% still flagged this example.
The patch centre does not identify the exact centre of the lamp. Static Blender
poses and extracted gesture frames are review candidates only.

See the [CLI tests](../../tests/test_director_alignment.py),
[matcher tests](../../tests/test_reference_landmarks.py),
[projection tests](../../tests/test_reference_alignment.py),
[performance tests](../../tests/test_performance_reference.py),
[planning tests](../../tests/test_dynamic_reference_strategy.py) and
[delivery tests](../../tests/test_reference_delivery.py).

## Next boundary

Keep earlier outputs separate from held-out evaluation. Verify the clearance of
the near post, visibility of both actors and hand support through the reveal.
Check the handover and sound-triggered response against new output before making
any quality claim. No new generation, provider observation or transferable model
learning was established in this pass.
