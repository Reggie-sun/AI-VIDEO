"""Offline view comparison. Display upstream results without making selection decisions."""

from base64 import b64decode, b64encode
from hashlib import sha256
from html import escape

from ai_video.production.preview_approval import measure_display_image


# Each projection highlights one plane of the same subject-relative wireframe.
_FACES = {
    "front": ("正面", "4,10 18,18 18,34 4,26"),
    "rear": ("背面", "18,2 32,10 32,26 18,18"),
    "left": ("左侧面", "18,18 32,10 32,26 18,34"),
    "right": ("右侧面", "4,10 18,2 18,18 4,26"),
    "top": ("顶面", "18,2 32,10 18,18 4,10"),
    "bottom": ("底面", "4,26 18,18 32,26 18,34"),
}
_SOURCES = {"vision": "图像识别", "blender": "Blender 几何投影"}
_PREFIX = "data:image/png;base64,"


def _faces(values):
    if not isinstance(values, (tuple, list)) or any(face not in _FACES for face in values):
        raise ValueError("expected subject-relative faces")
    return tuple(dict.fromkeys(values))


def _image(src, index, alt):
    # No paths, network URLs, active formats or arbitrary data MIME types.
    if not isinstance(src, str) or not src.startswith(_PREFIX):
        raise ValueError("expected an embedded PNG")
    raw = b64decode(src[len(_PREFIX):], validate=True)
    _, (width, height) = measure_display_image(raw, index, mime_type="image/png")
    url = _PREFIX + b64encode(raw).decode("ascii")
    return (
        f'<img src="{url}" width="{width}" height="{height}" alt="{alt}">',
        f"{width} × {height}",
    )


def _card(item, index):
    source = _SOURCES.get(item["source"])
    confidence, selected = item["confidence"], item["selected"]
    if not source or type(selected) is not bool:
        raise ValueError("expected a known source and boolean selection")
    if type(confidence) not in (int, float) or not 0 <= confidence <= 1:
        raise ValueError("expected confidence in [0, 1]")
    label = escape(item["label"])
    faces = "、".join(_FACES[f][0] for f in _faces(item["faces"])) or "未识别到可见面"
    image, size = _image(item["src"], index, f"{label} · {faces}")
    notes = "".join(f"<li>{escape(note)}</li>" for note in item["details"])
    details = f"<details><summary>查看细节</summary><ul>{notes}</ul></details>" if notes else ""
    state = '<strong class="chosen">✓ 已选用</strong>' if selected else "<strong>未选用</strong>"
    return f"""<figure class="{'selected' if selected else 'candidate'}">
<div class="bar"><small>{index:02d}</small><h4>{label}</h4>{state}</div>
<button class="picture" type="button" aria-label="放大查看 {label}">{image}</button>
<figcaption><div class="meta"><span>{source}</span><span>置信度 {confidence}</span>
<small>{size}</small></div><p>可见面　<b>{faces}</b></p>{details}</figcaption></figure>"""


def _plane(face, required, gaps):
    label, polygon = _FACES[face]
    if face in gaps:
        style, state = "gap", "需补图"
    elif face in required:
        style, state = "covered", "已覆盖"
    else:
        style, state = "other", "未要求"
    return f"""<li class="{style}">
<svg aria-hidden="true" viewBox="0 0 36 36" fill="none" stroke="currentColor" stroke-width="1.5">
<path d="M18 2 32 10V26L18 34 4 26V10Z M4 10 18 18 32 10 M18 18V34" opacity=".65"/>
<polygon points="{polygon}" fill="currentColor" fill-opacity=".52"/></svg>
<div><b>{label}</b><span>{state}</span></div></li>"""


def _case(case, index):
    required, gaps = _faces(case["required_faces"]), _faces(case["gaps"])
    if not set(gaps).issubset(required):
        raise ValueError("gaps must refer to required faces")
    planes = "".join(_plane(face, required, gaps) for face in _FACES)
    if gaps:
        missing = "、".join(_FACES[f][0] for f in gaps)
        status = f'<strong class="gap">需补图　{missing}</strong>'
    else:
        status = "本次未列出缺口" if required else "未指定所需视角"
    images = case["images"]
    cards = "".join(_card(item, i) for i, item in enumerate(images, 1))
    if not cards:
        cards = '<p class="empty">暂无参考图</p>'
    selected = sum(item["selected"] for item in images)
    return f"""<section id="case-{index}" aria-labelledby="name-{index}">
<div class="heading"><h2 id="name-{index}">{escape(case["name"])}</h2><div>{status}</div></div>
<p class="summary">{escape(case["summary"])}</p>
<ul class="planes" aria-label="所需视角与缺口，左右以主体自身为准">{planes}</ul>
<div class="heading"><h3>参考图对照</h3><span>已选用 <b>{selected}</b> / {len(images)} 张</span></div>
<div class="gallery">{cards}</div></section>"""


