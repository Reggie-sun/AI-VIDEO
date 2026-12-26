import React, { useCallback, useEffect, useId, useRef, useState } from "react";
import { X } from "@phosphor-icons/react";
import { createPortal } from "react-dom";
import { AudibleVideo } from "./media-player.jsx";
import "./reference-media.css";

export function ReferenceLightbox({ reference, url, onClose }) {
  const titleId = useId();
  const closeRef = useRef(null);
  useEffect(() => {
    const previous = document.activeElement;
    const keydown = (event) => {
      if (event.key === "Escape") onClose();
      if (event.key === "Tab") { event.preventDefault(); closeRef.current?.focus(); }
    };
    document.addEventListener("keydown", keydown);
    closeRef.current?.focus();
    return () => { document.removeEventListener("keydown", keydown); previous?.focus?.(); };
  }, [onClose]);
  return createPortal(
    <div className="reference-lightbox" onMouseDown={onClose}>
      <figure role="dialog" aria-modal="true" aria-labelledby={titleId} onMouseDown={(event) => event.stopPropagation()}>
        <button ref={closeRef} type="button" onClick={onClose} aria-label="关闭 Reference 图片预览"><X size={20} /></button>
        <img src={url} alt={`${reference.role || "reference"} ${reference.asset_id || ""}`} />
        <figcaption id={titleId}><strong>{reference.role || "reference"}</strong><span>{reference.asset_id || "未标注 asset"}</span><small>点击遮罩、关闭按钮或按 Esc 退出</small></figcaption>
      </figure>
    </div>, document.body
  );
}


function mediaPath(media) {
  const token = media?.token || media?.media_token;
  return typeof token === "string" && /^[A-Za-z0-9_-]{6,128}$/.test(token)
    ? `/api/runs/media/${encodeURIComponent(token)}` : null;
}

export function ReferenceMedia({ media, label = "参考素材", onError, onSelect, imageUrl, onLoad }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  const url = imageUrl || mediaPath(media);
  if (!url) return <p className="reference-unavailable">{label} · 暂无可验证预览</p>;
  if (media.mime_type?.startsWith("video/")) return <AudibleVideo compact src={url} preload="none" aria-label={label} onError={onError} />;
  if (!media.mime_type?.startsWith("image/")) return <p className="reference-unavailable">{label} · 此类型暂无预览</p>;
  return <>
    <button type="button" className="reference-image-button" aria-label={`放大 ${label}`} onClick={() => { onSelect?.(); setOpen(true); }}>
      <img src={url} alt={label} onLoad={onLoad} onError={onError} loading="lazy" />
    </button>
    {open && <ReferenceLightbox reference={{ role: label, asset_id: media.asset_id }} url={url} onClose={close} />}
  </>;
}

const SOURCE_LABELS = {
  character: "角色参考", scene: "场景参考", shot: "Shot 素材",
  preparation: "制图来源", review_only: "仅供审阅", not_selected: "未选原因",
};

export function groupAuthoredReferences(references) {
  const groups = new Map();
  references.forEach((ref, index) => {
    const identity = ref.media?.sha256 || ref.media?.token || ref.media?.media_token;
    // Only combine the same asset and verified media; missing identity is not evidence of equality.
    const key = identity && ref.asset_id ? JSON.stringify([ref.asset_id, ref.asset_sha256, identity]) : `unverified:${index}`;
    if (!groups.has(key)) groups.set(key, { ...ref, usages: [] });
    const usages = groups.get(key).usages;
    if (!usages.some((usage) => usage.source_kind === ref.source_kind && usage.source_id === ref.source_id &&
        usage.role === ref.role && usage.source_revision === ref.source_revision && usage.position === ref.position &&
        usage.edition?.edition_hash === ref.edition?.edition_hash)) {
      const { source_kind, source_id, role, source_name, source_revision, position, edition } = ref;
      usages.push({ source_kind, source_id, role, source_name, source_revision, position, edition });
    }
  });
  return [...groups.values()];
}

