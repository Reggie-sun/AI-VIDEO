const NOTE_PREFIX = "ai-video/director-review/1/";
const HASH = /^[a-f0-9]{64}$/;
export const decisions = Object.freeze({
  pending: "待复看",
  verify: "先补证据",
  trim: "局部剪辑",
  adopt: "采用这次剪法",
  returnToBase: "回到底版",
  exception: "仅本镜沿用",
  replace: "需替换或补拍",
});
export const issueTypes = Object.freeze({ cut: "剪辑接点", action: "动作与方向", dialogue: "对白与口型",
  reaction: "表演与反应", sound: "声音", continuity: "空间与连戏", other: "其他" });

export function hasFrameGrid(version) {
  return version?.kind !== "shot-review" && Number.isSafeInteger(version?.totalFrames) && version.totalFrames > 0
    && Number.isFinite(version.fps) && version.fps > 0;
}

// A plain integer is an absolute frame. A clock value identifies the frame containing that instant.
export function readFrame(value, version) {
  if (!hasFrameGrid(version)) return null;
  const text = String(value ?? "").trim();
  let frame;
  if (/^#?\d+$/.test(text)) {
    frame = Number(text.replace("#", ""));
  } else {
    const time = /^(\d+):([0-5]\d)(?:\.(\d{1,3}))?$/.exec(text);
    if (!time) return null;
    const millis = (Number(time[1]) * 60 + Number(time[2])) * 1000 + Number((time[3] || "").padEnd(3, "0"));
    frame = Math.floor(millis * version.fps / 1000);
  }
  return Number.isSafeInteger(frame) && frame >= 0 && frame < version.totalFrames ? frame : null;
}

export function playbackFrame(seconds, version) {
  if (!Number.isFinite(seconds) || seconds < 0 || !hasFrameGrid(version)) return null;
  return Math.min(version.totalFrames - 1, Math.floor(seconds * version.fps + 1e-7));
}

export function frameClock(frame, fps) {
  if (!Number.isSafeInteger(frame) || !Number.isFinite(fps) || fps <= 0) return "—";
  // Round up to the first displayable millisecond inside this frame so the label round-trips.
  const ms = Math.ceil(frame * 1000 / fps - 1e-8);
  const s = Math.floor(ms / 1000);
  return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0") + "." + String(ms % 1000).padStart(3, "0");
}

export function selectedRange(start, last, version) {
  const startFrame = readFrame(start, version);
  const end = String(last ?? "").trim() === "" ? startFrame : readFrame(last, version);
  if (startFrame === null || end === null || end < startFrame) return null;
  return { startFrame, endFrame: end + 1 };
}

export function shotWindowRange(window, version) {
  if (!hasFrameGrid(version) || !Number.isSafeInteger(window?.startMs) || !Number.isSafeInteger(window?.endMs)
    || window.startMs < 0 || window.startMs >= window.endMs
    || window.endMs > Math.ceil(version.totalFrames * 1000 / version.fps)) return null;
  const startFrame = Math.floor(window.startMs * version.fps / 1000);
  const endFrame = Math.min(version.totalFrames, Math.ceil(window.endMs * version.fps / 1000));
  return startFrame < endFrame ? { startFrame, endFrame } : null;
}

function sameFrameRange(a, b) {
  return Boolean(a && b && a.startFrame === b.startFrame && a.endFrame === b.endFrame);
}

export function shotClock(ms) {
  const seconds = Math.floor(ms / 1000);
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0") + "." + String(ms % 1000).padStart(3, "0");
}

function readShotTime(value) {
  const clock = /^(?:(\d+):([0-5]\d)|(\d+))(?:\.(\d{1,3}))?$/.exec(String(value ?? "").trim());
  if (!clock) return null;
  const ms = (clock[3] === undefined ? Number(clock[1]) * 60 + Number(clock[2]) : Number(clock[3])) * 1000
    + Number((clock[4] || "").padEnd(3, "0"));
  return Number.isSafeInteger(ms) ? ms : null;
}

function validSourceWindow(window, version) {
  return Number.isSafeInteger(version.durationMs) && Number.isSafeInteger(window?.startMs) && Number.isSafeInteger(window?.endMs)
    && window.startMs >= 0 && window.startMs < window.endMs && window.endMs <= version.durationMs;
}

export function shotTimeRange(start, end, version) {
  const startMs = readShotTime(start);
  const endMs = String(end ?? "").trim() === "" && startMs !== null ? startMs + 1 : readShotTime(end);
  const range = { startMs, endMs };
  return validSourceWindow(range, version) ? range : null;
}

