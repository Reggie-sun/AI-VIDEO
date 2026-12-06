import React, { useCallback, useEffect, useRef, useState } from "react";
import { addReviewRecord, comparisonRange, comparisonPreview, decisionBinding, decisions, editSummary, evidenceAtRange, frameClock, hasFrameGrid, issueTypes, loadReviewRecords, needsComparison,
  playbackFrame, previewWindow, readFrame, sameProgramGrid, sameRevisionEvidence, selectedRange } from "./director-review-model.js";
import { keepOneAudio } from "./library-preview.js";
import "./director-review.css";

const API = "/api/director-review";
const sectionNames = { copy: "沿用底版", design: "创意修改", bridge: "重编码衔接" };
const shortHash = (sha) => sha?.slice(0, 12) || "未提供";
const spanLabel = (start, end) => `[${start}, ${end})`;

async function requestJson(path, options) {
  const response = await fetch(path, { cache: "no-store", ...options });
  let result;
  try { result = await response.json(); } catch { throw Error("本地审片服务不可用"); }
  if (!response.ok) throw Error(result?.error?.message || "读取审片数据失败");
  return result;
}

function useResource(path, revision = 0) {
  const [state, setState] = useState(null);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    requestJson(path, { signal: controller.signal }).then(
      data => { if (!controller.signal.aborted) setState({ path, revision, data }); },
      error => { if (!controller.signal.aborted) setState({ path, revision, error: error.message }); },
    );
    return () => controller.abort();
  }, [path, revision]);
  return state?.path === path && state?.revision === revision ? state : { loading: Boolean(path) };
}

function remembered(key) {
  try { return localStorage.getItem("director-review:selected:" + key) || ""; } catch { return ""; }
}

function remember(key, value) {
  try { localStorage.setItem("director-review:selected:" + key, value); } catch { /* Opening media does not require storage. */ }
}

function verifiedVersion(result, sha, folder) {
  const data = result.data;
  const media = API + "/" + encodeURIComponent(folder) + "/media/" + sha;
  return sha && data?.sha256 === sha && data?.mediaUrl === media ? data : null;
}

function MediaPanel({ version, label, mediaRef, onPlay, onPause, onTime, onFailure, onReady }) {
  useEffect(() => {
    const v = mediaRef.current;
    return () => { if (v) { v.muted = true; v.pause(); } };
  }, [mediaRef, version.sha256]);
  return <article className="dr-player"><header><h3>{label}</h3><span>{shortHash(version.sha256)}</span></header>
    <strong>{version.title}</strong>
    <video key={version.mediaUrl} src={version.mediaUrl} ref={mediaRef} controls muted playsInline preload="metadata"
      data-review-sha={version.sha256} aria-label={label + "播放器"} onPlay={onPlay} onPause={onPause}
      onVolumeChange={event => keepOneAudio(event.currentTarget, event.currentTarget.closest(".dr-players"))}
      onTimeUpdate={onTime} onLoadedMetadata={onReady} onError={onFailure} />
  </article>;
}