// The image opened in the lightbox is the exact snapshot measured here, never a
// second read of the mutable URL. The server separately checks containment and bytes.
function ExactImage({ item, url, onSelect }) {
  const [snapshot, setSnapshot] = useState(null);
  const [decoded, setDecoded] = useState(false);
  const container = useRef(null);
  useEffect(() => {
    const controller = new AbortController();
    let localUrl;
    const observer = new IntersectionObserver(async (entries) => {
      if (!entries.some((entry) => entry.isIntersecting)) return;
      observer.disconnect();
      try {
        const response = await fetch(url, { signal: controller.signal, cache: "no-store", redirect: "error" });
        if (!response.ok) throw new Error();
        const bytes = await response.arrayBuffer();
        const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
        const digest = Array.from(hash, (b) => b.toString(16).padStart(2, "0")).join("");
        if (bytes.byteLength !== item.media.bytes || digest !== item.asset_sha256) throw new Error();
        if (controller.signal.aborted) return;
        localUrl = URL.createObjectURL(new Blob([bytes], { type: item.media.mime_type }));
        setSnapshot({ localUrl, digest });
      } catch {
        if (!controller.signal.aborted) setSnapshot(false);
      }
    }, { rootMargin: "160px" });
    observer.observe(container.current);
    return () => {
      observer.disconnect();
      controller.abort();
      if (localUrl) URL.revokeObjectURL(localUrl);
    };
  }, [url, item.asset_sha256, item.media.bytes, item.media.mime_type]);
  return <div ref={container} className="reference-snapshot">
    {snapshot ? <>
      <ReferenceMedia media={item.media} label={item.asset_id} imageUrl={snapshot.localUrl}
        onSelect={onSelect} onLoad={() => setDecoded(true)} onError={() => setSnapshot(false)} />
      {decoded && <Digest hash={snapshot.digest} label="实际展示" />}
    </>
      : <p className={snapshot === false ? "reference-unavailable" : ""}>
        {snapshot === false ? "图片加载失败或内容不符 · 未核" : "等待核对原图"}</p>}
  </div>;
}

function ReferencePreview({ item, onSelect }) {
  const media = item.media;
  const url = mediaPath(media);
  const exact = Object.hasOwn(item, "asset_sha256");
  if (exact && (!url || !item.asset_sha256 || item.asset_id !== media.asset_id ||
      item.asset_sha256 !== media.sha256 || (item.size_bytes != null && item.size_bytes !== media.bytes) ||
      (item.mime_type && item.mime_type !== media.mime_type))) {
    return <p className="reference-unavailable">素材缺失或版本不符 · 未核</p>;
  }
  if (exact && media.mime_type?.startsWith("image/")) {
    return <ExactImage key={[url, item.asset_sha256, media.mime_type, media.bytes].join(":")}
      item={item} url={url} onSelect={onSelect} />;
  }
  return <ReferenceMedia media={media} label={item.asset_id || item.role} />;
}

function ReferenceGrid({ items, truncated, children }) {
  const [expanded, setExpanded] = useState(false);
  const visible = expanded ? items : items.slice(0, 32);
  return <>
    <div className="shot-reference-grid">{visible.map(children)}</div>
    {visible.length < items.length && <button type="button" className="reference-more" onClick={() => setExpanded(true)}>
      已显示 {visible.length} / {items.length}，加载全部素材
    </button>}
    {truncated && <p className="reference-unavailable">来源清单被截断 · 仅有 {items.length} 项，无法完整核对</p>}
  </>;
}

function Digest({ hash, label }) {
  return hash && <details className="reference-digest"><summary>{label} · {hash.slice(0, 10)}…</summary><code>{hash}</code></details>;
}

function ReferenceUsage({ usage }) {
  const edition = usage.edition;
  if (edition) return <>
    <small className="reference-link">本镜锁定 · {edition.series_id} / {usage.source_id} · 版本 v{edition.version}</small>
    <small>形态 {edition.form} · 视角 {edition.view}</small>
    <small>用途 {usage.role}</small>
    <Digest hash={edition.edition_hash} label="清单" />
  </>;
  return <small>
    {SOURCE_LABELS[usage.source_kind] || "创作素材"} · {usage.source_id} · {usage.role}
    {usage.position && " · " + usage.position}
    {usage.source_name && " · " + usage.source_name}{usage.source_revision && " · 修订 " + usage.source_revision}
  </small>;
}

