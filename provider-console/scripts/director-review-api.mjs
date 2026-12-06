import { execFile } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import { constants } from "node:fs";
import { access, lstat, open, opendir, realpath } from "node:fs/promises";
import path from "node:path";
import { promisify } from "node:util";
import { isDigest, parseShotReview, positiveInteger as frameCount, safeName, shotReviewSuffix } from "./director-shot-review-contract.mjs";
import { sendMedia, validatedMedia } from "./runs-api.mjs";

const exec = promisify(execFile);
const prefix = "/api/director-review";
const identity = (s) => [s.dev, s.ino, s.mtimeNs, s.ctimeNs].map(String).join("/");
class ReviewDirectoryLimit extends Error {}

function json(res, status, value) {
  const body = JSON.stringify(value);
  res.statusCode = status;
  res.setHeader("Cache-Control", "no-store");
  res.setHeader("Content-Type", "application/json; charset=utf-8");
  res.setHeader("Content-Length", Buffer.byteLength(body));
  res.end(body);
}
function error(res, status, code, message) {
  return json(res, status, { error: { code, message } });
}

async function pickDirectory() {
  try {
    const { stdout } = await exec("zenity", ["--file-selection", "--directory", "--title=选择剪辑凭据与成片所在目录"],
      { timeout: 120000, maxBuffer: 16384 });
    return stdout.replace(/\r?\n$/, "");
  } catch (cause) {
    if (cause.code === 1 && !cause.stderr?.trim()) return null;
    throw cause;
  }
}

async function timelineProjection(repoRoot, directory) {
  let python = process.env.AI_VIDEO_PYTHON;
  if (!python) {
    const local = path.join(repoRoot, ".venv", "bin", "python");
    python = await access(local, constants.X_OK).then(() => local, () => "python");
  }
  const { stdout } = await exec(python, ["-m", "ai_video.director_review_timeline", "--directory", directory], {
    cwd: repoRoot, timeout: 30000, maxBuffer: 4 * 1024 * 1024,
    env: { PATH: process.env.PATH, LANG: "C.UTF-8", PYTHONPATH: path.join(repoRoot, "src"), PYTHONDONTWRITEBYTECODE: "1" },
  });
  return JSON.parse(stdout);
}