function Evidence({ version, range }) {
  if (!range) return null;
  const data = evidenceAtRange(version, range);
  return <section className="dr-evidence"><h3>选段来源</h3>
    {data.sections.map((s, i) => <div key={i}><b>{sectionNames[s.kind] || "区间"}</b>
      <code>节目帧 {spanLabel(s.startFrame, s.endFrame)}</code><span>{s.source || "来源未提供"}</span>
      <small>{s.sourceSha256 ? "源文件指纹 " + shortHash(s.sourceSha256) : "源文件指纹未提供"}</small></div>)}
    {data.visualSpans.map((s, i) => <div key={"v" + i}><b>{s.shot || "画面"} · {s.role}</b>
      <code>选区节目帧 {spanLabel(...s.selectedProgramRange)}</code><span>{s.asset} · {shortHash(s.sha256)}</span>
      <small>{s.selectedSourceRange ? "选区源帧 " + spanLabel(...s.selectedSourceRange)
        : Number.isInteger(s.sourceStartFrame) && Number.isInteger(s.sourceDurationFrames)
          ? "整段源帧 " + spanLabel(s.sourceStartFrame, s.sourceStartFrame + s.sourceDurationFrames) + "，选区源帧待核"
          : "源视频帧未提供"}</small></div>)}
    {data.audioSpans.map((s, i) => <div key={"a" + i}><b>音轨 {s.trackId || ""}</b><code>选区节目采样 {spanLabel(...s.selectedProgramRange)}</code>
      <span>{s.asset} · {shortHash(s.sha256)}</span><small>{s.selectedSourceRange ? "选区源采样 " + spanLabel(...s.selectedSourceRange)
        : Number.isInteger(s.sourceStartSample) && Number.isInteger(s.sourceDurationSamples)
          ? "整段源采样 " + spanLabel(s.sourceStartSample, s.sourceStartSample + s.sourceDurationSamples) + "，选区源采样待核"
          : "源采样未提供"}</small></div>)}
    {!data.sections.length && !data.visualSpans.length && !data.audioSpans.length && <p>此区间没有已核验的来源映射。</p>}
    {version.kind === "edit" && <small>节目帧来自剪辑凭据。原片镜号与源帧以正式时间线证据为准。</small>}
  </section>;
}

