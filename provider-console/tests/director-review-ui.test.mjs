import assert from "node:assert/strict";
import test from "node:test";
import { addReviewRecord, comparisonRange, comparisonPreview, decisionBinding, editSummary, evidenceAtRange, frameClock, loadReviewRecords, playbackFrame,
  previewWindow, readFrame, sameProgramGrid, sameRevisionEvidence, selectedRange } from "../src/director-review-model.js";

const parent = { sha256: "a".repeat(64), baseSha256: null, fps: 24, totalFrames: 6560, mediaUrl: "/verified-parent" };
const child = { ...parent, sha256: "b".repeat(64), baseSha256: parent.sha256, mediaUrl: "/verified-child" };
const sibling = { ...child, sha256: "c".repeat(64), mediaUrl: "/verified-sibling" };

test("clock and frame inputs produce half-open program ranges inside the verified grid", () => {
  assert.equal(readFrame("4:07.542", child), 5941);
  assert.equal(readFrame("#5941", child), 5941);
  assert.equal(frameClock(5941, 24), "4:07.542");
  for (const frame of [0, 1, 2, 23, 24, 5941, 6559]) assert.equal(readFrame(frameClock(frame, 24), child), frame);
  for (const invalid of ["-1", "4:61", "NaN", "6560", "5:00.000", "0:00.0001"]) assert.equal(readFrame(invalid, child), null);
  assert.deepEqual(selectedRange("4:07", "", child), { startFrame: 5928, endFrame: 5929 });
  assert.deepEqual(selectedRange("6559", "6559", child), { startFrame: 6559, endFrame: 6560 });
  assert.equal(selectedRange("5941", "5940", child), null);
  assert.equal(readFrame("1", { fps: null, totalFrames: 30 }), null);
  assert.equal(playbackFrame(6560 / 24, child), 6559);
  assert.deepEqual(previewWindow({ startFrame: 0, endFrame: 1 }, child), { start: 0, end: 49 / 24 });
  assert.equal(previewWindow({ startFrame: 6559, endFrame: 6560 }, child).end, 6560 / 24);
});

test("same-clock comparisons require verified direct lineage and matching program bounds", () => {
  const range = { startFrame: 5936, endFrame: 6007 };
  assert.equal(sameProgramGrid(child, parent), true);
  assert.equal(sameProgramGrid(parent, child), true);
  assert.equal(sameProgramGrid(sibling, child), false);
  assert.equal(sameProgramGrid(child, { ...parent, mediaUrl: null }), false);
  assert.equal(sameProgramGrid(child, { ...parent, totalFrames: 6600 }), false);
  assert.equal(comparisonRange(child, parent, range), null);
  assert.deepEqual(comparisonPreview(child, parent, range), { ...range, method: "same-clock" });
  assert.equal(comparisonRange(child, sibling, range, null), null);
  const watched = { ...child, evidenceSha256: "a1" }, other = { ...sibling, evidenceSha256: "b1" };
  const manual = { watchedSha: child.sha256, comparedSha: sibling.sha256, watchedFrame: 5936, watchedEndFrame: 6007,
    comparedFrame: 100, watchedEvidenceSha: watched.evidenceSha256, comparisonEvidenceSha: other.evidenceSha256 };
  assert.deepEqual(comparisonRange(watched, other, range, manual), { startFrame: 100, endFrame: 171, method: "manual" });
  assert.equal(comparisonRange(watched, other, { ...range, startFrame: 5937 }, manual), null);
  assert.equal(comparisonRange({ ...watched, sha256: "d".repeat(64) }, other, range, manual), null);
  assert.equal(comparisonRange(watched, other, range, { ...manual, comparedFrame: 6559 }), null);
});

test("evidence keeps the two sides of frame 144 and maps only unit-rate spans, including overlap", () => {
  const v = { fps: 24, sampleRate: 48000, sections: [], visualSpans: [
    { shot: "front", startFrame: 0, endFrame: 144, sourceStartFrame: 0, sourceDurationFrames: 144 },
    { shot: "tail", startFrame: 144, endFrame: 192, sourceStartFrame: 144, sourceDurationFrames: 48 },
    { shot: "retime", startFrame: 140, endFrame: 148, sourceStartFrame: 100, sourceDurationFrames: 4 },
    { shot: "still", startFrame: 140, endFrame: 148, sourceStartFrame: null, sourceDurationFrames: null },
  ], audioSpans: [
    { startSample: 0, endSample: 288000, sourceStartSample: 4000, sourceDurationSamples: 288000 },
    { startSample: 288000, endSample: 384000, sourceStartSample: 288000, sourceDurationSamples: 96000 },
  ] };
  const ev = evidenceAtRange(v, { startFrame: 143, endFrame: 145 });
  assert.deepEqual(ev.visualSpans.map(s => s.selectedSourceRange), [[143, 144], [144, 145], null, null]);
  assert.deepEqual(ev.audioSpans.map(s => s.selectedProgramRange), [[286000, 288000], [288000, 290000]]);
  assert.deepEqual(ev.audioSpans.map(s => s.selectedSourceRange), [[290000, 292000], [288000, 290000]]);
  assert.equal(evidenceAtRange(v, { startFrame: 144, endFrame: 145 }).visualSpans.some(s => s.shot === "front"), false);
  const legacy = { ...v, visualSpans: [], audioSpans: [], sections: [
    { startFrame: 0, endFrame: 10, kind: "copy" }, { startFrame: 10, endFrame: 15, kind: "bridge" },
    { startFrame: 15, endFrame: 20, kind: "design", source: "patch.mp4" },
  ] };
  const patch = evidenceAtRange(legacy, { startFrame: 15, endFrame: 16 });
  assert.equal(patch.sections.length, 1);
  assert.equal(patch.sections[0].kind, "design");
  assert.deepEqual(patch.visualSpans, []);
});