export function shotSelectionMatches(window, range, version) {
  if (version.kind === "shot-review") return validSourceWindow(window, version)
    && window.startMs === range?.startMs && window.endMs === range.endMs;
  return sameFrameRange(shotWindowRange(window, version), range);
}

export function shotReviewBinding(version, findingId, range) {
  const review = version.shotReview;
  if (!review || (!findingId && version.kind !== "shot-review")) return null;
  const binding = { shotId: review.shotId, evidenceSha256: review.evidenceSha256 };
  if (!findingId) return binding;
  const finding = review.observations.find(item => item.id === findingId);
  if (!finding || !shotSelectionMatches(finding.window, range, version))
    throw Error("选段与原观察区间不同，请重新定位，或解除原观察关联后保存。");
  const source = review.sources.find(item => item.id === finding.sourceId);
  return { ...binding, findingId, observation: finding.observation, verdict: finding.verdict,
    window: finding.window, source };
}

export function matchesShotReview(binding, version) {
  const review = version.shotReview;
  return !binding || Boolean(review && binding.evidenceSha256 === review.evidenceSha256
    && binding.shotId === review.shotId);
}

export function sameProgramGrid(watched, compared) {
  if (!hasFrameGrid(watched) || !hasFrameGrid(compared) || !watched.mediaUrl || !compared.mediaUrl) return false;
  return (watched.baseSha256 === compared.sha256 || compared.baseSha256 === watched.sha256)
    && watched.fps === compared.fps && watched.totalFrames === compared.totalFrames;
}

export function sameRevisionEvidence(opened, fresh) {
  if (!opened || !fresh || opened.sha256 !== fresh.sha256 || opened.mediaUrl !== fresh.mediaUrl
    || opened.fps !== fresh.fps || opened.totalFrames !== fresh.totalFrames || opened.baseSha256 !== fresh.baseSha256
    || opened.durationMs !== fresh.durationMs) return false;
  const proof = opened.evidenceSha256 || opened.timelineFingerprint;
  return Boolean(proof && proof === (fresh.evidenceSha256 || fresh.timelineFingerprint)
    && opened.shotReview?.evidenceSha256 === fresh.shotReview?.evidenceSha256);
}

export function comparisonRange(watched, compared, range, manual) {
  if (!range || !hasFrameGrid(compared) || !hasFrameGrid(watched) || !compared.mediaUrl || !watched.mediaUrl) return null;
  if (!manual || manual.watchedSha !== watched.sha256 || manual.comparedSha !== compared.sha256
    || manual.watchedFrame !== range.startFrame || manual.watchedEndFrame !== range.endFrame
    || !manual.watchedEvidenceSha || manual.watchedEvidenceSha !== (watched.evidenceSha256 || watched.timelineFingerprint)
    || !manual.comparisonEvidenceSha || manual.comparisonEvidenceSha !== (compared.evidenceSha256 || compared.timelineFingerprint)) return null;
  const startFrame = manual.comparedFrame;
  const length = Math.ceil((range.endFrame - range.startFrame) * compared.fps / watched.fps);
  const endFrame = startFrame + length;
  if (!Number.isSafeInteger(startFrame) || startFrame < 0 || endFrame > compared.totalFrames) return null;
  return { startFrame, endFrame, method: "manual" };
}

export function comparisonPreview(watched, compared, range, manual) {
  const confirmed = comparisonRange(watched, compared, range, manual);
  if (confirmed) return confirmed;
  if (range && sameProgramGrid(watched, compared)) return { ...range, method: "same-clock" };
  return null;
}

export function needsComparison(verdict, compared) {
  return Boolean(compared) && ["returnToBase", "adopt", "exception"].includes(verdict);
}