function noteDownload(note, history) {
  const doc = { schema: "ai-video-director-note/1", note,
    decisions: history.filter(d => d.kind === "decision" && d.noteId === note.id) };
  const url = URL.createObjectURL(new Blob([JSON.stringify(doc, null, 2)], { type: "application/json" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "director-note-" + shortHash(note.watchedSha) + "-" + note.id + ".json";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function ReviewNotes({ version, compared, range, aligned, manual, folder, onLocate }) {
  const [rows, setRows] = useState([]);
  const [text, setText] = useState("");
  const [preserve, setPreserve] = useState("");
  const [issue, setIssue] = useState("cut");
  const [notice, setNotice] = useState("");
  const [storageError, setStorageError] = useState("");
  const [selected, setSelected] = useState("");
  const [verdict, setVerdict] = useState("pending");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const pending = useRef(null);
  useEffect(() => {
    setSaving(false);
    return () => { pending.current?.abort(); pending.current = null; };
  }, [version, compared]);
  const refresh = useCallback(() => {
    try { setRows(loadReviewRecords(localStorage, version.sha256)); setStorageError(""); }
    catch { setStorageError("此浏览器的本地意见存储不可用"); }
  }, [version.sha256]);
  useEffect(() => {
    refresh();
    window.addEventListener("storage", refresh);
    return () => window.removeEventListener("storage", refresh);
  }, [refresh]);
  const save = async (record) => {
    if (pending.current) return false;
    const controller = new AbortController();
    pending.current = controller;
    setSaving(true);
    try {
      await Promise.all([version, compared].filter(Boolean).map(async opened => {
        const fresh = await requestJson(API + "/" + encodeURIComponent(folder.id) + "/versions/" + opened.sha256, { signal: controller.signal });
        if (!sameRevisionEvidence(opened, fresh)) throw Error("版本或剪辑凭据已变更，请刷新并重新核对原片。");
      }));
    } catch (e) {
      if (!controller.signal.aborted) { setNotice(e.message); setSaving(false); pending.current = null; }
      return false;
    }
    if (controller.signal.aborted) return false;
    try {
      addReviewRecord(localStorage, { ...record, watchedSha: version.sha256, id: crypto.randomUUID(), at: new Date().toISOString() });
      refresh();
      return true;
    } catch { setNotice("保存失败，请检查浏览器可用空间和存储权限。"); return false; }
    finally { pending.current = null; setSaving(false); }
  };
  const notes = rows.filter(x => x.kind === "note").reverse();
  async function saveNote(event) {
    event.preventDefault();
    if (!range || !text.trim() || storageError) return;
    if (await save({ kind: "note", title: version.title, folder: folder.label, fps: version.fps, totalFrames: version.totalFrames,
      startFrame: range.startFrame, endFrame: range.endFrame, issue, text: text.trim(), declaredBaseSha: version.baseSha256 || null,
      watchedEvidenceSha: version.evidenceSha256 || version.timelineFingerprint || null,
      comparisonSha: compared?.sha256 || null, comparisonEvidenceSha: compared?.evidenceSha256 || compared?.timelineFingerprint || null,
      comparisonRange: aligned, alignmentStatus: aligned?.method || (compared ? "unaligned" : "not-selected"), preserve: preserve.trim(), editSummary: editSummary(version), evidence: evidenceAtRange(version, range) })) {
      setText(""); setPreserve(""); setNotice("意见已保存在本浏览器");
    }
  }
  async function saveDecision(event, note) {
    event.preventDefault();
    if (!reason.trim()) return;
    let binding;
    try { binding = decisionBinding(note, version, compared, manual, verdict); }
    catch (e) { setNotice(e.message); return; }
    if (await save({ kind: "decision", noteId: note.id, verdict, reason: reason.trim(), ...binding })) {
      setSelected(""); setReason(""); setNotice("裁决已追加");
    }
  }
  return <section className="dr-notes"><h3>导演意见</h3>
    <form onSubmit={saveNote}><label>问题类别<select disabled={saving} value={issue} onChange={e => setIssue(e.target.value)}>
      {Object.entries(issueTypes).map(([k, label]) => <option key={k} value={k}>{label}</option>)}</select></label>
      <label>原始意见<textarea rows={3} disabled={saving} value={text} onChange={e => setText(e.target.value)} /></label>
      <label>需保留的内容 · 可选<textarea rows={2} disabled={saving} value={preserve} onChange={e => setPreserve(e.target.value)}
        placeholder="例如保留原声、指定帧区间、源素材或已验收项" /></label>
      <button type="submit" disabled={saving || !text.trim() || !range || Boolean(storageError)}>保存时间码意见</button></form>
    <p role="status">{storageError || notice}</p>
    {notes.length > 0 && <h4>本版本意见 · {notes.length} 条</h4>}
    {notes.map(note => {
      const history = rows.filter(x => x.kind === "decision" && x.noteId === note.id);
      const confirmed = comparisonRange(version, compared, { startFrame: note.startFrame, endFrame: note.endFrame }, manual);
      const canReturn = Boolean(confirmed && note.declaredBaseSha && compared?.sha256 === note.declaredBaseSha);
      return <article className="dr-note" key={note.id}><header><button type="button"
        onClick={() => onLocate(note)}>{frameClock(note.startFrame, note.fps)} · {spanLabel(note.startFrame, note.endFrame)}</button>
        <span>{decisions[history.at(-1)?.verdict || "pending"]}</span></header>
        <p><strong>{issueTypes[note.issue] || "原始意见"}</strong><br />{note.text}</p>
        {note.comparisonSha && <small>原意见对照 {shortHash(note.comparisonSha)} · {note.comparisonRange?.method === "manual"
          ? "人工确认 " + spanLabel(note.comparisonRange.startFrame, note.comparisonRange.endFrame) : "场景待确认"}</small>}
        {note.preserve && <p><strong>需保留的内容</strong><br />{note.preserve}</p>}
        {history.length > 0 && <div><strong>导演取舍</strong><ul>{history.map(d => <li key={d.id}>
          {decisions[d.verdict]} · {d.reason}{d.comparisonSha && <> · 对照 {shortHash(d.comparisonSha)}
            {d.comparisonRange?.method === "manual" ? " " + spanLabel(d.comparisonRange.startFrame, d.comparisonRange.endFrame) : "（未对齐）"}</>}
          {d.targetSha && <> · 采用版本 {shortHash(d.targetSha)}</>}</li>)}</ul></div>}
        <div className="dr-actions"><button type="button" onClick={() => { setSelected(note.id); setVerdict("pending"); setReason(""); }}>追加裁决</button>
          <button type="button" onClick={() => noteDownload(note, history)}>导出意见 JSON</button></div>
        {selected === note.id && <form onSubmit={e => saveDecision(e, note)}><label>本次裁决<select disabled={saving} value={verdict} onChange={e => setVerdict(e.target.value)}>
          {Object.entries(decisions).map(([k, label]) => <option key={k} value={k} disabled={(k === "returnToBase" && !canReturn) || (needsComparison(k, compared) && !confirmed)}>{label}</option>)}</select></label>
          {!canReturn && <small>选中已核验的声明底版，并对齐这条意见的选段后，可裁决回到底版。</small>}
          <label>裁决理由<input value={reason} disabled={saving} onChange={e => setReason(e.target.value)} /></label>
          <div className="dr-actions"><button disabled={saving || !reason.trim()}>保存裁决</button><button type="button" onClick={() => setSelected("")}>取消</button></div></form>}
      </article>;
    })}
  </section>;
}

function ReviewSession({ folder, version, versions, firstFrame, revision }) {
  const [comparisonId, setComparisonId] = useState(version.baseSha256 || "");
  const [start, setStart] = useState(String(firstFrame ?? 0));
  const [last, setLast] = useState("");
  const [manualTime, setManualTime] = useState("");
  const [manual, setManual] = useState(null);
  const [notice, setNotice] = useState("");
  const watchedRef = useRef(null);
  const compareRef = useRef(null);
  const clip = useRef(null);
  const timer = useRef(null);
  const listed = versions.some(v => v.sha256 === comparisonId);
  const baseUrl = API + "/" + encodeURIComponent(folder.id);
  const detail = useResource(listed ? baseUrl + "/versions/" + comparisonId : "", revision);
  const compared = verifiedVersion(detail, comparisonId, folder.id);
  const range = selectedRange(start, last, version);
  const aligned = comparisonRange(version, compared, range, manual);
  const playbackRange = comparisonPreview(version, compared, range, manual);
  const sameGrid = sameProgramGrid(version, compared);
  const directParent = compared && compared.sha256 === version.baseSha256;

  function stopClip() {
    clip.current = null;
    cancelAnimationFrame(timer.current);
    timer.current = null;
  }
  useEffect(() => () => cancelAnimationFrame(timer.current), []);
  function stopMedia() {
    stopClip();
    for (const media of [watchedRef.current, compareRef.current]) {
      if (media) { media.pause(); media.muted = true; }
    }
  }
  function chooseComparison(id) {
    stopMedia(); setComparisonId(id); setManualTime(""); setManual(null); setNotice("");
  }
  function exclusive(media) {
    for (const other of [watchedRef.current, compareRef.current]) {
      if (other && other !== media) { other.muted = true; other.pause(); }
    }
  }
  function advanceClip() {
    const current = clip.current;
    if (!current) return;
    if (current.media.currentTime >= current.end || current.media.ended) {
      stopClip();
      current.media.pause();
      return;
    }
    timer.current = requestAnimationFrame(advanceClip);
  }
  async function playClip(media, selection, target) {
    if (!media || !selection || !hasFrameGrid(target)) return;
    stopMedia(); setNotice("");
    const bounds = previewWindow(selection, target);
    const current = { media, end: bounds.end };
    try {
      media.currentTime = bounds.start;
      media.muted = false;
      if (media.volume === 0) media.volume = 1;
      clip.current = current;
      await media.play();
      if (clip.current === current) advanceClip();
    } catch {
      if (clip.current === current) { stopClip(); setNotice("片段无法播放，请检查媒体文件或浏览器声音权限。"); }
    }
  }
  function capture() {
    const media = watchedRef.current;
    const frame = media?.readyState >= 1 ? playbackFrame(media.currentTime, version) : null;
    if (frame === null) { setNotice("观看版尚未就绪"); return; }
    setStart(String(frame)); setLast(""); setNotice("");
  }
  function locate(note) {
    stopMedia();
    if (note.watchedEvidenceSha && note.watchedEvidenceSha !== (version.evidenceSha256 || version.timelineFingerprint)) {
      setNotice("此意见引用的剪辑凭据已经变化，先核对原意见导出的区间。");
      return;
    }
    setStart(String(note.startFrame)); setLast(note.endFrame === note.startFrame + 1 ? "" : String(note.endFrame - 1));
    setManual(null); setManualTime("");
    // Reopening a note must not project today's selected cut onto a historical comparison.
    setComparisonId(note.comparisonSha || "");
    if (note.comparisonRange?.method === "manual") {
      setManual({ watchedSha: version.sha256, comparedSha: note.comparisonSha,
        watchedFrame: note.startFrame, watchedEndFrame: note.endFrame, comparedFrame: note.comparisonRange.startFrame,
        watchedEvidenceSha: note.watchedEvidenceSha, comparisonEvidenceSha: note.comparisonEvidenceSha });
      setManualTime(String(note.comparisonRange.startFrame));
    }
    if (watchedRef.current) watchedRef.current.currentTime = note.startFrame / version.fps;
    setNotice("");
  }
  function assignAnchor(f) {
    if (range && f !== null) {
      setManual({ watchedSha: version.sha256, comparedSha: compared.sha256, watchedFrame: range.startFrame,
        watchedEndFrame: range.endFrame, comparedFrame: f, watchedEvidenceSha: version.evidenceSha256 || version.timelineFingerprint,
        comparisonEvidenceSha: compared.evidenceSha256 || compared.timelineFingerprint });
      setManualTime(String(f));
    }
  }
  const edits = editSummary(version);
  const ended = (event) => { if (event.currentTarget === clip.current?.media && event.currentTarget.paused) stopClip(); };
  const played = (event) => { exclusive(event.currentTarget); event.currentTarget.muted = false; };
  const failed = (event) => {
    if (event.currentTarget === clip.current?.media) stopClip();
    setNotice("该版本的媒体无法播放，请刷新并重新核验文件。");
  };
  return <section className="dr-session" aria-label="版本审片">
    <div className="dr-revision-bar">
      <label>对照版本<select value={comparisonId} onChange={e => chooseComparison(e.target.value)}>
        <option value="">仅看当前版本</option>
        {comparisonId && !listed && <option value={comparisonId}>目录中缺少此底版 · {shortHash(comparisonId)}</option>}
        {versions.filter(v => v.sha256 !== version.sha256).map(v => <option value={v.sha256} key={v.sha256}>{v.title}{v.sha256 === version.baseSha256 ? "（凭据底版）" : ""}</option>)}
      </select></label>
      <span>底版指纹 <code>{shortHash(version.baseSha256)}</code></span>
    </div>
    <div className="dr-players">
      <MediaPanel label="观看版" version={version} mediaRef={watchedRef} onPlay={played} onPause={ended} onFailure={failed}
        onReady={event => { if (firstFrame != null && hasFrameGrid(version)) event.currentTarget.currentTime = firstFrame / version.fps; }} />
      {compared && <MediaPanel label={directParent ? "底版" : "对照版"} key={compared.sha256} version={compared}
        mediaRef={compareRef} onPlay={played} onPause={ended} onFailure={failed} />}
    </div>
    {detail.loading && <p role="status">正在核验对照版文件…</p>}
    {(detail.error || (detail.data && !compared)) && <p role="alert">{detail.error || "对照版身份核验失败"}</p>}
    <div className="dr-workspace"><div>
      <section className="dr-cues"><h3>标记时间码</h3>
        <div className="dr-field-row"><label>起点 · 时间码或帧号<input value={start} placeholder="4:07.000 或 5928" onChange={e => setStart(e.target.value)} /></label>
          <label>末帧 · 可选<input value={last} placeholder="单帧留空" onChange={e => setLast(e.target.value)} /></label></div>
        <div className="dr-actions"><button type="button" onClick={capture}>取观看版当前帧</button>
          <button type="button" disabled={!range} onClick={() => { stopMedia(); if (watchedRef.current) watchedRef.current.currentTime = range.startFrame / version.fps; }}>定位到起点</button></div>
        {range ? <p className="dr-location">节目帧 <code>{spanLabel(range.startFrame, range.endFrame)}</code> · {frameClock(range.startFrame, version.fps)} · {version.fps} fps</p> :
          <p role="status">{hasFrameGrid(version) ? "请输入有效时间码或帧号，末帧须位于起点之后或同一帧。" : "缺少已核验的帧率或总帧数。"}</p>}
        {compared && <div className="dr-manual"><p>{aligned ? "已人工确认两版选段的对应位置。" :
          sameGrid ? "同节目时码（场景待确认）。可先试听，再确认场景位置。" : "请在对照版指定与观看版选段对应的起始帧。"}</p>
          <label>对照版对应位置<input value={manualTime} placeholder="时间码或帧号" onChange={e => { setManualTime(e.target.value); setManual(null); }} /></label>
          <button type="button" disabled={!range || readFrame(manualTime, compared) === null} onClick={() => assignAnchor(readFrame(manualTime, compared))}>确认对应位置</button>
          {sameGrid && <button type="button" disabled={!range} onClick={() => assignAnchor(range.startFrame)}>确认场景对应于同一节目时码</button>}
          {aligned?.method === "manual" && <p>手动对应至对照版第 {aligned.startFrame} 帧</p>}
          {manual && !aligned && <p>选段、凭据或对应位置已变化，请重新对齐。</p>}</div>}
        <div className="dr-actions"><button type="button" disabled={!range} onClick={() => playClip(watchedRef.current, range, version)}>观看版原声回放</button>
          {compared && <button type="button" disabled={!playbackRange} onClick={() => playClip(compareRef.current, playbackRange, compared)}>对照版原声回放</button>}</div>
        <small>回放包含选段前后各两秒，至片头片尾为止。</small>
        {typeof version.audioMatch === "boolean" && <p>剪辑凭据报告底版音轨{version.audioEvidence === "decoded_and_packets" ? "解码与音频包" : "解码"}比对
          {version.audioMatch ? "一致" : "存在差异"}</p>}
        {notice && <p role="status">{notice}</p>}
      </section>
      {edits && <details><summary>全片变动区间 · {edits.changedSections.length} 段</summary>
        {edits.changedSections.length ? <ul>{edits.changedSections.map((section, i) => <li key={i}>
          {sectionNames[section.kind]} · 节目帧 {spanLabel(section.startFrame, section.endFrame)} · {section.source} · {shortHash(section.sourceSha256)}
        </li>)}</ul> : <p>剪辑凭据没有列出创意修改或重编码衔接区间。</p>}</details>}
      <Evidence version={version} range={range} />
      {compared && aligned && <details><summary>对照版选段来源</summary><Evidence version={compared} range={aligned} /></details>}
    </div><ReviewNotes folder={folder} version={version} compared={compared} range={range} aligned={aligned} manual={manual} onLocate={locate} /></div>
  </section>;
}

function FolderReview({ folder, targetSha, targetFrame, targetSeconds, revision }) {
  const path = API + "/" + encodeURIComponent(folder.id) + "/versions";
  const list = useResource(path, revision);
  const [selected, setSelected] = useState(null);
  const versions = list.data?.versions || [];
  const requested = selected ?? (targetSha || remembered(folder.id));
  const sha = versions.some(v => v.sha256 === requested) ? requested : "";
  const result = useResource(sha ? path + "/" + sha : "", revision);
  const version = verifiedVersion(result, sha, folder.id);
  const firstFrame = version && sha === targetSha
    ? targetSeconds != null ? playbackFrame(targetSeconds, version) : readFrame(targetFrame, version)
    : null;
  if (list.loading) return <p role="status">正在读取目录中的版本凭据…</p>;
  if (list.error) return <p role="alert">{list.error}</p>;
  return <>
    <label className="dr-select">观看版本<select value={sha} onChange={e => { setSelected(e.target.value); remember(folder.id, e.target.value); }}>
      <option value="">选择要审看的版本</option>
      {versions.map(v => <option key={v.sha256} value={v.sha256}>{v.title}</option>)}</select></label>
    {requested && !sha && <p role="status">当前目录没有所选版本 {shortHash(requested)}，可以切换目录或另选版本。</p>}
    {!versions.length && <p>目录中没有可读取的成片与版本凭据。</p>}
    {list.data?.warnings?.length > 0 && <details><summary>读取提示（{list.data.warnings.length}）</summary><ul>{list.data.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul></details>}
    {result.loading && <p role="status">正在核验观看版文件…</p>}
    {(result.error || (result.data && !version)) && <p role="alert">{result.error || "观看版身份核验失败"}</p>}
    {version && <ReviewSession key={version.sha256} folder={folder} version={version} firstFrame={firstFrame} versions={versions} revision={revision} />}
  </>;
}

export function DirectorReview({ initialSha, initialSeconds }) {
  const [revision, setRevision] = useState(0);
  const list = useResource(API + "/folders", revision);
  const query = new URLSearchParams(typeof window === "undefined" ? "" : window.location.search);
  const [folderId, setFolderId] = useState(() => query.get("reviewFolder") || remembered("folder"));
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState("");
  const [chosen, setChosen] = useState(null);
  const folders = list.data?.folders || [];
  const folder = folders.find(f => f.id === folderId) || (chosen?.id === folderId ? chosen : null)
    || (!query.has("reviewFolder") ? folders[0] : null);
  const targetSha = initialSha || query.get("reviewVersion");
  async function chooseDirectory() {
    if (opening) return;
    setOpening(true); setError("");
    try {
      const { folder: picked } = await requestJson(API + "/folders", { method: "POST", headers: { "X-AI-Video-Action": "choose-review-folder" } });
      if (picked) { setChosen(picked); setFolderId(picked.id); remember("folder", picked.id); setRevision(v => v + 1); }
    } catch (e) { setError(e.message); }
    finally { setOpening(false); }
  }
  return <section className="director-review" aria-label="导演时间码审片">
    <div className="dr-header"><h2>导演审片</h2><div className="dr-actions"><button type="button" disabled={opening || Boolean(list.error)} onClick={chooseDirectory}>
      {opening ? "等待选择目录…" : "选择成片目录"}</button><button type="button" onClick={() => { setError(""); setChosen(null); setRevision(v => v + 1); }}>刷新</button></div></div>
    {(list.error || error) && <p role="alert">{error || list.error}</p>}
    {list.loading && <p role="status">正在读取成片目录…</p>}
    {list.data && !folders.length && <p>请选择含成片和剪辑凭据的本机目录。</p>}
    {folders.length > 0 && <label className="dr-select">成片目录<select value={folder?.id || ""} onChange={e => { setChosen(null); setFolderId(e.target.value); remember("folder", e.target.value); }}>
      {!folder && <option value="">选择已打开的目录</option>}{folders.map(f => <option key={f.id} value={f.id}>{f.label}</option>)}</select></label>}
    {folder && <FolderReview key={folder.id + ":" + (targetSha || "") + ":" + (initialSeconds ?? "")} folder={folder} targetSha={targetSha}
      targetFrame={query.get("reviewFrame")} targetSeconds={initialSha ? initialSeconds : null} revision={revision} />}
  </section>;
}
