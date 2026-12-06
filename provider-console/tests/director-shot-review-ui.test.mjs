import assert from "node:assert/strict";
import test from "node:test";
import { fileURLToPath } from "node:url";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";
import { comparisonPreview, comparisonRange, decisionBinding, hasFrameGrid, playbackFrame, readFrame,
  sameRevisionEvidence, shotClock, shotReviewBinding, shotTimeRange, shotWindowRange } from "../src/director-review-model.js";

const source = { id: "analysis", label: "原报告", sha256: "a".repeat(64) };
const listeningSource = { id: "operator", label: "听审记录", sha256: "d".repeat(64) };
const finding = { id: "direction", label: "方向与完成态", kind: "action", verdict: "FAIL",
  observation: "人物折回上楼，缺少下楼到达。", window: { startMs: 500, endMs: 6550 }, sourceId: source.id,
  repair: "replace_or_reshoot", action: { direction: "折返", completion: "未下楼到达" } };
const dialogue = { id: "line", label: "对白", kind: "dialogue", verdict: "NOT_EVALUATED",
  observation: "自动证据有冲突。", sourceId: source.id, repair: "listen_same_take",
  dialogue: { line: "龙哥", onScreen: false },
  transcripts: [
    { sourceId: source.id, label: "base", text: "龙哥", window: { startMs: 0, endMs: 1000 } },
    { sourceId: source.id, label: "medium", text: "另一条结果", window: { startMs: 13680, endMs: 15080 } },
  ] };
const shotReview = { scene: "楼梯", shotId: "S01", takeLabel: "二条",
  evidenceSha256: "b".repeat(64), sources: [source, listeningSource], observations: [finding, dialogue],
  windows: [{ kind: "usable", window: { startMs: 1083, endMs: 3833 }, reason: "只取前段", sourceId: source.id }],
  decisions: [
    { kind: "human_listening", observationId: dialogue.id, observation: "人耳听到末段一次。", sourceId: listeningSource.id },
    { kind: "scoped_use", observationId: finding.id, observation: "此镜沿用。", sourceId: source.id,
      window: { startMs: 1083, endMs: 3833 }, speed: 2 },
  ] };
const version = { kind: "shot-review", baseSha256: null, mediaStatus: "available", mediaUrl: "/verified",
  sha256: "c".repeat(64), evidenceSha256: shotReview.evidenceSha256, fps: 24, totalFrames: 362, durationMs: 15152, shotReview };

test("a raw finding binds milliseconds independently of average FPS and frame count", () => {
  const interval = shotTimeRange("0:00.500", "6.55", version);
  assert.deepEqual(interval, { startMs: 500, endMs: 6550 });
  assert.equal(shotClock(1083), "0:01.083");
  assert.deepEqual(shotTimeRange("15.150", "15.152", version), { startMs: 15150, endMs: 15152 });
  assert.deepEqual(shotTimeRange("15.151", "", version), { startMs: 15151, endMs: 15152 });
  assert.equal(shotTimeRange("0.5", "15.153", version), null);
  assert.equal(shotTimeRange("6.550", "0.500", version), null);
  const binding = shotReviewBinding(version, finding.id, interval);
  assert.deepEqual(binding, { shotId: "S01", evidenceSha256: shotReview.evidenceSha256, findingId: "direction",
    observation: finding.observation, verdict: "FAIL", window: finding.window, source });
  assert.throws(() => shotReviewBinding(version, finding.id, { ...interval, startMs: 501 }), /选段与原观察区间不同/);
  assert.deepEqual(shotReviewBinding(version, null, interval), { shotId: "S01", evidenceSha256: shotReview.evidenceSha256 });
});

test("a report attached to an edited version preserves the supplied time while binding the program frame range", () => {
  const edit = { ...version, kind: "edit" };
  const range = shotWindowRange(finding.window, edit);
  assert.deepEqual(range, { startFrame: 12, endFrame: 158 });
  assert.deepEqual(shotReviewBinding(edit, finding.id, range).window, { startMs: 500, endMs: 6550 });
  assert.throws(() => shotReviewBinding(edit, finding.id, { ...range, startFrame: 13 }), /选段与原观察区间不同/);
});