def _policy_hash(text):
    return "'sha256-" + b64encode(sha256(text.encode()).digest()).decode("ascii") + "'"


def render_board(data: dict) -> str:
    """Render embedded stills and per-case coverage into a read-only HTML document."""
    title, cases = escape(data["title"]), data["cases"]
    nav = ""
    if len(cases) > 1:
        links = "".join(
            f'<a href="#case-{i}"><small>{i:02d}</small>{escape(case["name"])}</a>'
            for i, case in enumerate(cases, 1)
        )
        nav = f'<nav aria-label="切换案例">{links}</nav>'
    sections = "".join(_case(case, i) for i, case in enumerate(cases, 1))
    if not sections:
        sections = '<p class="empty">暂无案例</p>'
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:;
style-src {_policy_hash(_CSS)}; script-src {_policy_hash(_JS)}; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>{_CSS}</style></head>
<body><header><div class="mark" aria-hidden="true"></div><h1>{title}</h1><span>离线报告 · 只读</span></header>
{nav}<main>{sections}</main>
<footer><b>核对范围</b>　左右以主体自身为准。视角覆盖与补图需求沿用本次分析结果，未选用的图片仅供对照。
图像识别可能误判，Blender 投影只说明几何朝向。置信度按来源展示，不能证明细节清晰、无遮挡或成片已通过验收。</footer>
<dialog aria-labelledby="caption"><div class="toolbar">
<strong id="caption" aria-live="polite"></strong>
<button id="close" autofocus>关闭 ×</button></div>
<div class="viewer"><img alt=""></div>
<div class="controls"><button id="prev">← 上一张</button>
<button id="scale">原始尺寸</button><button id="next">下一张 →</button></div></dialog>
<script>{_JS}</script></body></html>"""


_JS = """
const links = Array.from(document.querySelectorAll('nav a'));
function switchCase() {
  const active = links.find(link => link.hash === location.hash) || links[0];
  for (const link of links) {
    link.setAttribute('aria-current', String(link === active));
    document.getElementById(link.hash.slice(1)).hidden = link !== active;
  }
}
switchCase();
window.addEventListener('hashchange', switchCase);

