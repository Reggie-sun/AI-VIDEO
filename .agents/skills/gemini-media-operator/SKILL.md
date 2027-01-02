---
name: gemini-media-operator
description: "Use the authorized Gemini media operator when an AI-VIDEO task requires actual audio/video analysis, transcript and delivery observations, evidence receipts, or a bounded repair proposal. Trigger for Gemini audio-understand, Gemini video inspection, fresh MP4 evidence, GMI follow-up, or GMI-guided repair. This is an execution-capable operator skill, not a read-only reviewer, but it must re-enter canonical AI-VIDEO owners for any production change."
---

# Gemini Media Operator

This skill performs authorized Gemini-backed media work. It may read the exact
selected MP4, make the configured Gemini audio/video calls, and write durable
evidence or a repair proposal. It is allowed to execute its declared analysis
operation after the operator permit is prepared.

## Permission boundary

The skill may read one exact project-local MP4, call the configured Gemini
operator runtime with a one-use permit, write evidence below the selected run's
`evidence/` directory, and write a typed proposal below
`evidence/gemini-repair-proposal/`.

It may not expose credentials, call Jimeng or another Provider directly, mutate
Manifest/Registry/paid budget/lifecycle state, turn observations into PASS, or
replace the user's 1.0x HUMAN acceptance.

## Workflow

1. Reopen the exact MP4 and verify its SHA-256 before any Gemini call.
2. Prepare a one-use operator unit through the existing audio/video runtime.
3. Execute the requested audio/video analysis and persist source SHA, request
   fingerprint, response SHA, model and proof boundary.
4. If findings require repair, write a proposal containing exact source SHA,
   findings, authored changes and unsupported controls. Do not mutate canonical
   Shot state in this skill.
5. Hand the proposal back to `open-video` and the canonical awesome-seedance
   adapter. Any new paid attempt must re-enter Router, Jimeng CLI,
   VideoGenerationService and ProductionStateCommitter.

## Required output

Every run writes an audio/video evidence receipt plus operator intent/outcome
when the runtime provides them. Missing runtime, permit, source identity or
model response is `NOT_EVALUATED` and never silently falls back.

See `references/permissions.md` and `scripts/run_operator.py` for the exact
capability matrix and local wrapper.
