import React from "react";
import "./director-shot-review.css";

const kinds = { action: "动作", dialogue: "对白", reaction: "反应", lip_sync: "口型", sound: "声音" };
const repairs = { replace_or_reshoot: "查找替换素材，仍缺时补拍", listen_same_take: "对同一原片补听审",
  trim_existing: "尝试局部剪辑" };
const windows = { usable: "可用", protected: "需保留", removable: "可移除" };

function windowLabel(window) {
  return `${(window.startMs / 1000).toFixed(3)}–${(window.endMs / 1000).toFixed(3)} 秒`;
}

function Source({ sources, id }) {
  const source = sources.find(item => item.id === id);
  return source && <small className="dr-shot-source" title={source.sha256}>{source.label} · {source.sha256.slice(0, 12)}</small>;
}

function Details({ fields }) {
  const rows = fields.filter(([, value]) => value !== undefined);
  return rows.length > 0 && <dl className="dr-shot-details">{rows.map(([label, value]) => <div key={label}>
    <dt>{label}</dt><dd>{value}</dd>
  </div>)}</dl>;
}

function Listen({ playable, window, onPlay, children = "回放原声" }) {
  return playable && window && <button type="button" onClick={() => onPlay(window)}>{children}</button>;
}

function Finding({ finding, review, playable, onPlay, onLink }) {
  const { action, dialogue } = finding;
  const history = (review.decisions || []).filter(item => item.observationId === finding.id);
  return <article className="dr-shot-finding" aria-label={finding.label}>
    <header><h4>{finding.label}</h4><span>{kinds[finding.kind]}</span>
      {finding.window && <span>{windowLabel(finding.window)}</span>}
      <strong className="dr-shot-verdict" data-verdict={finding.verdict}>原判 {finding.verdict}</strong></header>
    <p>{finding.observation}</p>
    <Source sources={review.sources} id={finding.sourceId} />
    {action && <Details fields={[["触发", action.trigger], ["接触", action.contact], ["方向", action.direction], ["完成态", action.completion]]} />}
    {dialogue && <Details fields={[["台词", dialogue.line], ["说话人", dialogue.speaker],
      ["说话人出镜", typeof dialogue.onScreen === "boolean" ? (dialogue.onScreen ? "画内" : "画外") : undefined],
      ["听者反应", dialogue.listenerReaction]]} />}
    {finding.repair && <p className="dr-shot-repair"><b>建议</b> {repairs[finding.repair]}</p>}
    <div className="dr-actions">
      <Listen playable={playable} window={finding.window} onPlay={onPlay}>回放问题区间</Listen>
      {playable && finding.window && <button type="button" onClick={() => onLink(finding)}>记入导演意见</button>}
    </div>
    {finding.transcripts?.length > 0 && <section className="dr-shot-transcripts" aria-label="转写证据">
      <strong>转写证据</strong>
      <ul>{finding.transcripts.map((item, index) => <li key={index}>
        <b>{item.label}</b> · <span>{windowLabel(item.window)}</span><p>{item.text}</p>
        <Source sources={review.sources} id={item.sourceId} />
        <Listen playable={playable} window={item.window} onPlay={onPlay} />
      </li>)}</ul>
    </section>}
    {history.length > 0 && <section aria-label="既有裁决" className="dr-shot-history">
      <ul>{history.map((item, index) => <li key={index}>
        <b>{item.kind === "human_listening" ? "既有人耳判断" : "本镜采用记录"}</b>
        {item.kind === "scoped_use" && <> · {review.shotId}</>}
        {item.window && <> · {windowLabel(item.window)}</>}
        {item.speed != null && <> · {item.speed}×</>}
        <p>{item.observation}</p>
        <Source sources={review.sources} id={item.sourceId} />
        <Listen playable={playable} window={item.window} onPlay={onPlay} />
      </li>)}</ul>
    </section>}
  </article>;
}

export function DirectorShotReview({ version, onPlay, onLink }) {
  const review = version.shotReview;
  const playable = Boolean(version.mediaUrl);
  return <section className="dr-shot-review" aria-label="逐镜问题">
    <h3>逐镜问题</h3>
    <p className="dr-shot-context">{[review.scene, review.shotId, review.takeLabel].filter(Boolean).join(" · ")}</p>
    {!playable && <p role="status">{version.mediaStatus === "mismatch" ? "原片与审片凭据不符，仅显示历史证据。" :
      "本机缺少对应原片，仅显示历史证据。"}</p>}
    {review.observations.map(finding => <Finding key={finding.id} finding={finding} review={review}
      playable={playable} onPlay={onPlay} onLink={onLink} />)}
    {review.windows?.length > 0 && <section className="dr-shot-windows" aria-label="原片区间">
      <h4>原片区间</h4>
      <ul>{review.windows.map((item, index) => <li key={index}>
        <b>{windows[item.kind]}</b> · {windowLabel(item.window)}<p>{item.reason}</p>
        <Source sources={review.sources} id={item.sourceId} />
        <Listen playable={playable} window={item.window} onPlay={onPlay} />
      </li>)}</ul>
    </section>}
  </section>;
}
