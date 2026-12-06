export const shotReviewSuffix = ".shot-review.json";
export const isDigest = value => typeof value === "string" && /^[a-f0-9]{64}$/.test(value);
export const positiveInteger = value => Number.isSafeInteger(value) && value > 0;
export const safeName = value => typeof value === "string" && value.length > 0 && value.length <= 255
  && value !== "." && value !== ".." && !/[\\/:\x00-\x1f\x7f]/.test(value);

function requireEvidence(condition) {
  if (!condition) throw new Error("invalid shot review evidence");
}

function fields(value, required, optional = []) {
  requireEvidence(value && typeof value === "object" && !Array.isArray(value));
  const keys = Object.keys(value);
  requireEvidence(required.every(key => Object.hasOwn(value, key))
    && keys.every(key => required.includes(key) || optional.includes(key)));
}

function boundedText(value, maxLength) {
  requireEvidence(typeof value === "string" && value.trim().length && value.length <= maxLength
    && !/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(value));
}

function list(value, minimum, maximum) {
  requireEvidence(Array.isArray(value) && value.length >= minimum && value.length <= maximum);
}

function addIdentity(ids, id) {
  boundedText(id, 96);
  requireEvidence(!ids.has(id));
  ids.add(id);
}

export function parseShotReview(value) {
  fields(value, ["schema", "media", "shotId", "sources", "observations"],
    ["scene", "takeLabel", "windows", "decisions"]);
  requireEvidence(value.schema === "ai-video-director-shot-review/1");
  const { media, shotId, scene, takeLabel, sources, observations, windows = [], decisions = [] } = value;
  fields(media, ["sha256", "bytes", "fps", "totalFrames", "durationMs"]);
  requireEvidence(isDigest(media.sha256) && positiveInteger(media.bytes) && positiveInteger(media.totalFrames)
    && positiveInteger(media.durationMs) && Number.isFinite(media.fps) && media.fps > 0 && media.fps <= 240);
  boundedText(shotId, 96);
  if (scene !== undefined) boundedText(scene, 160);
  if (takeLabel !== undefined) boundedText(takeLabel, 160);

  function checkWindow(window) {
    fields(window, ["startMs", "endMs"]);
    requireEvidence(Number.isSafeInteger(window.startMs) && window.startMs >= 0
      && Number.isSafeInteger(window.endMs) && window.endMs > window.startMs && window.endMs <= media.durationMs);
  }

  list(sources, 1, 16);
  const sourceIds = new Set(), files = new Set();
  for (const source of sources) {
    fields(source, ["id", "label", "file", "sha256"]);
    addIdentity(sourceIds, source.id);
    boundedText(source.label, 160);
    requireEvidence(safeName(source.file) && /\.(json|md)$/.test(source.file)
      && !source.file.endsWith(shotReviewSuffix) && isDigest(source.sha256) && !files.has(source.file));
    files.add(source.file);
  }

  list(observations, 1, 128);
  const observationIds = new Set();
  for (const entry of observations) {
    fields(entry, ["id", "label", "kind", "verdict", "observation", "sourceId"],
      ["window", "repair", "action", "dialogue", "transcripts"]);
    addIdentity(observationIds, entry.id);
    boundedText(entry.label, 160);
    boundedText(entry.observation, 2000);
    requireEvidence(["action", "dialogue", "reaction", "lip_sync", "sound"].includes(entry.kind)
      && ["PASS", "FAIL", "NOT_EVALUATED"].includes(entry.verdict) && sourceIds.has(entry.sourceId));
    if (entry.window !== undefined) checkWindow(entry.window);
    if (entry.repair !== undefined)
      requireEvidence(["replace_or_reshoot", "listen_same_take", "trim_existing"].includes(entry.repair));
    if (entry.action !== undefined) {
      fields(entry.action, [], ["trigger", "contact", "direction", "completion"]);
      for (const detail of Object.values(entry.action)) boundedText(detail, 600);
    }
    if (entry.dialogue !== undefined) {
      fields(entry.dialogue, [], ["line", "speaker", "onScreen", "listenerReaction"]);
      for (const [key, detail] of Object.entries(entry.dialogue)) {
        if (key === "onScreen") requireEvidence(typeof detail === "boolean");
        else boundedText(detail, 600);
      }
    }
    if (entry.transcripts !== undefined) {
      list(entry.transcripts, 1, 12);
      for (const transcript of entry.transcripts) {
        fields(transcript, ["sourceId", "label", "text", "window"]);
        requireEvidence(sourceIds.has(transcript.sourceId));
        boundedText(transcript.label, 160);
        boundedText(transcript.text, 1200);
        checkWindow(transcript.window);
      }
    }
  }

  list(windows, 0, 128);
  for (const entry of windows) {
    fields(entry, ["kind", "window", "reason", "sourceId"]);
    requireEvidence(["usable", "protected", "removable"].includes(entry.kind) && sourceIds.has(entry.sourceId));
    checkWindow(entry.window);
    boundedText(entry.reason, 1200);
  }

  list(decisions, 0, 128);
  for (const entry of decisions) {
    fields(entry, ["kind", "observationId", "observation", "sourceId"], ["window", "speed"]);
    requireEvidence(["human_listening", "scoped_use"].includes(entry.kind)
      && observationIds.has(entry.observationId) && sourceIds.has(entry.sourceId));
    boundedText(entry.observation, 2000);
    if (entry.window !== undefined || entry.kind === "scoped_use") checkWindow(entry.window);
    if (entry.speed !== undefined)
      requireEvidence(Number.isFinite(entry.speed) && entry.speed > 0 && entry.speed <= 8);
  }

  return { media, shotId, scene, takeLabel, sources, observations, windows, decisions };
}
