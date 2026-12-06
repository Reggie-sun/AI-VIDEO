import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdtemp, rm, symlink, unlink, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { createDirectorReviewHandler } from "../scripts/director-review-api.mjs";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const original = "shot footage";
const sha = hash(original);
const verdictFile = "original-judgment.json";
const listeningFile = "review-notes.md";
const verdict = JSON.stringify({ sha256: sha, outcome: "FAIL" });
const listening = "Recorded viewing observation with no formal release approval";

function report() {
  const window = { startMs: 500, endMs: 900 };
  return {
    schema: "ai-video-director-shot-review/1",
    media: { sha256: sha, bytes: original.length, fps: 24, totalFrames: 24, durationMs: 1000 },
    shotId: "SHOT01", scene: "现场", takeLabel: "第二条",
    sources: [
      { id: "orig", label: "原始验片", file: verdictFile, sha256: hash(verdict) },
      { id: "human", label: "听审记录", file: listeningFile, sha256: hash(listening) },
    ],
    observations: [
      { id: "action", label: "场面因果", kind: "action", verdict: "FAIL", observation: "门自行打开。", sourceId: "orig",
        window, repair: "replace_or_reshoot", action: { completion: "没有推门", contact: "未接触" } },
      { id: "line", label: "台词", kind: "dialogue", verdict: "NOT_EVALUATED", observation: "听写冲突。", sourceId: "orig",
        repair: "listen_same_take", dialogue: { line: "龙哥", onScreen: false },
        transcripts: [
          { sourceId: "orig", label: "转写 A", text: "龙哥", window: { startMs: 20, endMs: 150 } },
          { sourceId: "human", label: "转写 B", text: "另一个字", window },
        ] },
    ],
    windows: [{ kind: "usable", window, sourceId: "human", reason: "用于反应镜头" }],
    decisions: [
      { kind: "human_listening", observationId: "line", observation: "声音自然。", sourceId: "human" },
      { kind: "scoped_use", observationId: "action", observation: "仅本镜可用。", sourceId: "human", window, speed: 2 },
    ],
  };
}

async function fixture(t) {
  const dir = await mkdtemp(path.join(tmpdir(), "director-shot-review-"));
  const handler = createDirectorReviewHandler({ repoRoot: dir, initialDirectory: dir });
  const server = createServer((req, res) => handler(req, res, () => res.writeHead(404).end()));
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  t.after(async () => {
    const closed = new Promise(resolve => server.close(resolve));
    server.closeAllConnections();
    await closed;
    await rm(dir, { force: true, recursive: true });
  });
  const origin = `http://127.0.0.1:${server.address().port}`;
  const api = origin + "/api/director-review/";
  const { folders: [{ id }] } = await (await fetch(api + "folders")).json();
  async function write(name, data) { await writeFile(path.join(dir, name), data); }
  await write(verdictFile, verdict);
  await write(listeningFile, listening);
  await write("试片.mp4", original);
  const shotReview = "试片.shot-review.json";
  const save = (data, name = shotReview) => write(name, JSON.stringify(data));
  await save(report());
  return { dir, write, save, sha, origin, shotReview, catalog: () => fetch(api + id + "/versions"),
    detail: () => fetch(api + id + "/versions/" + sha),
    media: options => fetch(api + id + "/media/" + sha, options) };
}

test("returns the original verdict, independent listening, precise scoped use and bounded playback", async t => {
  const f = await fixture(t);
  const list = await (await f.catalog()).json();
  assert.equal(list.versions[0].sha256, sha);
  assert.equal(list.versions[0].kind, "shot-review");
  assert.deepEqual(list.warnings, []);
  const version = await (await f.detail()).json();
  assert.equal(version.kind, "shot-review");
  assert.equal(version.mediaStatus, "available");
  assert.equal(version.durationMs, 1000);
  assert.equal(version.shotReview.durationMs, 1000);
  assert.equal(version.evidenceSha256, hash(JSON.stringify(report())));
  assert.equal(version.shotReview.evidenceSha256, version.evidenceSha256);
  assert.equal(version.shotReview.shotId, "SHOT01");
  assert.equal(version.shotReview.observations[0].verdict, "FAIL");
  assert.equal(version.shotReview.observations[1].verdict, "NOT_EVALUATED");
  assert.deepEqual(version.shotReview.observations[1].transcripts, report().observations[1].transcripts);
  assert.deepEqual(version.shotReview.decisions, report().decisions);
  assert.deepEqual(version.shotReview.windows, report().windows);
  assert.deepEqual(version.shotReview.sources[0], { id: "orig", label: "原始验片", sha256: hash(verdict) });
  assert(!JSON.stringify(version).includes(f.dir));
  assert(!JSON.stringify(version).includes(listeningFile));
  const playback = await fetch(f.origin + version.mediaUrl, { headers: { Range: "bytes=3-5" } });
  assert.equal(playback.status, 206);
  assert.equal(await playback.text(), original.slice(3, 6));
});

