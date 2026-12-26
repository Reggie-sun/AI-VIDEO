"""Self-contained, read-only Jimeng candidate and historical comparison boards."""

from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from html import escape
from io import BytesIO

from PIL import Image

from ai_video.production.jimeng_reference_preview import reference_rows_sha256
from ai_video.production.preview_approval import validated_display_artifacts


def _text(value):
    if value is None or value in ("", "NOT_EVALUATED"):
        return "未核"
    return escape(str(value))


def _state(label, value, *, incomplete=False):
    if incomplete and value == "PASS":
        value = None
    style, verdict = {"PASS": ("ok", "通过"), "FAIL": ("fail", "未通过")}.get(value, ("", "未核"))
    return f'<span>{label} <b class="{style}">{verdict}</b></span>'


def _prompt(text, references):
    # Offsets are Unicode character positions in the exact compiled text.
    occurrences = sorted((m["offset"], m["literal"], ref["index"])
                         for ref in references for m in ref.get("markers", ()))
    parts, cursor = [], 0
    for offset, literal, slot in occurrences:
        if not text or offset < cursor or not text.startswith(literal, offset):
            return _text(text), False
        parts.append(escape(text[cursor:offset]))
        parts.append(f'<mark data-slot="{int(slot)}">{escape(literal)}</mark>')
        cursor = offset + len(literal)
    return "".join(parts) + escape(text[cursor:]), True


def _gallery(refs, images, *, candidate=False):
    by_digest = {}
    slots, composition, identities, context = [], [], [], []
    incomplete = not refs
    for i, ref in enumerate(refs):
        raw = images[i] if candidate else images.get(ref["asset_id"])
        digest = ref.get("sha256")
        label = _text(ref.get("label") or ref["asset_id"])
        if not candidate and (ref["kind"] != "image" or not raw
                or not raw.startswith(b"\x89PNG\r\n\x1a\n") or sha256(raw).hexdigest() != digest):
            incomplete = True
            image = duplicate = '<span class="absent">缺图或内容不符</span>'
            zoom = ""
        else:
            source = by_digest.setdefault(digest, i)
            duplicate = f'<span data-copy="{source}"></span>'
            image = duplicate
            if source == i:
                data = b64encode(raw).decode("ascii")
                mime = ref["mime_type"] if candidate else "image/png"
                image = f'<img id="img-{i}" src="data:{mime};base64,{data}" alt="{label}">'
            zoom = (f'<button data-zoom="{source}" data-hash="{digest}" '
                    f'aria-label="查看{label}原图" title="查看原图">⤢</button>')

        def card(picture, caption):
            return (f'<div class="card"><button data-select="{i}" aria-pressed="false">'
                    f'<span class="picture">{picture}</span><span class="name">{caption}</span>'
                    f'</button>{zoom}</div>')

        if candidate and "stage" in ref:
            stage = {"preparation": "制图来源", "review_only": "仅供审阅", "not_selected": "未选"}[ref["stage"]]
            context.append(card(image, f'<strong>{stage} · {label}</strong><br>{_text(ref["position"])}'
                                f' · {_text(ref["purpose"])}<code>{digest}</code>'))
            continue
        marker = next((m["literal"] for m in ref.get("markers", ())), None)
        slots.append(card(image, f'<strong>{_text(ref["index"])}　{label}</strong>'
                                 f'<code>{_text(marker)}</code>'))
        if ref.get("focus") or ref.get("role") == "character":
            section = composition if ref.get("focus") else identities
            section.append(card(duplicate, f'{label} <small>{_text(ref.get("purpose"))}</small>'))
    gallery = ""
    if composition or identities:
        gallery = (f'<div class="gallery"><div>{"".join(composition)}</div>'
                   f'<div>{"".join(identities)}</div></div>')
    if context:
        gallery += (f'<h3 id="context">补充图 <small>共 {len(context)} 张，不占原生槽位</small></h3>'
                    f'<div class="supplements">{"".join(context)}</div>')
    return gallery, "".join(slots), incomplete


def _policy_hash(content):
    return "'sha256-" + b64encode(sha256(content.encode()).digest()).decode() + "'"