export function AuthoredReferences({ shot, attempt }) {
  const controls = attempt?.reference_controls;
  const references = groupAuthoredReferences([
    ...(shot?.authored_references || []), ...(controls?.supplemental_references || []),
  ]);
  return <section className="shot-reference-section" aria-label="生成前创作参考">
    <h4>生成前创作参考与素材</h4>
    <p>{attempt ? "请求当时的创作版本" : "当前创作版本"} · 镜头修订 {shot?.revision || "—"}，不代表已提交给模型</p>
    {(attempt || shot)?.reference_choices_unavailable && <p className="reference-unavailable">本镜锁定版本未核，无法确认选用了哪张图。</p>}
    {attempt && <div className="reference-story">
      <strong>{controls?.project_id || "项目未核"}{controls?.project_revision && " · 修订 " + controls.project_revision}</strong>
      <div>{attempt.target_shot_id} · 分镜单元 {controls?.unit_id || "未核"}</div>
      {shot.character_ids?.map((id) => {
        const character = controls?.characters?.find((c) => c.id === id);
        return <div key={id}>角色 {id} · {character?.revision ? "修订 " + character.revision : "修订未核"}</div>;
      })}
      <div tabIndex={0} className="reference-intent">{shot.intent || "意图未核"}</div>
      {!controls?.events?.length && <p>镜头内动作时点未核</p>}
      {controls?.events?.map((event) => <p key={event.event_id}>
        {{ start: "起势", interior: "中段", end: "收尾" }[event.phase] || "时点未核"}
        {event.at_seconds != null && " · " + event.at_seconds + " s"} · {event.visual_state}
        {event.control === "review_only" && " · 仅审阅"}{event.priority === "required" && " · 必需"}</p>)}
      {controls?.identity_waivers?.map((w) => <p key={w.character_id}>身份豁免声明 · {w.character_id} · {w.reason}</p>)}
      {controls?.gaps?.map((gap) => <p className="reference-unavailable" key={gap}>{gap}</p>)}
    </div>}
    <ReferenceGrid items={references} truncated={shot?.authored_references_truncated}>{(ref, i) => {
      const inputs = attempt?.input_bindings || [];
      const selected = inputs.filter((row) => row.asset_id === ref.asset_id && row.asset_sha256 && row.asset_sha256 === ref.asset_sha256);
      return <article key={[ref.asset_id, ref.asset_sha256, i].join(":")}>
        <ReferencePreview item={ref} />
        <strong>{ref.asset_id}</strong>
        {ref.usages.map((usage, index) => <ReferenceUsage key={index} usage={usage} />)}
        {attempt && <small className="reference-link">{selected.length
          ? selected.map((row) => row.native_index != null ? "槽位 " + row.native_index : "绑定请求").join("、")
          : attempt.input_bindings_truncated || !ref.asset_sha256 ? "绑定未核"
          : ref.usages.some((u) => u.source_kind === "not_selected") ? "本次未选" : "未绑定请求 · 原因未核"}</small>}
        <Digest hash={ref.asset_sha256} label="素材" />
      </article>;
    }}</ReferenceGrid>
    {!references.length && <p>尚未登记此 Shot、角色或场景的参考素材</p>}
  </section>;
}

// Offsets in the Python adapter count Unicode code points, not UTF-16 units.
export function promptPieces(prompt, inputs) {
  const chars = Array.from(prompt);
  const markers = inputs.flatMap((item) => (item.markers || []).map((m) => ({ ...m, index: item.native_index })));
  const pieces = [];
  let cursor = 0;
  for (const { index, literal, offset, source } of markers.sort((a, b) => a.offset - b.offset)) {
    if (!Number.isInteger(index) || !Number.isInteger(offset) || offset < cursor || !literal) return null;
    const next = offset + Array.from(literal).length;
    if (chars.slice(offset, next).join("") !== literal) return null;
    pieces.push({ text: chars.slice(cursor, offset).join("") }, { index, text: literal, source });
    cursor = next;
  }
  return [...pieces, { text: chars.slice(cursor).join("") }];
}

const ROLE_NAMES = { reference: "参考图", first_frame: "首帧", last_frame: "尾帧", reference_video: "参考视频", reference_audio: "参考音频" };

