import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdtemp, mkdir, rename, rm, symlink, unlink, writeFile } from "node:fs/promises";
import { createServer, get } from "node:http";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { createDirectorReviewHandler } from "../scripts/director-review-api.mjs";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");
function receipt(data) {
  return { sha256: hash(data), base_sha256: hash("older cut"), total_frames: 18, continuous_24fps: true,
    all_rendered_frames_verified: true, audio_decode_and_packets_match_v4: true,
    sections: [
      { start: 0, end_exclusive: 6, mode: "copy", source: "earlier.mp4" },
      { start: 6, end_exclusive: 14, mode: "design", source: "patch.mp4", patch_sha256: hash("patch") },
      { start: 14, end_exclusive: 18, mode: "bridge", source: "earlier.mp4" },
    ] };
}

async function fixture(t, options = {}) {
  const root = await mkdtemp(path.join(tmpdir(), "director-review-"));
  const initialDirectory = path.join(root, "cuts");
  await mkdir(initialDirectory);
  const handler = createDirectorReviewHandler({ repoRoot: root, initialDirectory, ...options });
  const server = createServer((req, res) => handler(req, res, () => { res.writeHead(404).end(); }));
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const origin = `http://127.0.0.1:${server.address().port}`;
  const call = (endpoint, options) => fetch(origin + "/api/director-review/" + endpoint, options);
  t.after(async () => {
    const closed = new Promise(resolve => server.close(resolve));
    server.closeAllConnections();
    await closed;
    await rm(root, { force: true, recursive: true });
  });
  const { folders } = await (await call("folders")).json();
  assert.equal(folders.length, 1);
  return { dir: initialDirectory, root, id: folders[0].id, call, origin };
}
async function writeCut(dir, title, data, report = receipt(data)) {
  await writeFile(path.join(dir, title + ".mp4"), data);
  await writeFile(path.join(dir, title + ".qa.json"), JSON.stringify(report));
  return report.sha256;
}

test("read-only review lists evidence hints, binds bytes and serves byte ranges including large open-ended GET and HEAD", async t => {
  const { dir, id, call, origin } = await fixture(t);
  const bytes = Buffer.alloc(2 * 1024 * 1024 + 177, 97);
  const sha = await writeCut(dir, "成片", bytes);
  await writeFile(path.join(dir, "not-evidence.txt"), "unrelated");
  await writeFile(path.join(dir, "unrelated.mp4"), "unknown");
  const catalog = await (await call(id + "/versions")).json();
  assert.deepEqual(catalog.versions, [{ sha256: sha, title: "成片.mp4", baseSha256: hash("older cut"), fps: 24, totalFrames: 18, kind: "edit" }]);
  assert.deepEqual(catalog.warnings, []);
  const version = await (await call(id + "/versions/" + sha)).json();
  assert.equal(version.audioEvidence, "decoded_and_packets");
  assert.equal(version.audioMatch, true);
  assert.deepEqual(version.sections.map(row => [row.startFrame, row.endFrame, row.kind]), [[0,6,"copy"],[6,14,"design"],[14,18,"bridge"]]);
  assert.equal(version.sections[1].sourceSha256, hash("patch"));
  assert(!JSON.stringify(version).includes(dir));
  const media = origin + version.mediaUrl;
  const partial = await fetch(media, {headers:{Range:"bytes=5-8"}});
  assert.equal(partial.status, 206);
  assert.equal(partial.headers.get("content-range"), `bytes 5-8/${bytes.length}`);
  assert.equal((await partial.arrayBuffer()).byteLength, 4);
  const head = await fetch(media, {method:"HEAD", headers:{Range:"bytes=9-"}});
  assert.equal(head.status, 206);
  assert.equal(head.headers.get("content-length"), String(bytes.length-9));
  assert.equal((await head.arrayBuffer()).byteLength, 0);
  const whole = await fetch(media);
  assert.equal(hash(Buffer.from(await whole.arrayBuffer())), sha);
  const invalid = await fetch(media, {headers:{Range:`bytes=${bytes.length}-`}});
  assert.equal(invalid.status, 416);
});

test("replacing a previously opened file with same-sized bytes revokes both detail and earlier media URL", async t => {
  const { dir, id, call } = await fixture(t);
  const sha = await writeCut(dir, "version", "good");
  assert.equal((await call(id + "/versions/" + sha)).status, 200);
  await writeFile(path.join(dir, "replacement"), "oops");
  await rename(path.join(dir, "replacement"), path.join(dir, "version.mp4"));
  assert.equal((await call(id + "/versions/" + sha)).status, 409);
  assert.equal((await call(id + "/media/" + sha)).status, 409);
  await writeFile(path.join(dir, "version.mp4"), "good");
  assert.equal((await call(id + "/versions/" + sha)).status, 200);
});