def render_board(report: dict, images: dict[str, bytes]) -> str:
    """Display only selected fields and verified PNGs, without opening any files or URLs."""
    adapter, refs = report["adapter"], report["references"]
    gallery, slots, incomplete = _gallery(refs, images)
    prompt = adapter.get("prompt")
    prompt_html, located = _prompt(prompt or "", refs)
    changed = (not prompt or not located or sha256(prompt.encode()).hexdigest() != report.get("prompt_sha256")
               or report.get("references_sha256") != reference_rows_sha256(refs)
               or any(ref["index"] != i or not ref.get("markers")
                      for i, ref in enumerate(refs)))
    title = f'{_text(report.get("title"))} · {_text(report["shot_id"])}'
    source = "历史首拍复盘" if report["source"] == "historical_replay" else "对照样例"
    states = "".join(_state(label, report.get(key), incomplete=(incomplete or changed) and key in {"mapping", "evidence"})
                     for key, label in (("evidence", "证据完整度"), ("mapping", "提交一致性"),
                                        ("quality", "画面审查"), ("approval", "用户认可")))
    notes = "".join(f'<li><strong>{_text(beat["label"])}</strong> {_text(beat.get("note"))}</li>'
                    for beat in report.get("beats", []))
    details = "".join(f'<li>槽位 {_text(d.get("index"))} · {_text(d.get("field"))}'
                      f'<br>期望 <code>{_text(d.get("expected"))}</code>'
                      f'<br>实际 <code>{_text(d.get("actual"))}</code></li>'
                      for d in report.get("differences", []))
    warning = '<p class="fail">参考图未能全部核对，缺失或不同的图片已隐藏。</p>' if incomplete else ""
    if changed:
        warning += '<p class="fail">正文或槽位与对照结果不一致，无法核实图文对应。</p>'
    parameters = "".join(
        f'<span><small>{label}</small> {_text(adapter.get(key))}'
        f'{" 秒" if key == "duration_seconds" and isinstance(adapter.get(key), (int, float)) else ""}</span>'
        for key, label in (("model_id", "模型"), ("mode", "模式"), ("aspect_ratio", "画幅"),
                           ("duration_seconds", "时长"), ("resolution", "分辨率"), ("audio", "声音"),
                           ("compiler", "编译器")))
    creative = (f'<aside><strong>动作风险</strong> {_text(report.get("risk"))}</aside>{gallery}'
                f'<h3>镜头动作</h3><ol>{notes}</ol><div class="results">'
                f'{_state("主动作", report.get("action"))}{_state("结束状态", report.get("exit"))}</div>')
    return _page(title, source, states, warning, creative, parameters, slots, details, prompt_html)