const dialog = document.querySelector('dialog');
const viewer = dialog.querySelector('.viewer');
const image = viewer.querySelector('img');
const scale = document.getElementById('scale');
const previous = document.getElementById('prev');
const next = document.getElementById('next');
let pictures = [], position = 0;
function resize(original) {
  viewer.classList.toggle('original', original);
  scale.textContent = original ? '适应窗口' : '原始尺寸';
  viewer.scrollTo(0, 0);
}
function show(index) {
  position = (index + pictures.length) % pictures.length;
  const item = pictures[position];
  image.src = item.src;
  image.alt = item.alt;
  document.getElementById('caption').textContent =
    (position + 1) + ' / ' + pictures.length + '　' + item.alt;
  previous.hidden = next.hidden = pictures.length === 1;
  resize(false);
}
for (const group of document.querySelectorAll('.gallery')) {
  const thumbs = group.querySelectorAll('.picture img');
  thumbs.forEach((thumb, index) => {
    thumb.parentElement.addEventListener('click', () => {
      pictures = thumbs;
      show(index);
      dialog.showModal();
    });
  });
}
scale.addEventListener('click', () => resize(!viewer.classList.contains('original')));
document.getElementById('close').addEventListener('click', () => dialog.close());
previous.addEventListener('click', () => show(position - 1));
next.addEventListener('click', () => show(position + 1));
dialog.addEventListener('keydown', event => {
  if (event.key === 'ArrowLeft') show(position - 1);
  if (event.key === 'ArrowRight') show(position + 1);
});
"""


_CSS = """
:root{color-scheme:dark;--ink:#f3f4f5;--dim:#a9b3c1;--edge:#303742;--panel:#191f28;
--mint:#79e2c2;--amber:#ffc070;--base:#10141a}
*{box-sizing:border-box}
body{max-width:1460px;margin:auto;padding:0 clamp(16px,4vw,60px);background:var(--base);
color:var(--ink);font:15px/1.55 system-ui,"PingFang SC","Microsoft YaHei",sans-serif;
font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
h1,h2,h3,h4,p,figure,ul{margin:0}
h1,h2,h3,h4{line-height:1.35;font-weight:600}
h1{font-size:clamp(19px,2vw,25px)}h2{font-size:clamp(24px,2.6vw,34px)}
h3{font-size:19px}h4{font-size:15px}
header,.bar,.heading,.toolbar,.controls,.meta,nav,nav a,.planes li{display:flex;align-items:center}
header{gap:16px;padding:26px 0;border-bottom:1px solid var(--edge)}
.mark{width:25px;height:25px;flex:none;background:var(--mint);transform:skew(-14deg);
clip-path:polygon(0 0,24% 0,24% 100%,38% 100%,38% 0,62% 0,62% 100%,76% 100%,76% 0,100% 0,
100% 100%,0 100%)}
header span,.bar strong,.meta small,#close{margin-left:auto;flex:none}
header span,footer,.heading>span,small,.meta,.planes span,.bar strong,figcaption p{font-size:13px;color:var(--dim)}
small{font:13px ui-monospace,monospace}
nav{gap:8px 22px;flex-wrap:wrap;border-bottom:1px solid var(--edge)}
nav a{gap:10px;padding:15px 3px;color:var(--dim);border-bottom:2px solid transparent;text-decoration:none}
nav a[aria-current=true]{border-color:var(--mint)}
nav a:hover,nav a[aria-current=true],nav a[aria-current=true] small,.covered,.bar .chosen{color:var(--mint)}
section{padding-top:28px}
.heading{justify-content:space-between;gap:10px;flex-wrap:wrap}
.heading>div,.summary,.empty{color:var(--dim)}
.heading b,figcaption b,footer b,.planes b{color:var(--ink)}
.summary{margin-top:8px;white-space:pre-line}
.planes,.gallery{display:grid;gap:14px}
.planes{grid-template-columns:repeat(6,1fr);padding:0;gap:2px;border-radius:10px;overflow:hidden;margin:22px 0 30px}
.planes li{justify-content:center;gap:12px;background:var(--panel);padding:14px 6px}
.planes svg{width:36px;flex:none}
.planes span{display:block;color:inherit}
.planes .gap{background:#32281f}
.gap{color:var(--amber)}
.other,.other b{color:#97a3b2}
.gallery{grid-template-columns:repeat(auto-fit,minmax(min(310px,100%),1fr));margin-top:14px;align-items:start}
figure{min-width:0;overflow:hidden;border-radius:10px;border:1px solid var(--edge);background:var(--panel)}
figure:only-child{max-width:740px}
figure.selected{border-color:#478373}
.bar{gap:12px;padding:14px}
.bar strong{font-weight:500}
button{font:inherit;color:inherit;background:none;border:0;cursor:pointer}
:focus-visible{outline:2px solid var(--amber);outline-offset:3px}
.picture{display:block;width:100%;aspect-ratio:16/10;position:relative;background:#0c0c0c;cursor:zoom-in;padding:0}
.picture img{position:absolute;inset:0;object-fit:contain;width:100%;height:100%}
.picture:focus-visible{outline-offset:-3px}
.picture:is(:hover,:focus-visible)::after{content:"查看大图";position:absolute;bottom:10px;right:10px;
font-size:13px;padding:4px 9px;background:#080b10dd;border-radius:4px}
figcaption{padding:12px 14px 14px}
.meta{flex-wrap:wrap;gap:5px 14px}
.meta span:first-child{color:#c0d4f6}
figcaption p{margin-top:6px}
figcaption b{font-size:14px;font-weight:500}
details{margin-top:12px;padding-top:9px;border-top:1px solid var(--edge);font-size:14px;color:#c4cbd4}
details ul{padding:8px 0 0 20px}
summary{cursor:pointer;user-select:none}
summary:hover{color:var(--ink)}
.empty{padding:54px 12px;background:var(--panel);text-align:center}
footer{border-top:1px solid var(--edge);margin:30px 0;padding-top:18px;line-height:1.9}
dialog{width:95vw;height:94dvh;max-width:95vw;max-height:94dvh;padding:0;overflow:hidden;
background:#0c0c0c;color:inherit;border:1px solid var(--edge);border-radius:12px}
dialog[open]{display:grid;grid-template-rows:auto minmax(0,1fr) auto;grid-template-columns:minmax(0,1fr)}
dialog::backdrop{background:#050608e8}
body:has(dialog[open]){overflow:hidden}
.toolbar,.controls{gap:10px;padding:10px 14px;background:var(--panel)}
.toolbar strong{max-height:22dvh;overflow:auto;font-size:15px}
.controls{justify-content:center}
dialog button{padding:8px 15px;border:1px solid #434e5c;border-radius:7px;font-size:14px}
dialog button:hover{border-color:var(--mint);color:var(--mint)}
.viewer{overflow:auto}
.viewer img{display:block;object-fit:contain;width:100%;height:100%}
.original img{width:auto;height:auto;margin:auto}
@media(max-width:960px){
.planes{grid-template-columns:repeat(3,1fr)}
}
@media(max-width:600px){
header{gap:10px;padding:18px 0;flex-wrap:wrap}
header span{margin:0}
nav{gap:0 12px}nav a{font-size:14px;padding-block:11px}
.planes li{gap:6px;padding:10px 3px}
.planes svg{width:26px}
.planes b{font-size:14px}
.toolbar,.controls{padding:8px;gap:6px}
dialog button{padding:8px}
}
@media(max-width:360px){.planes{grid-template-columns:repeat(2,1fr)}}
@media print{
nav,dialog[open]{display:none}
section[hidden]{display:block}
figure,.planes{break-inside:avoid}
section+section{break-before:page}
body,body:has(dialog[open]){overflow:visible;print-color-adjust:exact}
}
"""