test("incomplete coverage, symlinks and conflicting receipts are unavailable; stale evidence cannot publish earlier detail", async t => {
  const {dir, root, id, call} = await fixture(t);
  const row = receipt("foo");
  const sha = await writeCut(dir, "cut", "foo", row);
  assert.equal((await call(id + "/versions/" + sha)).status, 200);
  const other = receipt("bar");
  other.sections[1].start = 5;
  await writeCut(dir, "overlap", "bar", other);
  await symlink(path.join(root, "private.mp4"), path.join(dir, "linked.mp4"));
  await writeFile(path.join(root, "private.mp4"), "private");
  await writeFile(path.join(dir,"linked.qa.json"), JSON.stringify(receipt("private")));
  await writeFile(path.join(root,"hidden.json"), JSON.stringify(receipt("secret")));
  await symlink(path.join(root,"hidden.json"),path.join(dir,"hidden.qa.json"));
  const conflicting = { ...row, base_sha256: hash("other parent") };
  await writeCut(dir,"other-cut", "foo",conflicting);
  const list = await (await call(id + "/versions")).json();
  assert.equal(list.versions.length, 0);
  assert(list.warnings.length > 0);
  assert.equal((await call(id + "/media/" + sha)).status, 404);
  await unlink(path.join(dir,"other-cut.qa.json"));
  assert.equal((await call(id + "/versions/" + sha)).status, 200);
  row.sections[1].source = "../secret.mp4";
  await writeFile(path.join(dir,"cut.qa.json"), JSON.stringify(row));
  assert.equal((await call(id + "/versions/" + sha)).status, 404);
});

test("receipts do not invent audio fidelity or source identity", async t => {
  const {dir,id,call} = await fixture(t);
  const r = receipt("foo");
  delete r.audio_decode_and_packets_match_v4;
  delete r.sections[1].patch_sha256;
  await writeCut(dir,"cut","foo",r);
  const read = async () => (await call(id + "/versions/" + r.sha256)).json();
  assert.equal((await read()).audioMatch,null);
  assert.equal((await read()).sections[1].sourceSha256,null);
  r.audio_decode_matches_v4=false;
  await writeFile(path.join(dir,"cut.qa.json"), JSON.stringify(r));
  const v = await read();
  assert.equal(v.audioMatch,false);
  assert.equal(v.audioEvidence,"decoded");
});

test("a duplicate property cannot silently replace a receipt's time interval", async t => {
  const { dir, id, call } = await fixture(t);
  const original = receipt("valid picture");
  await writeCut(dir, "dup", "valid picture", original);
  const text = JSON.stringify(original).replace('"start":0', '"start":8,"start":0');
  await writeFile(path.join(dir, "dup.qa.json"), text);
  const index = await (await call(id + "/versions")).json();
  assert.deepEqual(index.versions, []);
  assert.equal((await call(id + "/versions/" + original.sha256)).status, 404);
});

test("native picker requires same-origin bodyless localhost POST and exposes only opaque directory identity", async t => {
  let selected = null, calls = 0;
  const {root,dir,call,origin,id} = await fixture(t, {chooseDirectory: async () => { calls++; return selected; }});
  const headers = {Origin:origin, "X-AI-Video-Action":"choose-review-folder"};
  for (const options of [{method:"POST"}, {method:"POST",headers:{...headers,Origin:"https://other.invalid"}},
    {method:"POST",headers,body:JSON.stringify({directory:root})}]) {
    assert.equal((await call("folders",options)).status,403,JSON.stringify(options));
  }
  assert.equal((await call("folders?directory=any",{method:"POST",headers})).status,400);
  const wrongHost = await new Promise((resolve, reject) => {
    get(origin + "/api/director-review/folders", { headers: { Host: "other.invalid" } }, result => {
      result.resume(); resolve(result.statusCode);
    }).on("error", reject);
  });
  assert.equal(wrongHost, 403);
  assert.equal(calls,0);
  assert.deepEqual(await (await call("folders",{method:"POST",headers})).json(),{folder:null});
  selected=dir;
  const original=await (await call("folders",{method:"POST",headers})).json();
  assert.deepEqual(original,{folder:{id,label:"cuts"}});
  selected=path.join(root,"another");await mkdir(selected);
  const next=await (await call("folders",{method:"POST",headers})).json();
  assert.equal(next.folder.label,"another");
  assert.notEqual(next.folder.id,id);
  selected=path.join(root,"linked");await symlink(dir,selected);
  assert.equal((await call("folders",{method:"POST",headers})).status,503);
});

test("replacement of the operator-selected directory is not followed",async t=>{
  const {root,dir,id,call}=await fixture(t);
  const sha=await writeCut(dir,"cut","good");
  assert.equal((await call(id+"/versions/"+sha)).status,200);
  await rename(dir,path.join(root,"removed"));
  await mkdir(dir);
  await writeCut(dir,"cut","good");
  assert.equal((await call(id+"/versions")).status,503);
});

test("catalog reports a bounded scan explicitly and never returns a partial lineage", async t => {
  const { dir, id, call } = await fixture(t);
  for (let i = 0; i <= 256; i++) await writeFile(path.join(dir, i + ".qa.json"), "{}");
  const response = await call(id + "/versions");
  assert.equal(response.status, 422);
  assert.equal((await response.json()).error.code, "REVIEW_DIRECTORY_LIMIT");
});