def _candidate_images(content, displayed):
    """Decode exactly the originals in display order, never a path or a thumbnail."""
    materials = content["materials"]
    supplements = content["authored"]["context"].get("preview_context") or ()
    refs = []
    for i, (key, data) in enumerate(displayed):
        try:
            with Image.open(BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as image:
                if getattr(image, "is_animated", False):
                    raise ValueError(f"Still image required at display[{i}]")
                image.load()
                mime = Image.MIME[image.format]
                size = image.size
        except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
            raise ValueError(f"Cannot decode display[{i}]") from exc
        if i < len(materials):
            row = materials[i]
            if (row["kind"] != "image" or row["mime_type"] != mime or row["size_bytes"] != len(data)
                    or (row["width"], row["height"]) != size or not row["markers"] or not row["owners"]
                    or row["native_path"] != f"materials[{i}]"):
                raise ValueError(f"Missing or different candidate evidence at materials[{i}]")
            refs.append(dict(index=i, asset_id=key, sha256=row["asset_sha256"], mime_type=mime,
                             markers=row["markers"]))
        else:
            refs.append({**supplements[i - len(materials)], "mime_type": mime})
    return refs


def _duty(duty):
    parts = [_text(duty[key]) for key in ("need_id", "role", "scope", "phase", "mechanism",
                                          "owner_id", "segment_id", "event_id") if duty.get(key) is not None]
    parts.append({"required": "必需", "preferred": "优先"}.get(duty["priority"], "未核"))
    if duty.get("at_seconds") is not None:
        parts.append(f'{_text(duty["at_seconds"])} 秒')
    if duty.get("after_event_ids"):
        parts.append("前序事件 " + "、".join(map(_text, duty["after_event_ids"])))
    return f'<li>{_text(duty["purpose"])} <small>{" · ".join(parts)}</small></li>'


def _duties(row):
    owners = "、".join(f'{_text(o["owner_id"])} · {_text(o["role"])}' for o in row["owners"])
    purposes = "".join(map(_duty, row["duties"]))
    sources = {"author": "作者", "adapter": "适配器"}
    mentions = "、".join(f'<code>{_text(m["literal"])}</code>（{sources.get(m["source"], "未核")}，'
                         f'偏移 {_text(m["offset"])}）' for m in row["markers"])
    return (f'<li><strong>{_text(row["asset_id"])}</strong> {_text(row["native_path"])} · '
            f'{_text(row["native_role"])}<br>归属　{owners}<ul>{purposes}</ul>'
            f'提及　{mentions}<br><small>{_text(row["mime_type"])} · {_text(row["width"])} × '
            f'{_text(row["height"])} · {_text(row["size_bytes"])} 字节</small>'
            f'<br><code>{_text(row["asset_sha256"])}</code></li>')


def _candidate_parameters(provider):
    output = provider["output"]
    if provider["name"] != "jimeng" or provider["mode"] != "reference_to_video":
        raise ValueError("Unsupported Jimeng candidate")
    params = [(key, provider.get(field)) for key, field in (
        ("模型", "model"), ("配置版本", "profile_version"), ("模式", "mode"),
        ("编译器", "compiler"), ("编译器版本", "version"), ("编译器摘要", "compiler_hash"),
        ("模板", "template"), ("种子", "seed"))]
    params += [(key, output.get(field)) for key, field in (
        ("画幅", "ratio"), ("分辨率", "resolution_label"), ("时长", "duration_seconds"),
        ("原生声音", "native_audio"), ("容器", "container"), ("格式", "mime_type"),
        ("尺寸模式", "dimension_mode"), ("计时模式", "timing_mode"),
        ("宽度", "width"), ("高度", "height"), ("帧率", "fps"), ("帧数", "frame_count"))]
    parts = []
    for label, value in params:
        text = _text(value)
        if value == "NOT_APPLICABLE":
            text = "不适用"
        if type(value) is bool:
            text = "开启" if value else "关闭"
        if label == "时长" and value is not None:
            text += " 秒"
        parts.append(f'<span><small>{label}</small> {text}</span>')
    return "".join(parts)


def render_candidate_board(preview, displayed) -> str:
    """Project a runtime preview and its ordered byte snapshots without creating approval."""
    preview = deepcopy(preview)
    try:
        originals = tuple((key, raw) for key, raw in displayed)
        if any(type(raw) is not bytes for _, raw in originals):
            raise ValueError("Expected immutable display bytes")
        validated_display_artifacts(preview, originals)
        content = preview["content"]
        refs = _candidate_images(content, originals)
        prompt_html, located = _prompt(content["prompt"], refs)
        if not located:
            raise ValueError("Candidate text markers do not match")
        gallery, slots, _ = _gallery(refs, [raw for _, raw in originals], candidate=True)
        title = (f'{_text(content["project_id"])} · {_text(content["shot_id"])}'
                 f' · 修订 {_text(content["shot_revision"])}')
        states = (f'<span>证据完整度 <b data-originals>原图 {len(refs)}/{len(refs)}</b></span>'
                  '<span>提交一致性 <b>未提交</b></span>' + _state("画面审查", None) + _state("用户认可", None))
        authored = content["authored"]
        planning = authored["intent"]["reference_planning"]
        subjects = "、".join(f'{_text(s["id"])} · 修订 {_text(s["revision"])}'
                             for s in [authored["scene"], *authored["characters"]])
        waivers = "".join(f'<li>{_text(w["character_id"])} · {_text(w["reason"])}</li>'
                          for w in planning.get("identity_waivers", ()))
        duties = "".join(_duties(row) for row in content["materials"])
        attached = {d["need_id"] for row in content["materials"] for d in row["duties"]}
        other = "".join(_duty(d) for d in authored["needs"] if d["need_id"] not in attached)
        if other:
            other = f'<h3>未绑定原生槽位的创作要求</h3><ul>{other}</ul>'
        creative = (f'<aside><strong>分镜单元 {_text(content["coverage"]["unit_id"])}</strong>'
                    f'<br>{_text(authored["text"])}</aside><p>场景与人物　{subjects}</p>'
                    f'<h3>身份豁免</h3><ul>{waivers or "<li>无</li>"}</ul>'
                    f'<h3>素材职责与正文提及</h3><ol start="0">{duties}</ol>{other}')
        parameters = _candidate_parameters(content["provider"])
        jump = '<a href="#context">查看补充图</a>' if gallery else ""
        digests = (f'<nav><a href="#inputs">查看即梦输入</a><a href="#prompt">定位最终文案</a>{jump}</nav>'
                   f'<p>待认可的内容摘要　<code>{_text(preview["content_sha256"])}</code><br>'
                   f'最终文案摘要　<code>{_text(content["prompt_sha256"])}</code></p>')
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError("Incomplete candidate preview") from exc
    return _page(title, "即梦参考图候选", states, digests, creative, parameters, slots, "", prompt_html,
                 context=gallery)


def _page(title, source, states, warning, creative, parameters, slots, details, prompt_html, *, context=""):
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:;
style-src {_policy_hash(_CSS)}; script-src {_policy_hash(_JS)}; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · {source}</title><style>{_CSS}</style></head>
<body><header><div><h1>{title}</h1><span>{source}</span></div><strong>只读 · 不可提交</strong></header>
<div class="states">{states}</div>{warning}
<main><section><h2><small>01</small>创作意图</h2>
{creative}
</section><section id="inputs"><h2><small>02</small>即梦输入</h2>
<div class="parameters">{parameters}</div>
<h3>原生槽位 <small>选图定位正文标记，点右上角看原图</small></h3>
<div class="slots">{slots}</div><ul class="diff">{details}</ul>
<h3>最终文案</h3><div id="prompt" tabindex="0">{prompt_html}</div>
</section></main>{context}<footer>离线对照 · 查看图片与文案不会形成用户认可。</footer>
<dialog aria-label="参考原图"><div><strong></strong><button aria-label="关闭原图">关闭 ×</button></div>
<img alt=""><code></code></dialog><script>{_JS}</script></body></html>"""


_CSS = """
*{box-sizing:border-box}
:root{color-scheme:dark;--paper:#f4f3ee;--muted:#a5afbd;--gold:#ebc085;--line:#353b43}
body{margin:auto;max-width:1440px;padding:28px 4%;background:#14171c;color:var(--paper);
font:15px/1.62 system-ui,"PingFang SC","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
header,header div,dialog div,h3,.results{display:flex;align-items:center;gap:16px}
header,dialog div,h3{justify-content:space-between}
h1,h2,h3{margin:0;line-height:1.4} h1{font-size:28px;letter-spacing:.035em}
header span,small,footer,code{color:var(--muted);font-size:13px;font-weight:400}
header strong,aside strong,h2 small,li::marker{color:var(--gold)}
nav{display:flex;gap:8px 20px;flex-wrap:wrap}nav a{color:var(--gold);text-underline-offset:4px}
header strong{font-size:13px;white-space:nowrap}
.states{margin:20px 0 26px;display:grid;grid-template-columns:repeat(4,1fr);
padding:14px 0;border-block:1px solid var(--line)}
.states span,.results span{color:var(--muted);font-size:14px}b{margin-left:6px}
.ok{color:#9bdfc1}.fail,.diff,.absent{color:#ffa498}
main{display:grid;grid-template-columns:44fr 56fr;gap:4%}
section,.card,.gallery>div{min-width:0}
h2{font-size:21px;margin-bottom:16px}h2 small{margin-right:10px;font:16px monospace}
h3{font-size:16px;margin:20px 0 12px;flex-wrap:wrap;gap:6px}
aside{padding:11px 14px;border-left:3px solid var(--gold);background:#2b2826;margin-bottom:18px}
aside strong{margin-right:6px}
.gallery,.slots{display:grid;gap:12px;grid-template-columns:44fr 56fr}
.supplements{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(180px,100%),1fr))}
.supplements code{margin-top:6px;overflow-wrap:anywhere}
.gallery>div:empty{display:none}.gallery>div{display:grid;gap:10px}
.slots{grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}
button{border:0;background:none;color:inherit;font:inherit;cursor:pointer;padding:0}
button:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
.card{position:relative}
[data-select]{display:flex;flex-direction:column;width:100%;height:100%;border-radius:5px;
background:#20242a;overflow:hidden;border:1px solid var(--line);text-align:left}
[data-select]:hover,[data-select][aria-pressed=true]{border-color:var(--gold);color:var(--gold)}
.picture{display:grid;place-items:center;position:relative;background:#0e1014;width:100%;
aspect-ratio:3/2;flex-grow:1}
.gallery>div:first-child .picture{aspect-ratio:9/16}
.picture img{width:100%;height:100%;position:absolute;inset:0;object-fit:contain}
.absent{font-size:13px;padding:8px}
.name{display:block;width:100%;padding:7px 9px;font-size:14px}
.name code{display:block;font-size:12px}
[data-zoom]{position:absolute;right:4px;top:4px;background:#0f1219ce;color:white;
border-radius:4px;font:19px/30px system-ui;width:30px}
[data-zoom]:hover{background:#404754}
ol,.diff{padding-left:24px;margin:0 0 12px;color:var(--muted)}
ol strong{margin-right:6px;color:var(--paper)}li+li{margin-top:8px}
.diff{color:#ffa498;margin-top:12px}.diff:empty{display:none}
.parameters{display:flex;gap:7px 22px;flex-wrap:wrap;font-size:14px}
.parameters small{margin-right:3px}
#prompt{white-space:pre-wrap;line-height:1.9;color:#d5dae2;max-height:52vh;overflow:auto;
padding:14px 18px;background:#1c2026;border:1px solid var(--line);border-radius:5px;scroll-padding:12px}
mark{color:var(--gold);background:none;font:14px monospace}
mark.active{background:var(--gold);color:#14171c;border-radius:3px;outline:2px solid var(--gold)}
footer{margin-top:26px;padding-top:16px;border-top:1px solid var(--line)}
dialog{border:1px solid var(--line);border-radius:8px;background:#16191f;max-width:96vw;max-height:96vh}
dialog::backdrop{background:#000c}dialog button{padding:6px 10px}
dialog img{display:block;max-height:74vh;max-width:100%;margin:8px auto;cursor:zoom-in}
dialog img.full{max-height:none;max-width:none;cursor:zoom-out}
@media(max-width:980px){main{grid-template-columns:1fr;gap:32px}body{max-width:760px}}
@media(max-width:600px){
body{padding:18px 4%}header div{display:block}h1{font-size:23px}
.states,.slots{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.name{font-size:13px;padding:6px}.gallery{gap:8px}#prompt{padding:11px}
}
"""

_JS = """
const dialog = document.querySelector('dialog');
const photo = dialog.querySelector('img');
const promptBox = document.querySelector('#prompt');
for (const node of document.querySelectorAll('[data-copy]')) {
  const copy = document.getElementById('img-' + node.dataset.copy).cloneNode();
  copy.removeAttribute('id');
  node.replaceWith(copy);
}
for (const img of document.querySelectorAll('.picture img')) {
  img.decode().catch(() => {
    const status = document.querySelector('[data-originals]');
    if (status) {
      status.textContent = '原图无法解码';
      status.classList.add('fail');
    }
    for (const status of document.querySelectorAll('.states span:nth-child(-n+2) .ok')) {
      status.textContent = '未核';
      status.classList.remove('ok');
    }
    img.alt = '无法解码';
  });
}
const selects = document.querySelectorAll('[data-select]');
for (const button of selects) {
  button.onclick = () => {
    if (button.closest('.supplements')) {
      button.parentElement.querySelector('[data-zoom]').click();
      return;
    }
    const key = button.dataset.select;
    for (const item of selects) item.setAttribute('aria-pressed', String(item.dataset.select === key));
    for (const mark of promptBox.querySelectorAll('mark'))
      mark.classList.toggle('active', mark.dataset.slot === key);
    promptBox.querySelector('mark.active')?.scrollIntoView({block:'nearest'});
  };
}
for (const button of document.querySelectorAll('[data-zoom]')) {
  button.onclick = () => {
    photo.src = document.getElementById('img-' + button.dataset.zoom).src;
    photo.classList.remove('full');
    photo.alt = button.parentElement.querySelector('.name').innerText;
    dialog.querySelector('strong').textContent = photo.alt;
    dialog.querySelector('code').textContent = 'SHA-256  ' + button.dataset.hash;
    dialog.showModal();
  };
}
photo.onclick = () => photo.classList.toggle('full');
dialog.querySelector('button').onclick = () => dialog.close();
dialog.onclick = event => { if (event.target === dialog) dialog.close(); };
"""