test("saving an opinion rechecks both the exact watched media and the supporting edit or timeline evidence", () => {
  const draft = { ...child, evidenceSha256: "e".repeat(64) };
  assert.equal(sameRevisionEvidence(draft, { ...draft }), true);
  assert.equal(sameRevisionEvidence(draft, { ...draft, evidenceSha256: "f".repeat(64) }), false);
  assert.equal(sameRevisionEvidence(draft, { ...draft, baseSha256: "c".repeat(64) }), false);
  assert.equal(sameRevisionEvidence(child, { ...child }), false);
  const timeline = { ...parent, timelineFingerprint: "f".repeat(64) };
  assert.equal(sameRevisionEvidence(timeline, { ...timeline }), true);
});

test("decisions preserve the original selection and return only to its verified declared base", () => {
  const watched = { ...child, evidenceSha256: "1".repeat(64) };
  const base = { ...parent, evidenceSha256: "2".repeat(64) };
  const other = { ...sibling, evidenceSha256: "3".repeat(64) };
  const note = { watchedSha: watched.sha256, watchedEvidenceSha: watched.evidenceSha256, declaredBaseSha: base.sha256,
    comparisonSha: base.sha256, comparisonEvidenceSha: base.evidenceSha256, startFrame: 48, endFrame: 50 };
  for (const verdict of ["returnToBase", "adopt", "exception"]) assert.throws(() => decisionBinding(note, watched, base, null, verdict));
  const origin = { watchedSha: watched.sha256, comparedSha: base.sha256, watchedFrame: 48, watchedEndFrame: 50, comparedFrame: 24,
    watchedEvidenceSha: watched.evidenceSha256, comparisonEvidenceSha: base.evidenceSha256 };
  const back = decisionBinding(note, watched, base, origin, "returnToBase");
  assert.equal(back.targetSha, base.sha256);
  assert.deepEqual(back.comparisonRange, { startFrame: 24, endFrame: 26, method: "manual" });
  assert.deepEqual(comparisonPreview(watched, base, { startFrame: 48, endFrame: 50 }, origin), back.comparisonRange);
  assert.throws(() => decisionBinding(note, watched, base, { ...origin, watchedEndFrame: 51 }, "returnToBase"));
  assert.throws(() => decisionBinding(note, watched, base, { ...origin, comparisonEvidenceSha: "stale" }, "returnToBase"));
  assert.equal(decisionBinding(note, watched, base, null, "verify").comparisonRange, null);
  for (const candidate of [null, other]) assert.throws(() => decisionBinding(note, watched, candidate, null, "returnToBase"));
  assert.throws(() => decisionBinding(note, watched, { ...base, evidenceSha256: other.evidenceSha256 }, null, "adopt"));
  const anchor = { ...origin, comparedSha: other.sha256, comparisonEvidenceSha: other.evidenceSha256, comparedFrame: 7 };
  const alternate = decisionBinding(note, watched, other, anchor, "trim");
  assert.deepEqual(alternate.comparisonRange, { startFrame: 7, endFrame: 9, method: "manual" });
  assert.equal(alternate.comparisonEvidenceSha, other.evidenceSha256);
  assert.equal(decisionBinding(note, watched, other, { ...anchor, watchedFrame: 100 }, "pending").alignmentStatus, "unaligned");
  assert.equal(decisionBinding(note, watched, null, null, "verify").alignmentStatus, "not-selected");
});

test("whole-cut revision evidence preserves design and bridge ranges and the receipt audio finding", () => {
  const sections = ["copy", "bridge", "design"].map((kind, i) => ({ kind, startFrame: i, endFrame: i + 1 }));
  const version = { ...child, kind: "edit", sections, audioMatch: false, audioEvidence: "decoded",
    evidenceSha256: "7".repeat(64) };
  assert.deepEqual(editSummary(version), { evidenceSha256: version.evidenceSha256, baseSha256: child.baseSha256,
    changedSections: sections.slice(1), audioMatch: false, audioEvidence: "decoded" });
  assert.equal(editSummary({ ...version, kind: "timeline" }), null);
});

test("concurrent notes and subsequent decisions remain bound to their watched bytes", () => {
  const db = new Map();
  const storage = { key: i => [...db.keys()][i], get length() { return db.size; },
    getItem: key => db.get(key) ?? null, setItem: (key, value) => db.set(key, value) };
  const original = { id: "one", kind: "note", at: "2026-12-05T12:00Z", watchedSha: child.sha256,
    startFrame: 5941, endFrame: 5942, text: "门口不如上一版", issue: "cut" };
  addReviewRecord(storage, original);
  addReviewRecord(storage, { ...original, id: "two", text: "第二条" });
  addReviewRecord(storage, { ...original, watchedSha: parent.sha256, text: "别的版本" });
  addReviewRecord(storage, { id: "choice", kind: "decision", noteId: "one", watchedSha: child.sha256,
    at: "2026-12-06T12:00Z", verdict: "exception", reason: "限本镜" });
  assert.throws(() => addReviewRecord(storage, { ...original, text: "覆盖" }));
  assert.deepEqual(loadReviewRecords(storage, child.sha256).map(r => r.id), ["one", "two", "choice"]);
  assert.equal(loadReviewRecords(storage, child.sha256)[0].text, "门口不如上一版");
  assert.equal(loadReviewRecords(storage, parent.sha256)[0].text, "别的版本");
});