test("archives missing media and rejects both byte-count and digest mismatches", async t => {
  const f = await fixture(t);
  for (const [replacement, mediaStatus, response] of [[null, "missing", 404], ["short", "mismatch", 409],
    ["bad! footage", "mismatch", 409], [original, "available", 206]]) {
    if (replacement === null) await unlink(path.join(f.dir, "试片.mp4"));
    else await f.write("试片.mp4", replacement);
    const detail = await f.detail();
    assert.equal(detail.status, 200);
    const archived = await detail.json();
    assert.equal(archived.mediaStatus, mediaStatus);
    assert.equal(Boolean(archived.mediaUrl), mediaStatus === "available");
    assert.equal(archived.shotReview.observations[0].verdict, "FAIL");
    assert.equal((await f.media({ headers: { Range: "bytes=1-2" } })).status, response);
  }
  const inconsistentCount = report();
  inconsistentCount.media.bytes++;
  await f.save(inconsistentCount);
  assert.equal((await (await f.detail()).json()).mediaStatus, "mismatch");
});

test("requires every source hash and a source that cites the reviewed MP4", async t => {
  const f = await fixture(t);
  assert.equal((await f.detail()).status, 200);
  await f.write(listeningFile, "changed transcript");
  assert.equal((await f.detail()).status, 404);
  assert.equal((await f.media()).status, 404);
  await f.write(listeningFile, listening);
  assert.equal((await f.detail()).status, 200);
  const wrongTake = JSON.stringify({ sha256: hash("different clip") });
  await f.write(verdictFile, wrongTake);
  const row = report();
  row.sources[0].sha256 = hash(wrongTake);
  await f.save(row);
  assert.equal((await f.detail()).status, 404);
  const longerDigest = JSON.stringify({ sha256: sha + "a" });
  await f.write(verdictFile, longerDigest);
  row.sources[0].sha256 = hash(longerDigest);
  await f.save(row);
  assert.equal((await f.detail()).status, 404);
  await unlink(path.join(f.dir, verdictFile));
  await symlink(listeningFile, path.join(f.dir, verdictFile));
  row.sources[0].sha256 = hash(listening);
  await f.save(row);
  assert.equal((await f.detail()).status, 404);
});

test("rejects unknown evidence IDs, unscoped decisions, unsafe paths and impossible ranges", async t => {
  const f = await fixture(t);
  const changes = [
    row => { row.observations[0].sourceId = "missing"; },
    row => { row.observations[1].transcripts[1].window.endMs = 1001; },
    row => { row.windows[0].window = { startMs: 500, endMs: 500 }; },
    row => { row.sources[0].file = "../file.json"; },
    row => { row.decisions[1].observationId = "another-shot"; },
    row => { delete row.decisions[1].window; },
    row => { row.decisions[1].verdict = "PASS"; },
    row => { delete row.media.durationMs; },
  ];
  for (const change of changes) {
    const row = report();
    change(row);
    await f.save(row);
    const index = await (await f.catalog()).json();
    assert.equal(index.versions.length, 0);
    assert.equal(index.warnings.length, 1);
    assert.equal((await f.detail()).status, 404);
  }
});

test("uses duration on the source presentation clock even when average FPS and frame count imply another bound", async t => {
  const f = await fixture(t);
  const row = report();
  row.media.durationMs = 1280;
  row.media.fps = 23.95;
  row.windows[0].window = { startMs: 1180, endMs: 1280 };
  await f.save(row);
  const version = await (await f.detail()).json();
  assert.equal(version.durationMs, 1280);
  assert.equal(version.shotReview.durationMs, 1280);
  assert.equal(version.shotReview.windows[0].window.endMs, 1280);
  row.windows[0].window.endMs++;
  await f.save(row);
  assert.equal((await f.detail()).status, 404);
});

test("a validated shot attachment preserves an existing edit and disappears on conflict", async t => {
  const f = await fixture(t);
  const editReport = { sha256: sha, base_sha256: hash("base"), total_frames: 24, continuous_24fps: true,
    all_rendered_frames_verified: true, sections: [{ start: 0, end_exclusive: 24, mode: "copy", source: "base.mp4" }] };
  await f.write("试片.qa.json", JSON.stringify(editReport));
  let version = await (await f.detail()).json();
  assert.equal(version.kind, "edit");
  assert.equal(version.evidenceSha256, hash(JSON.stringify(editReport)));
  assert.equal(version.shotReview.evidenceSha256, hash(JSON.stringify(report())));
  assert.equal(version.baseSha256, editReport.base_sha256);

  await f.save(report(), "另一个提案.shot-review.json");
  const list = await (await f.catalog()).json();
  assert.equal(list.versions.length, 1);
  assert.equal(list.versions[0].kind, "edit");
  assert.equal(list.warnings.length, 1);
  version = await (await f.detail()).json();
  assert.equal(version.kind, "edit");
  assert.equal(version.shotReview, undefined);
  assert.equal((await f.media()).status, 200);

  await unlink(path.join(f.dir, "另一个提案.shot-review.json"));
  const collision = report();
  collision.media.fps = 30;
  await f.save(collision);
  version = await (await f.detail()).json();
  assert.equal(version.kind, "edit");
  assert.equal(version.shotReview, undefined);

  await f.save(report());
  await f.write(listeningFile, "tampered");
  version = await (await f.detail()).json();
  assert.equal(version.kind, "edit");
  assert.equal(version.shotReview, undefined);
  assert.equal((await f.media()).status, 200);
});