export function RequestReferences({ attempt }) {
  const inputs = attempt?.input_bindings || [];
  const prompt = attempt?.prompt_text || "";
  const pieces = promptPieces(prompt, inputs);
  const [selection, select] = useState(null);
  const text = useRef(null);
  useEffect(() => {
    if (selection?.locate) text.current?.querySelector("mark.active")?.scrollIntoView({ block: "nearest" });
  }, [selection]);
  const controls = attempt?.reference_controls || {};
  const output = attempt?.effective_output || {};
  const provider = attempt?.provider || {};
  return <section className="shot-reference-section" aria-label="生成请求参考">
    <h4>本次生成请求参考</h4>
    <p>来自请求绑定 · {attempt?.phase === "request" ? "未提交" : "执行阶段 " + (attempt?.phase || "未核")} · {" "}
      <span className={controls.dispatch_mapping === "FAIL" ? "reference-unavailable" : undefined}>
        {controls.dispatch_mapping === "PASS" ? "派发素材与请求一致" :
          controls.dispatch_mapping === "FAIL" ? "派发素材或回执不符" : "派发一致性未核"}
      </span>
    </p>
    <div className="reference-params">
      <strong>{provider.model || "模型未核"} · {attempt?.mode || "模式未核"}</strong>
      <span>{output.resolution_label || (output.width && output.height ? output.width + " × " + output.height : "尺寸未核")} · {output.ratio || "画幅未核"} · {output.duration_seconds ? output.duration_seconds + " 秒" : "时长未核"} · {output.native_audio === true ? "原声" : output.native_audio === false ? "无原声" : "声音未核"}</span>
      <span>配置 {provider.profile_version || "未核"} · 编译器 {controls.compiler_id || "未核"} {controls.compiler_version || ""}</span>
      <span>模板 {controls.template === "NOT_APPLICABLE" ? "不适用" : "未核"} · 种子 {controls.seed ?? "未提供"}</span>
    </div>
    {controls.mixed_media && <p className="reference-unavailable">混合媒体仅列原生槽位，完整校验未支持。</p>}
    {!controls.scope && <p>此路径未按即梦剧情多参考规则核验。</p>}
    <ReferenceGrid items={inputs} truncated={attempt?.input_bindings_truncated}>{(ref, i) => {
      const index = ref.native_index;
      const selected = index != null && index === selection?.index;
      const duties = controls.needs?.filter((need) => need.asset_id === ref.asset_id) || [];
      return <article className={selected ? "is-reference-selected" : ""} key={[ref.role, ref.asset_id, i].join(":")}>
        <ReferencePreview item={ref} onSelect={() => select({ index })} />
        <strong>{index != null && index + " · "}{ref.asset_id || "未标注素材"}</strong>
        <small>{ROLE_NAMES[ref.role] || ref.role} · {ref.native_role || ref.role}</small>
        {ref.semantic_evidence?.map((e, j) => <small key={j}>{e.canonical_owner_id || "归属未核"} · {e.role}</small>)}
        {duties.map((need) => <small key={need.need_id}>{need.priority === "required" ? "必需" : "可选"} · {need.purpose}</small>)}
        {pieces && ref.markers?.length > 0 && <button type="button" className="reference-marker"
          aria-pressed={selected} onClick={() => select({ index, locate: true })}>{ref.markers[0].literal} ↘</button>}
        <Digest hash={ref.asset_sha256} label="素材" />
      </article>;
    }}</ReferenceGrid>
    {!inputs.length && <p>{attempt?.mode === "text_to_video" ? "T2V 文本生成，无参考素材绑定" : "未记录可显示的请求参考素材"}</p>}
    <h4>最终文案</h4>
    {!pieces && <p className="reference-unavailable">正文标记不符 · 未核</p>}
    <div className="reference-prompt" ref={text} tabIndex={0}>{pieces?.map((piece, i) => piece.index == null
      ? piece.text : <mark key={i} className={piece.index === selection?.index ? "active" : ""}
        title={{ author: "作者", adapter: "适配器" }[piece.source] || "来源未核"}>{piece.text}</mark>) || prompt}{!prompt && "未核"}</div>
    <Digest hash={controls.prompt_sha256} label="正文" />
  </section>;
}

export function ReferenceComparison({ attempt }) {
  const shot = attempt.shot_snapshot;
  const exact = attempt.shot_snapshot_status === "verified" && shot?.shot_id && shot.shot_id === attempt.target_shot_id &&
    Number.isInteger(shot.revision) && shot.revision === attempt.target_shot_revision &&
    shot.content_hash && shot.content_hash === attempt.target_shot_content_hash;
  return <div className="reference-comparison">
    <div className="reference-boundary">镜头参考对照 · 只读　画面审查未核　
      {attempt.reference_controls?.approval_evidence === "sealed_v2" && exact
        ? "用户认可有封存记录（/2）" : "用户认可未核"}</div>
    <div className="reference-columns" key={attempt.attempt_id}>
      {exact ? <AuthoredReferences attempt={attempt} shot={{ ...shot, authored_references: attempt.authored_references,
        authored_references_truncated: attempt.authored_references_truncated }} /> :
        <p className="reference-unavailable">请求当时的创作版本未核，未使用当前素材替代。</p>}
      <RequestReferences attempt={attempt} />
    </div>
  </div>;
}