async function readEvidence(root, name) {
  const source = path.join(root, name);
  const file = await open(source, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
  try {
    const stat = await file.stat({ bigint: true });
    if (!stat.isFile() || stat.size <= 0n || stat.size > 1048576n
      || await realpath(`/proc/self/fd/${file.fd}`) !== source) throw new Error("invalid receipt");
    const buffer = Buffer.alloc(Number(stat.size));
    const { bytesRead } = await file.read(buffer, 0, buffer.length, 0);
    if (bytesRead !== buffer.length || identity(await file.stat({ bigint: true })) !== identity(stat)) throw new Error("changed");
    return { buffer, evidenceSha256: createHash("sha256").update(buffer).digest("hex") };
  } finally { await file.close(); }
}

async function readReceipt(root, name) {
  const { buffer, evidenceSha256 } = await readEvidence(root, name);
  return { receipt: parseReceipt(buffer.toString("utf8")), evidenceSha256 };
}

function parseReceipt(text) {
  const parsed = JSON.parse(text);
  // JSON.parse accepts the last occurrence of a key. An ambiguous receipt cannot bind a version.
  const scopes = [];
  for (const token of text.matchAll(/("(?:[^"\\]|\\.)*")(\s*:)?|([{}\[\]])/gu)) {
    if (token[3] === "{") scopes.push(new Set());
    else if (token[3] === "[") scopes.push(null);
    else if (token[3]) scopes.pop();
    else if (token[2]) {
      const key = JSON.parse(token[1]);
      if (scopes.at(-1).has(key)) throw new Error("ambiguous receipt key");
      scopes.at(-1).add(key);
    }
  }
  return parsed;
}

function editVersion(receipt, mediaName, evidenceSha256) {
  if (!isDigest(receipt.sha256) || !isDigest(receipt.base_sha256) || receipt.sha256 === receipt.base_sha256
    || receipt.continuous_24fps !== true || receipt.all_rendered_frames_verified !== true
    || !frameCount(receipt.total_frames) || !Array.isArray(receipt.sections) || receipt.sections.length > 4096) return null;
  let end = 0;
  const sections = [];
  for (const item of receipt.sections) {
    if (!item || item.start !== end || !frameCount(item.end_exclusive) || item.end_exclusive <= end
      || item.end_exclusive > receipt.total_frames || !["copy", "bridge", "design"].includes(item.mode)
      || !safeName(item.source) || (item.patch_sha256 !== undefined && !isDigest(item.patch_sha256))) return null;
    sections.push({ startFrame: item.start, endFrame: item.end_exclusive, kind: item.mode,
      source: item.source, sourceSha256: item.patch_sha256 ?? null });
    end = item.end_exclusive;
  }
  if (end !== receipt.total_frames) return null;
  const audio = Object.keys(receipt).filter(key => /^audio_decode(?:_matches|_and_packets_match)_v\d+$/.test(key));
  const reported = audio.length === 1 && typeof receipt[audio[0]] === "boolean";
  return {
    sha256: receipt.sha256, baseSha256: receipt.base_sha256, title: mediaName,
    fps: 24, totalFrames: end, kind: "edit", sections, visualSpans: [], audioSpans: [],
    evidenceSha256, audioMatch: reported ? receipt[audio[0]] : null,
    audioEvidence: reported ? (audio[0].includes("_and_packets_") ? "decoded_and_packets" : "decoded") : null,
  };
}

async function directoryEntries(directory) {
  // A truncated scan cannot exclude a second, conflicting receipt for the same output.
  const entries = new Map();
  for await (const item of await opendir(directory)) {
    if (entries.size >= 8192) throw new ReviewDirectoryLimit();
    entries.set(item.name, item);
  }
  return entries;
}

async function checkFolder(folder) {
  const stat = await lstat(folder.root, { bigint: true });
  if (!stat.isDirectory() || stat.dev !== folder.dev || stat.ino !== folder.ino || await realpath(folder.root) !== folder.root)
    throw new Error("directory changed");
}

async function collectShotReviews(folder, files, names, catalog, conflicts) {
  const shots = new Map(), duplicate = new Set();
  let invalid = 0;
  for (const name of names.sort()) {
    try {
      const stem = name.slice(0, -shotReviewSuffix.length);
      const mediaName = stem + ".mp4";
      if (!files.get(name).isFile() || !safeName(stem) || !safeName(mediaName)) throw new Error("unsupported review file");
      const { receipt, evidenceSha256 } = await readReceipt(folder.root, name);
      const { media, ...review } = parseShotReview(receipt);
      if (shots.has(media.sha256)) duplicate.add(media.sha256);
      shots.set(media.sha256, { mediaName, title: stem, media, review: { ...review, evidenceSha256 } });
    } catch { invalid++; }
  }
  for (const [sha, shot] of shots) {
    if (duplicate.has(sha) || conflicts.has(sha)) {
      invalid++;
      continue;
    }
    const prior = catalog.get(sha);
    const { mediaName, title, media, review } = shot;
    const { fps, totalFrames, bytes, durationMs } = media;
    review.durationMs = durationMs;
    if (prior) {
      if (prior.mediaName !== mediaName || prior.version.fps !== fps || prior.version.totalFrames !== totalFrames
        || Math.ceil(prior.version.totalFrames * 1000 / prior.version.fps) !== durationMs) {
        invalid++;
        continue;
      }
      prior.shot = { review, bytes };
      continue;
    }
    catalog.set(sha, {
      mediaName, shot: { review, bytes },
      version: { sha256: sha, title, baseSha256: null, fps, totalFrames, durationMs, kind: "shot-review",
        sections: [], visualSpans: [], audioSpans: [], evidenceSha256: review.evidenceSha256 },
    });
  }
  return invalid;
}

async function verifiedShotReview(folder, record) {
  if (!record.shot) return null;
  let mediaIdentityFound = false;
  const mediaIdentity = new RegExp(`(?<![a-f0-9])${record.version.sha256}(?![a-f0-9])`, "i");
  const { sources, ...review } = record.shot.review;
  try {
    for (const source of sources) {
      const { buffer, evidenceSha256 } = await readEvidence(folder.root, source.file);
      if (evidenceSha256 !== source.sha256) return null;
      if (!mediaIdentityFound && mediaIdentity.test(buffer.toString("utf8"))) mediaIdentityFound = true;
    }
  } catch { return null; }
  return mediaIdentityFound
    ? { ...review, sources: sources.map(({ id, label, sha256 }) => ({ id, label, sha256 })) }
    : null;
}

async function catalog(folder, repoRoot) {
  await checkFolder(folder);
  const files = await directoryEntries(folder.root);
  const reports = [...files.keys()].filter(name => name.endsWith(".qa.json"));
  const shotReviews = [...files.keys()].filter(name => name.endsWith(shotReviewSuffix));
  if (reports.length + shotReviews.length > 256) throw new ReviewDirectoryLimit();
  const versions = new Map(), seen = new Set(), conflicts = new Set(), warnings = [];
  let invalid = 0;
  function record(sha, version, mediaName) {
    if (!isDigest(sha)) return;
    if (seen.has(sha)) conflicts.add(sha);
    seen.add(sha);
    if (version) versions.set(sha, { version, mediaName });
  }
  for (const name of reports.sort()) {
    const mediaName = name.slice(0, -8) + ".mp4";
    try {
      if (!files.get(name).isFile() || !safeName(mediaName)) throw new Error("unsupported file");
      const { receipt, evidenceSha256 } = await readReceipt(folder.root, name);
      const version = files.get(mediaName)?.isFile() ? editVersion(receipt, mediaName, evidenceSha256) : null;
      record(receipt.sha256, version, mediaName);
      if (!version) invalid++;
    } catch { invalid++; }
  }
  const timelineNames = ["render-receipt.json", "resolved-timeline.json"];
  if (timelineNames.some(name => files.has(name))) {
    try {
      if (!timelineNames.every(name => files.get(name)?.isFile())) throw new Error("missing timeline files");
      const stamps = await Promise.all(timelineNames.map(async name => identity(await lstat(path.join(folder.root, name), { bigint: true }))));
      const key = stamps.join("|");
      if (folder.formal?.key !== key) folder.formal = { key, pending: timelineProjection(repoRoot, folder.root) };
      const { version, mediaName } = await folder.formal.pending;
      if (!safeName(mediaName) || !files.get(mediaName)?.isFile() || !isDigest(version.sha256)
        || version.kind !== "timeline") throw new Error("invalid timeline projection");
      record(version.sha256, version, mediaName);
    } catch { folder.formal = null; invalid++; }
  }
  for (const sha of conflicts) versions.delete(sha);
  invalid += await collectShotReviews(folder, files, shotReviews, versions, conflicts);
  if (invalid) warnings.push(`${invalid} 份凭据格式、区间或对应文件无法核验。`);
  if (conflicts.size) warnings.push(`${conflicts.size} 项媒体身份的凭据缺失或有歧义。`);
  await checkFolder(folder);
  return { versions, warnings };
}

function summary({ sha256, title, baseSha256, fps, totalFrames, kind }) {
  return { sha256, title, baseSha256, fps, totalFrames, kind };
}

async function verifyVideo(folder, record, bytes) {
  const source = path.join(folder.root, record.mediaName);
  const sha = record.version.sha256;
  const stat = await lstat(source, { bigint: true });
  if (!stat.isFile() || stat.size === 0n || (bytes !== undefined && stat.size !== BigInt(bytes))
    || await realpath(source) !== source) return null;
  const key = source + "/" + identity(stat) + "/" + (bytes ?? "");
  let cached = folder.media.get(sha);
  if (cached?.key !== key) {
    cached = { key, pending: validatedMedia({ source_path: source, mime_type: "video/mp4", sha256: sha, bytes }, folder.root) };
    folder.media.set(sha, cached);
  }
  return cached.pending;
}

async function verifyShotMedia(folder, record) {
  try {
    const media = await verifyVideo(folder, record, record.shot.bytes);
    return { media, mediaStatus: media ? "available" : "mismatch" };
  } catch (cause) {
    return { media: null, mediaStatus: cause.code === "ENOENT" ? "missing" : "mismatch" };
  }
}

function localRequest(req) {
  const address = req.socket?.remoteAddress || "";
  if (!(address === "::1" || address.startsWith("127.") || address.startsWith("::ffff:127."))) return false;
  const host = req.headers.host || "";
  if (!/^(?:localhost|127(?:\.\d{1,3}){3}|\[::1\]|terminal\.local)(?::\d{1,5})?$/i.test(host)) return false;
  if (req.headers.origin && ![`http://${host}`, `https://${host}`].includes(req.headers.origin)) return false;
  return !req.headers["sec-fetch-site"] || ["same-origin", "none"].includes(req.headers["sec-fetch-site"]);
}

export function createDirectorReviewHandler({ repoRoot, initialDirectory, chooseDirectory = pickDirectory }) {
  const folders = new Map();
  let initial, chooserOpen = false;
  async function register(selected) {
    if (!path.isAbsolute(selected)) throw new Error("directory must be absolute");
    const root = path.resolve(selected);
    if (root === path.parse(root).root || await realpath(root) !== root || !safeName(path.basename(root))) throw new Error("invalid directory");
    const stat = await lstat(root, { bigint: true });
    if (!stat.isDirectory()) throw new Error("invalid directory");
    for (const f of folders.values()) {
      if (f.root === root && f.dev === stat.dev && f.ino === stat.ino) return f.public;
    }
    const basename = path.basename(root);
    const labels = new Set([...folders.values()].map(folder => folder.public.label));
    let label = basename;
    for (let i = 2; labels.has(label); i++) label = `${basename} (${i})`;
    const view = { id: randomUUID(), label };
    folders.set(view.id, { root, dev: stat.dev, ino: stat.ino, public: view, media: new Map() });
    return view;
  }

  return async function directorReview(req, res, next) {
    const url = new URL(req.url, "http://127.0.0.1");
    if (url.pathname !== prefix && !url.pathname.startsWith(prefix + "/")) return next();
    res.setHeader("Cross-Origin-Resource-Policy", "same-origin");
    if (!localRequest(req)) return error(res, 403, "LOCAL_ONLY", "仅本机审片页面可以读取所选目录。");
    if (url.search) return error(res, 400, "INVALID_QUERY", "此接口不接受路径或查询参数。");
    const parts = url.pathname.slice(prefix.length + 1).split("/");
    try {
      if (initialDirectory && !initial) initial = register(path.resolve(repoRoot, initialDirectory)).catch(() => null);
      if (initial) await initial;
      if (parts.length === 1 && parts[0] === "folders") {
        if (req.method === "GET") {
          const result = { folders: [...folders.values()].map(f => f.public) };
          if (initial && !(await initial)) result.warnings = ["服务端配置的审片目录不可用。"];
          return json(res, 200, result);
        }
        if (req.method !== "POST") return error(res, 405, "METHOD_NOT_ALLOWED", "请选择有效的目录操作。");
        if (!req.headers.origin || req.headers["x-ai-video-action"] !== "choose-review-folder"
          || req.headers["transfer-encoding"] || (req.headers["content-length"] && req.headers["content-length"] !== "0"))
          return error(res, 403, "LOCAL_ACTION_DENIED", "请在本机页面选择目录。");
        if (chooserOpen) return error(res, 409, "CHOOSER_BUSY", "已有一个目录选择窗口。");
        chooserOpen = true;
        try {
          const selected = await chooseDirectory();
          return json(res, 200, { folder: selected ? await register(selected) : null });
        } finally { chooserOpen = false; }
      }
      const [id, action, sha] = parts;
      const folder = folders.get(id);
      if (!folder || parts.length < 2 || parts.length > 3 || !["versions", "media"].includes(action)
        || (parts.length === 3 && !isDigest(sha)) || (action === "media" && !sha))
        return error(res, 404, "NOT_FOUND", "审片目录或版本不存在。");
      if (req.method !== "GET" && !(action === "media" && req.method === "HEAD"))
        return error(res, 405, "METHOD_NOT_ALLOWED", "此审片接口只读。");
      const index = await catalog(folder, repoRoot);
      if (!sha) return json(res, 200, { versions: [...index.versions.values()].map(v => summary(v.version)), warnings: index.warnings });
      const record = index.versions.get(sha);
      if (!record) return error(res, 404, "VERSION_UNAVAILABLE", "找不到可唯一核对的版本凭据。");
      const { version, shot } = record;
      const mediaUrl = `${prefix}/${id}/media/${sha}`;
      if (version.kind === "shot-review") {
        const shotReview = await verifiedShotReview(folder, record);
        if (!shotReview) return error(res, 404, "VERSION_UNAVAILABLE", "找不到可唯一核对的原审证据。");
        const { media, mediaStatus } = await verifyShotMedia(folder, record);
        await checkFolder(folder);
        if (action === "versions") return json(res, 200, { ...version, shotReview, mediaStatus, mediaUrl: media ? mediaUrl : null });
        if (!media) return error(res, mediaStatus === "missing" ? 404 : 409, "MEDIA_UNAVAILABLE", "逐镜审片原片不可用。");
        return await sendMedia(req, res, media);
      }
      const media = await verifyVideo(folder, record);
      if (!media) return error(res, 409, "MEDIA_CHANGED", "视频内容与版本凭据不符。");
      const shotReview = action === "versions" && shot?.bytes === media.size
        ? await verifiedShotReview(folder, record) : null;
      await checkFolder(folder);
      if (action === "media") return await sendMedia(req, res, media);
      return json(res, 200, { ...version, mediaUrl, ...(shotReview && { shotReview, mediaStatus: "available" }) });
    } catch (cause) {
      if (cause instanceof ReviewDirectoryLimit)
        return error(res, 422, "REVIEW_DIRECTORY_LIMIT", "所选目录过大，请选择单集成片及其凭据所在的目录。");
      return error(res, 503, "REVIEW_UNAVAILABLE", "本机审片目录、文件或选择器不可用。");
    }
  };
}

export function createDirectorReviewPlugin(options) {
  const install = server => { server.middlewares.use(createDirectorReviewHandler(options)); };
  return { name: "director-review", configureServer: install, configurePreviewServer: install };
}
