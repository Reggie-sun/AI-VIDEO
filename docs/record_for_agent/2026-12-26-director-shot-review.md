---
record_kind: architecture_implementation
topic_id: director-offline-observation-review
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Director rehearsal, camera selection and offline shot observations

## Scope

The [previous rehearsal](2026-12-26-director-shot-preflight.md) traced acting fragments, camera samples and handoffs.
A subsequent two-shot technical pilot used an independent CLI bridge for saved frame settings and nested quotes.
The first shot held the prop together longer than the comparison clip. In the second, static regions first separated
and then moved back. Multiple impacts were audible near placement. Approval of the input pictures did not accept either clip.

## Changes and verification

[Director checks](../director-shot-preflight.md#离线复核) now retain an actor's written changes and check a supplied
QA selection separately from draft hints. [Offline tests](../../tests/test_director_review.py) cover identity,
measurement scope and the distinction between signal peaks and audible events. The timing and camera checks do
not alter any approved criteria, own playback time or accept media.

[CLI transport](../jimeng-provider.md#single-frame-camera-trial) checks the single saved frame draft and quote.
An explicit sideways preset must agree with authored movement and the chosen Flash first-frame profile.
[Compilation tests](../../tests/test_jimeng_shot_modes.py) and [transport tests](../../tests/test_jimeng_cli_transport.py)
use offline data. Local plan validation recognized both directions without writing a canvas.
The existing pilot used neither preset. Confirm saved reference and tool shapes in a separately authorized trial.
No new generation, purchase, approval or qualification was part of this change.

## Limits

The local two-shot measurements are engineering examples. The camera comparison also changed the opening composition
and prose. Neither an independent controlled trial of presets nor a reliable general action timing threshold exists.
The next minimal test would hold the reference, text, settings and prior review criteria fixed and add one camera preset.
Use the established preview, paid authorization, qualification and post-media workflow. Do not replay a pilot script.