test("VFR raw takes cannot acquire frame-based positions or serve as program comparisons", () => {
  const raw = { ...version, fps: 23.711 };
  const edit = { ...version, kind: "edit", baseSha256: raw.sha256, sha256: "e".repeat(64) };
  const range = { startFrame: 12, endFrame: 16 };
  const manual = { watchedSha: edit.sha256, comparedSha: raw.sha256, watchedFrame: 12, watchedEndFrame: 16,
    comparedFrame: 5, watchedEvidenceSha: edit.evidenceSha256, comparisonEvidenceSha: raw.evidenceSha256 };
  assert.equal(hasFrameGrid(raw), false);
  assert.equal(readFrame("0:06.550", raw), null);
  assert.equal(playbackFrame(6.55, raw), null);
  assert.equal(comparisonRange(edit, raw, range, manual), null);
  assert.equal(comparisonPreview(edit, raw, range, manual), null);
  assert.deepEqual(shotTimeRange("6.55", "9.5", raw), { startMs: 6550, endMs: 9500 });
});

test("updated or missing shot evidence invalidates the previous finding without rewriting its original ruling", () => {
  const interval = finding.window;
  const binding = shotReviewBinding(version, finding.id, interval);
  const note = { watchedSha: version.sha256, watchedEvidenceSha: version.evidenceSha256,
    declaredBaseSha: null, sourceWindow: interval, shotReview: binding };
  const decision = decisionBinding(note, version, null, null, "exception");
  assert.deepEqual(decision.shotReview, binding);
  assert.equal(decision.shotReview.verdict, "FAIL");
  assert.equal(decision.targetSha, version.sha256);
  assert.deepEqual(decision.sourceWindow, interval);
  const changed = { ...version, shotReview: { ...shotReview, evidenceSha256: "f".repeat(64) } };
  assert.equal(sameRevisionEvidence(version, changed), false);
  assert.equal(sameRevisionEvidence(version, { ...version, mediaUrl: null }), false);
  assert.throws(() => decisionBinding(note, changed, null, null, "exception"), /逐镜证据已变化/);
  assert.throws(() => decisionBinding(note, { ...version, shotReview: undefined }, null, null, "exception"), /逐镜证据已变化/);
  assert.throws(() => decisionBinding(note, { ...version, mediaUrl: null }, null, null, "exception"), /裁决须绑定同一原片/);
});

test("the shot panel preserves distinct proof layers and reserves playback controls for available bytes", async () => {
  const server = await createServer({ root: fileURLToPath(new URL("..", import.meta.url)), configFile: false,
    server: { middlewareMode: true, watch: null }, appType: "custom", optimizeDeps: { noDiscovery: true } });
  try {
    const { DirectorShotReview } = await server.ssrLoadModule("/src/director-shot-review.jsx");
    const render = (data) => renderToStaticMarkup(React.createElement(DirectorShotReview, { version: data }));
    const html = render(version);
    for (const label of ["逐镜问题", "回放问题区间", "记入导演意见", "原判 FAIL", "原判 NOT_EVALUATED",
      "查找替换素材，仍缺时补拍", "对同一原片补听审", "0.000–1.000 秒", "13.680–15.080 秒",
      "原片区间", "既有人耳判断", "1.083–3.833 秒", "本镜采用记录", "2×", "画外"]) assert.ok(html.includes(label), label);
    const missing = render({ ...version, mediaStatus: "missing", mediaUrl: null });
    assert.match(missing, /本机缺少对应原片/);
    assert.match(missing, /既有人耳判断/);
    assert.doesNotMatch(missing, /<button|<video/);
    const mismatch = render({ ...version, mediaStatus: "mismatch", mediaUrl: null });
    assert.match(mismatch, /原片与审片凭据不符/);
    assert.doesNotMatch(mismatch, /<button|<video/);
  } finally { await server.close(); }
});