export function decisionBinding(note, watched, compared, manual, verdict) {
  const watchedEvidenceSha = watched.evidenceSha256 || watched.timelineFingerprint;
  const comparisonEvidenceSha = compared?.evidenceSha256 || compared?.timelineFingerprint || null;
  if (note.watchedSha !== watched.sha256 || !watchedEvidenceSha || note.watchedEvidenceSha !== watchedEvidenceSha
    || note.declaredBaseSha !== (watched.baseSha256 || null)) throw Error("原始意见引用的观看凭据已变化，请重新核对。");
  if (!matchesShotReview(note.shotReview, watched)) throw Error("原始意见引用的逐镜证据已变化，请重新核对。");
  if (watched.kind === "shot-review") {
    if (!watched.mediaUrl || !note.shotReview || !validSourceWindow(note.sourceWindow, watched) || verdict === "returnToBase")
      throw Error("裁决须绑定同一原片和已核对的片内区间。");
    return { watchedEvidenceSha, sourceWindow: note.sourceWindow, shotReview: note.shotReview,
      comparisonSha: null, alignmentStatus: "not-selected",
      targetSha: ["adopt", "exception"].includes(verdict) ? watched.sha256 : null };
  }
  if (compared && note.comparisonSha === compared.sha256 && note.comparisonEvidenceSha !== comparisonEvidenceSha)
    throw Error("原始意见引用的对照凭据已变化，请重新核对。");
  const watchedRange = { startFrame: note.startFrame, endFrame: note.endFrame };
  const aligned = comparisonRange(watched, compared, watchedRange, manual);
  if (verdict === "returnToBase" && (!aligned || !note.declaredBaseSha || compared?.sha256 !== note.declaredBaseSha))
    throw Error("回到底版需要选中已核验的声明底版，并对齐这条意见的选段。");
  if (!aligned && needsComparison(verdict, compared)) throw Error("请先确认这条意见的场景对应位置。");
  return { watchedEvidenceSha, watchedRange, comparisonSha: compared?.sha256 || null, comparisonEvidenceSha,
    comparisonRange: aligned, alignmentStatus: aligned?.method || (compared ? "unaligned" : "not-selected"),
    targetSha: verdict === "returnToBase" ? note.declaredBaseSha
      : verdict === "adopt" || (verdict === "exception" && note.shotReview) ? watched.sha256 : null,
    ...(note.shotReview ? { shotReview: note.shotReview } : {}) };
}

export function previewWindow(range, version) {
  const context = Math.round(2 * version.fps);
  return { start: Math.max(0, range.startFrame - context) / version.fps,
    end: Math.min(version.totalFrames, range.endFrame + context) / version.fps };
}

export function editSummary(version) {
  if (version.kind !== "edit" || !Array.isArray(version.sections)) return null;
  return {
    evidenceSha256: version.evidenceSha256,
    baseSha256: version.baseSha256 || null,
    changedSections: version.sections.filter(section => ["design", "bridge"].includes(section.kind)),
    audioMatch: version.audioMatch ?? null,
    audioEvidence: version.audioEvidence || null,
  };
}

export function evidenceAtRange(version, range) {
  if (!range) return { sections: [], visualSpans: [], audioSpans: [] };
  const overlaps = (s) => s.startFrame < range.endFrame && s.endFrame > range.startFrame;
  const selected = (start, end, source, duration, first, last) => {
    const at = Math.max(first, start);
    const until = Math.min(last, end);
    const sourceRange = Number.isSafeInteger(source) && duration === end - start
      ? [source + at - start, source + until - start] : null;
    return { selectedProgramRange: [at, until], selectedSourceRange: sourceRange };
  };
  const visuals = (version.visualSpans || []).filter(overlaps).map(s => ({ ...s,
    ...selected(s.startFrame, s.endFrame, s.sourceStartFrame, s.sourceDurationFrames, range.startFrame, range.endFrame) }));
  const sampleAt = (frame) => Number.isSafeInteger(version.sampleRate) && version.sampleRate > 0
    && Number.isSafeInteger(frame * version.sampleRate) ? Math.floor(frame * version.sampleRate / version.fps) : null;
  const first = sampleAt(range.startFrame), last = sampleAt(range.endFrame);
  const audio = first === null || last === null ? [] : (version.audioSpans || [])
    .filter(s => s.startSample < last && s.endSample > first)
    .map(s => ({ ...s, ...selected(s.startSample, s.endSample, s.sourceStartSample, s.sourceDurationSamples, first, last) }));
  return { sections: (version.sections || []).filter(overlaps), visualSpans: visuals, audioSpans: audio };
}

export function addReviewRecord(storage, record) {
  if (!HASH.test(record.watchedSha) || !record.id || !["note", "decision"].includes(record.kind)) throw Error("意见缺少观看版本或记录标识");
  const key = NOTE_PREFIX + record.watchedSha + "/" + record.id;
  if (storage.getItem(key) !== null) throw Error("这条记录已经存在");
  storage.setItem(key, JSON.stringify(record));
}

export function loadReviewRecords(storage, sha) {
  const result = [];
  const prefix = NOTE_PREFIX + sha + "/";
  for (let i = 0; i < storage.length; i++) {
    const key = storage.key(i);
    if (!key?.startsWith(prefix)) continue;
    let value;
    try { value = JSON.parse(storage.getItem(key)); } catch { continue; }
    if (value?.watchedSha === sha && key === prefix + value.id && ["note", "decision"].includes(value.kind)) result.push(value);
  }
  return result.sort((a, b) => String(a.at).localeCompare(String(b.at)) || String(a.id).localeCompare(String(b.id)));
}
