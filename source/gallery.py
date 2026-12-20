"""Build the SketchTree 12.5 layered drawing workspace and gallery."""
import json
from pathlib import Path
from urllib.parse import quote


def build(root=None):
    """Regenerate index.html in the project directory. No web server is needed."""
    root = Path(root or Path(__file__).resolve().parent).resolve()
    items = json.loads((root / "results-v12.5" / "manifest.json").read_text(encoding="utf-8-sig"))["items"]
    if not items:
        raise ValueError("The gallery needs at least one manifest item.")

    def url(value, fragment=False):
        path = str(value).replace(chr(92), "/")
        if path.startswith("/") or ".." in path.split("/") or ":" in path:
            raise ValueError("Use a relative path inside the project folder.")
        path, sep, suffix = path.partition("#") if fragment else (path, "", "")
        return quote(path, safe="/") + sep + quote(suffix, safe="=&-")

    records = []
    for row in items:
        rec = dict(id=row["id"],variants={},**{key:url(row[key]) for key in ("input","render","depth","light")})
        for budget in ("100", "500", "1000", "unlimited"):
            draw = row["variants"][budget]
            paths = {k: url(draw[k], k == "replay") for k in ("preview", "svg", "replay", "motion")}
            strokes = int(draw["strokes"])
            if strokes < 1 or (budget != "unlimited" and strokes > int(budget)):
                raise ValueError(f"{row['input']} exceeded its stroke budget {budget}")
            rec["variants"][budget] = dict(**paths, strokes=strokes, clusters=int(draw["clusters"]), erasures=int(draw.get("erasures", 0)))
        fx, fy, zoom = map(float, row.get("focus") or [.5, .69, 2.7])
        if not (0 <= fx <= 1 and 0 <= fy <= 1 and 1 < zoom <= 8):
            raise ValueError(f"Invalid trunk focus for {rec['input']}")
        rec.update(name=str(row["input"]).replace(chr(92), "/").split("/")[-1],
                   w=int(row["width"]), h=int(row["height"]),
                   
                   focus=[fx,fy,zoom])
        # Project the selected fork back to the source photo, respecting any sky
        # and ground left outside its fitted model. Both panes share one zoom.
        rec["inputFocus"] = row.get("inputFocus") or rec["focus"]
        if "inputFocus" not in row:
            stem = Path(rec["name"]).stem
            for folder in ("results-v10", "results-v9"):
                spec = root / folder / stem / "spec.json"
                if spec.is_file():
                    p = json.loads(spec.read_bytes()).get("projector")
                    if p and p.get("s", 0) > 0:
                        u = (p["cx"] + (fx - .5) * 6 / p["s"]) / rec["w"]
                        v = (p["cy"] + (fy - .5) * 6.6 / p["s"]) / rec["h"]
                        rec["inputFocus"] = [min(1,max(0,u)),min(1,max(0,v)),zoom]
                        break
        records.append(rec)
    base = next((i for i, r in enumerate(records) if r["name"].lower() == "tree.jpg"), None)
    refs = [] if base is None else [
        dict(label="Native Codex", name="Native Codex", strokes=16663,
             preview="references/Tree-01/preview.png", svg="references/Tree-01/Tree.svg",
             replay="results-v12.5/tree/native.html"),
    ]
    payload = json.dumps(dict(items=records, base=base, refs=refs), ensure_ascii=True,
                         separators=(",", ":")).replace("<", r"\u003c")
    dest = root / "index.html"
    parts = root / "pipeline" / "layers"
    content = PAGE
    for key, name in (("HOME_STYLE","home.css"),("HOME_HTML","home.html"),
                      ("RIBBON_JS","ribbons.js"),("HOME_JS","home.js")):
        content = content.replace(key,(parts / name).read_text(encoding="utf8"))
    dest.write_text(content.replace("DATA_HERE",payload), encoding="utf-8")
    return dest


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SketchTree 12.5 · Gallery</title>
<style>
:root{color-scheme:light;--ink:#10392f;--deep:#164d3c;--paper:#f7f8f4;--muted:#506960;--edge:#d8e1d9;--accent:#a64621}
*{box-sizing:border-box}
body{background:var(--paper);color:var(--ink);font:15px/1.55 "Microsoft YaHei","PingFang SC",Arial,sans-serif;margin:0;font-variant-numeric:tabular-nums}
button,a{font:inherit;color:inherit;cursor:pointer;text-decoration:none;touch-action:manipulation}
button{background:none;border:none;padding:0}
button:focus-visible,a:focus-visible,.pane:focus-visible{outline:3px solid #c85828;outline-offset:3px}
button:disabled{opacity:.4;cursor:default}
button:hover:not(:disabled),a:hover{color:var(--accent)}
[hidden]{display:none!important}
body:has(dialog[open]){overflow:hidden}
.wrap{width:min(95%,1550px);margin:auto}
header{background:white;border-bottom:1px solid var(--edge)}
.bar,.row,.actions,.controls,.meta,.tools,nav{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.bar,.row,.controls{justify-content:space-between}
.bar{min-height:76px}
.word{font:bold 31px/1 Georgia,serif;letter-spacing:-1.6px;color:#164d3c}
.brand{display:flex;align-items:center;gap:16px}
.brand small{color:var(--muted);font-size:14px;letter-spacing:.14em;border-left:1px solid #b5c9bb;padding-left:16px}
nav{gap:28px}
nav a{font-weight:600;border-bottom:3px solid transparent;padding:24px 3px 22px;color:#587369}
nav a[aria-current=page]{border-color:var(--deep);color:var(--ink)}
.intro{margin:21px 0 18px;gap:6px 18px}
h1,h2,p{margin:0}
h1{font-size:23px;letter-spacing:.02em}
.intro p,footer,.sub,.help{color:var(--muted);font-size:14px}
.intro h1 span{font:500 15px/1.4 Arial,sans-serif;vertical-align:middle;padding-left:10px;color:var(--muted)}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px}
.tile{display:flex;flex-direction:column;overflow:hidden;background:white;border:1px solid var(--edge);border-radius:10px}
.open{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));width:100%;gap:10px;padding:12px;cursor:zoom-in;position:relative;flex:1}
.open:focus-visible{outline-offset:-3px}
.open:after{content:"Zoom in";position:absolute;right:12px;bottom:12px;color:white;background:#153b31ed;font-size:13px;line-height:1;padding:9px 12px;border-radius:6px;opacity:0}
.open:hover:after,.open:focus-visible:after{opacity:1}
.open img{width:100%;height:100%;aspect-ratio:1/1.12;object-fit:contain;min-width:0;display:block}
.caption{border-top:1px solid #e5ebe4;padding:12px 14px;gap:8px;flex:1 0 auto;align-content:center}
.meta{gap:9px;min-width:0;flex:1 0 auto}
.meta .count{font-size:13px;color:var(--muted)}
.name{font:600 16px/1.5 Arial,"Microsoft YaHei",sans-serif;letter-spacing:.005em;overflow-wrap:anywhere}
.actions{gap:14px}
.actions a{display:inline-flex;gap:4px;align-items:center;font-size:14px;font-weight:600;color:var(--deep);min-height:32px}
.actions a:hover{color:var(--accent);text-decoration:underline;text-underline-offset:4px}
.actions svg{width:15px;height:15px}
.primary,.smallbtn{display:inline-flex;align-items:center;justify-content:center;border:1px solid #c8d6ce;border-radius:6px;min-height:36px;padding:6px 12px;font-size:14px;background:white;white-space:nowrap}
.primary{background:var(--deep);color:white;border-color:var(--deep)}
.primary:hover:not(:disabled){color:white;background:#0a3529}
.smallbtn[aria-pressed=true]{background:var(--deep);color:white;border-color:var(--deep)}
footer{padding:22px 0 30px}
.compare-wrap{max-width:1370px;margin:auto;padding-bottom:24px}
.duo{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}
.duo figure{margin:0;background:white;border:1px solid var(--edge);border-radius:10px;overflow:hidden}
.duo figure button{display:block;width:100%;height:auto;cursor:zoom-in}
.duo img{display:block;width:100%;object-fit:contain;height:clamp(330px,calc(100dvh - 260px),790px);padding:17px}
.duo figcaption{border-top:1px solid var(--edge);padding:14px 22px;gap:10px}
.duo .name{font:600 19px/1.4 Arial,"Microsoft YaHei",sans-serif}
.duo .actions{gap:18px}
.duo .meta{gap:14px}
.duo .count{font-size:14px}
.comparison-bar{gap:10px;display:flex;align-items:center;flex-wrap:wrap}
@media(min-width:1900px){.wrap{width:96%;max-width:2500px}.grid{grid-template-columns:repeat(5,minmax(0,1fr));gap:14px}.caption{padding:10px 14px}.intro{margin:18px 0}.open{padding:10px;gap:6px}.actions{gap:10px}.open img{aspect-ratio:1/1.13}}
dialog{width:min(98%,1680px);max-width:none;padding:0;border:none;border-radius:12px;color:var(--ink);box-shadow:0 22px 80px #10261d3b;max-height:96vh;max-height:96dvh;overflow:auto;overscroll-behavior:contain}
dialog::backdrop{background:rgba(9,31,23,.66)}
.top{padding:14px 20px;background:#fff;position:sticky;z-index:2;top:0}
.top h2{font-size:19px}
.top .tools{gap:7px}
#current{font-size:14px;color:var(--muted);font-weight:normal}
#stage{background:#fff;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1px;background:var(--edge);border-block:1px solid var(--edge)}
.pane{margin:0;min-width:0;overflow:hidden;background:white;position:relative}
.pane figcaption{display:flex;justify-content:center;align-items:center;min-height:37px;color:var(--muted);font-size:14px;border-top:1px solid #edf0ed}
.art{position:relative;overflow:hidden;touch-action:none;user-select:none;cursor:zoom-in;height:clamp(260px,calc(95vh - 225px),850px);height:clamp(260px,calc(95dvh - 225px),850px)}
.art img{display:block;width:100%;height:100%;object-fit:contain;transform-origin:center;pointer-events:none}
.art.panned{cursor:grab}
.art.panned:active{cursor:grabbing}
.controls{padding:12px 20px}
.controls .tools{gap:5px}
.zoom{width:46px;text-align:center;font-size:14px}
.sign{font-size:20px;padding:0 7px;min-width:36px}
#extra{padding:0 20px 16px;font-size:14px;color:var(--muted)}
#extra p{margin-top:3px;overflow-wrap:anywhere}
.help{font-size:13px}
@media(max-width:1240px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.wrap{width:94%}.duo figcaption{font-size:14px}}
@media(max-width:880px){.grid{gap:12px}.caption{padding:9px 11px}.meta{gap:5px}.caption .actions{gap:8px}.name{font-size:15px}.open{padding:9px;gap:6px}.help{display:none}.duo{gap:8px}.duo img{padding:7px}.duo figcaption{padding:10px 12px}.duo .actions{gap:12px}.duo img{height:min(57vw,68dvh)}.comparison-bar .sub{margin-left:0}}
@media(max-width:690px){
.wrap{width:93%}.word{font-size:28px}.brand small{display:none}nav{gap:14px}nav a{font-size:14px;padding:19px 0 16px}.bar{min-height:56px}.intro{margin:15px 0 13px}.intro p,.sub{font-size:13px}h1{font-size:21px}
.grid{grid-template-columns:1fr}.caption{padding:8px 12px}.meta{gap:10px}.actions a{min-height:36px}.duo{gap:5px}.duo figcaption{padding:8px 10px;gap:1px}.duo .meta{display:grid;gap:1px}.duo .name{font-size:15px}.duo .count{font-size:12px}.duo .actions a{font-size:13px}.duo img{padding:4px;height:55vw}.comparison-bar{gap:12px;margin-top:14px}
.top,.controls{padding:10px 12px;gap:9px}.top .tools{gap:5px}.top h2{font-size:16px}
.comparison-bar{margin-top:0;gap:6px}
.controls .actions>strong{font-size:12px}
.smallbtn,.primary{padding:6px 9px;min-height:35px;font-size:13px}
.sign{font-size:19px}
#extra{padding:0 12px 14px;font-size:13px}
.art{height:min(49vh,77vw)}
.pane figcaption{font-size:12px;text-align:center;min-height:36px}
.controls .actions{gap:10px}
}
@media(max-width:380px){nav{gap:9px}.bar{gap:6px}.word{font-size:24px}.caption .meta{gap:6px}.name{font-size:14px}.actions a{font-size:13px}.actions svg{width:13px}.caption{padding-inline:8px}}
@media print{header,.actions,footer,.comparison-bar,.open:after{display:none}.tile,.duo figure{break-inside:avoid}.grid{grid-template-columns:1fr 1fr}.wrap{width:100%}body{background:white}}
.sampleTools,.limits{display:flex;align-items:center}
.sampleTools{border:1px solid #c7d6ce;background:white;border-radius:6px;margin-top:5px;overflow:hidden}
.sampleTools>*{min-height:34px}
.sampleTools button{font:normal 24px/1 Arial;width:34px}
.sampleTools button:hover{background:#eef4ef}
.sampleTools select{width:144px;text-align:center;border:0;border-inline:1px solid var(--edge);background:white;color:var(--ink);font:500 15px/1.2 Arial,sans-serif;padding:0 8px;cursor:pointer}
.limits{gap:3px;border:1px solid var(--edge);padding:3px;border-radius:8px;background:white;width:fit-content;flex-wrap:wrap}
.limits button{border-radius:5px;font:500 14px/1.5 "Microsoft YaHei",Arial,sans-serif;padding:5px 12px}
.limits button[aria-pressed=true]{background:var(--deep);color:white}
.limits button:not([aria-pressed=true]):hover{background:#f2f5f1}
.limitRow,.compareLimits{margin-bottom:16px}
.limitRow{align-items:center}
.compare-wrap .duo img{height:clamp(300px,calc(100dvh - 298px),765px)}
#stage.single{grid-template-columns:minmax(0,1fr)}
#stage.multi{grid-template-columns:repeat(4,minmax(0,1fr))}
#stage.multi .art{height:clamp(255px,35vw,610px)}
#stage.multi .pane figcaption{font-weight:600;color:var(--deep)}
#detail:has(.single){max-width:1120px}
#detail .limits{margin:0}
#detail #links .actions{gap:7px}
#detail .top{row-gap:8px}
#detail #links:empty{display:none}
/* The gallery is the landing page. Stroke comparisons open in the same viewer. */
body{font-family:"Segoe UI",Arial,sans-serif}
#gallery,.compare-wrap{padding-bottom:20px}
.galleryBar,.filterBlock{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.galleryBar{justify-content:space-between;margin:23px 0 20px}
.titleBlock h1{display:flex;align-items:center;gap:13px;letter-spacing:-.025em;font-size:26px;line-height:1.3}
.titleBlock p{margin:5px 0 0;font-size:14px;color:var(--muted)}
#summary{color:var(--green);background:#e6eee8;border-radius:6px;padding:4px 8px;font-size:13px;line-height:1.3;font-weight:600;letter-spacing:0}
.filterBlock{gap:11px}
.filterBlock>span{font-size:14px;color:var(--muted);font-weight:600}
.limits button{font-family:inherit;font-weight:600}
.filterBlock .limits{border-radius:9px;flex-wrap:nowrap}
.filterBlock .limits button{padding:6px 16px;font-size:14px;border-radius:6px;white-space:nowrap}
.limits button[aria-pressed=true]{background:var(--green)}
.caption{border-color:#e0e9e2;padding:12px 15px;flex-wrap:nowrap;gap:5px}
.caption .meta{display:grid;gap:1px;line-height:1.3;flex:1;min-width:90px}
.caption .actions{gap:13px;justify-content:flex-end}
.caption .actions a,.compareCounts{font:600 13px/1.3 "Segoe UI",Arial,sans-serif;white-space:nowrap}
.compareCounts{border:1px solid var(--edge);border-radius:6px;background:#f6f9f5;color:var(--deep);padding:6px 9px}
.compareCounts:hover{background:#e4f1ea;color:var(--green)}
.name,.duo .name{font-family:"Segoe UI",Arial,sans-serif}
.caption .name{font-size:15px}
.caption .count{font-size:12px}
.tile{border-radius:12px}
.open{padding:14px 12px;gap:10px}
.open:focus-visible:after{opacity:1}
#gallery footer{text-align:center}
#stage figcaption{padding-inline:6px;text-align:center}
@media (max-width:1290px){
 .caption{padding-inline:10px}.caption .actions{gap:8px}.compareCounts{padding:6px 8px}
}
@media (max-width:1080px){
 #stage.multi{grid-template-columns:repeat(2,minmax(0,1fr))}
 #stage.multi .art{height:min(42vw,34dvh)}
 .filterBlock .limits button{padding-inline:12px}
}
@media (max-width:950px){
 .galleryBar{gap:14px;margin:17px 0}.galleryBar .filterBlock{width:100%;justify-content:space-between}
 .titleBlock h1{font-size:23px}.compare-wrap .duo img{height:min(57vw,68dvh)}
 .controls{gap:9px}#detail .top{padding:10px 14px}
}
@media (max-width:780px){
 .caption .actions{gap:7px}.caption .name{font-size:14px}.caption .actions a,.compareCounts{font-size:12px}
 .caption .actions svg{width:12px}.caption .actions a{gap:2px}
 .caption .count{font-size:11px}
 #detail .top .limits{order:3}
}
@media (max-width:690px){
 .galleryBar{margin:15px 0 13px;gap:12px}.titleBlock p{font-size:13px}
 .filterBlock{gap:7px}.filterBlock>span{font-size:13px}
 .filterBlock .limits button{padding:6px 10px;font-size:13px}
 .caption{padding:10px 13px}.caption .actions{gap:12px}.caption .name{font-size:16px}
 .caption .count{font-size:13px}.caption .actions a,.compareCounts{font-size:13px}
 .open{padding:12px}.comparison-bar{gap:6px}
 .comparison-bar .smallbtn,.comparison-bar .primary{font-size:12px;padding:6px 8px}
 .compare-wrap .intro{gap:12px}.compare-wrap .intro h1{font-size:19px}
 .compare-wrap .intro h1 span{font-size:13px}.compare-wrap .comparison-bar{margin-top:0}
 #detail .top .tools{gap:4px}#detail .top h2{font-size:16px}
 #stage .pane figcaption{font-size:11px;min-height:36px;line-height:1.3}
 #stage.single .art{height:min(100vw,58dvh)}
 #stage.multi .art{height:min(48vw,32dvh)}
 #detail .top .limits button{padding:5px 10px}
 .limits{flex-wrap:nowrap}
 #detail #links{gap:6px;flex-wrap:wrap}
 .controls .tools{gap:5px}#links .actions{gap:5px}
}
@media(max-width:390px){
 .filterBlock .limits button{padding:5px 7px;font-size:12px}
 .filterBlock{gap:5px}.filterBlock>span{font-size:12px}
 .caption{padding:9px}.caption .actions{gap:8px}.caption .actions a,.compareCounts{font-size:12px}
 .caption .count{font-size:11px}.caption .name{font-size:14px}
 .caption .actions a svg{display:none}.caption .meta{min-width:80px}
 .compareCounts{padding:6px 7px}
 .comparison-bar .smallbtn,.comparison-bar .primary{padding-inline:6px;font-size:11px}
 #detail .top .limits button{padding:5px 7px;font-size:13px}
}


HOME_STYLE
</style>
</head>
<body>
<header><div class="wrap bar"><div class="brand"><a class="word" href="#gallery">SketchTree</a><span class="series">V12.5</span></div>
<nav aria-label="Main navigation"><a href="#gallery" id="allTab">Gallery</a><a href="#order" id="orderTab">Drawing</a><a href="#compare" id="compareTab">Methods</a></nav></div></header>
<main class="wrap">

HOME_HTML
<section id="gallery" aria-labelledby="galleryTitle">
 <div class="galleryBar">
  <div class="titleBlock">
   <h1 id="galleryTitle">Tree gallery<span id="summary"></span></h1>
   <p>Open a photo and sketch to zoom in, or compare all four stroke counts.</p>
  </div>
  <div class="filterBlock"><span>Strokes</span><div class="limits" id="galleryCaps" role="group" aria-label="Gallery stroke count"></div></div>
 </div>
 <div class="grid" id="grid"></div>
 <footer>Open the SVG for the finished drawing or choose Replay to follow the strokes on the 3D model.</footer>
</section>
<section id="compare" hidden class="compare-wrap">
<div class="intro row"><h1>Method comparison<span>tree.jpg</span></h1>
<div class="comparison-bar"><button class="smallbtn" type="button" id="pair">Photo &amp; sketch</button><button type="button" class="smallbtn" id="enlarge">Zoom together</button><button type="button" class="primary" id="trunk">Trunk detail</button></div></div>
<div class="filterBlock compareLimits"><span>SketchTree strokes</span><div class="limits" id="methodCaps" role="group" aria-label="SketchTree stroke count"></div></div>
<div class="duo" id="versions"></div>
</section>
</main>
<dialog id="detail" aria-labelledby="title">
<div class="row top"><div class="tools"><h2 id="title"></h2><span id="current"></span></div><div class="limits" role="group" aria-label="Stroke count" id="detailCaps"></div><div class="tools"><button id="prev" class="smallbtn" title="Previous tree (left arrow)">Previous</button><button id="next" class="smallbtn" title="Next tree (right arrow)">Next</button><button id="close" class="primary" title="Close (Esc)" autofocus>Close</button></div></div>
<div id="stage"></div>
<div class="controls"><div class="tools"><button id="minus" class="smallbtn sign" aria-label="Zoom out">−</button><output id="percent" class="zoom">100%</output><button id="plus" class="smallbtn sign" aria-label="Zoom in">+</button><button id="fit" class="smallbtn">Reset</button><button id="focusTrunk" class="smallbtn" aria-pressed="false" title="Zoom to the trunk and branch junctions (T)">Trunk detail</button></div><p class="help">Scroll to zoom. Drag to pan. Press 0 to reset.</p><div class="actions" id="links"></div></div>
<div id="extra"></div>
</dialog>
<script>
'use strict';
const {items,base,refs}=DATA_HERE;
const $=id=>document.getElementById(id);
const fmt=n=>n.toLocaleString('en-US');
const node=(tag,cls,text)=>{const q=document.createElement(tag);if(cls)q.className=cls;if(text!=null)q.textContent=text;return q};
function photo(url,caption){const im=node('img');im.src=url;im.alt=caption;im.decoding='async';im.draggable=false;return im}
function destinations(row,out){
 out.replaceChildren();
 for(const [key,symbol,label] of [['svg','M7 17L17 7M8 7h9v9M5 5v14h14','SVG'],['replay','M6 4L20 12L6 20Z','Replay']]){
   const a=node('a');a.href=row[key];a.target='_blank';a.rel='noopener';a.title=row.name+' · '+label;
   const icon=document.createElementNS('http://www.w3.org/2000/svg','svg');icon.setAttribute('viewBox','0 0 24 24');icon.setAttribute('aria-hidden','true');
   const path=document.createElementNS(icon.namespaceURI,'path');path.setAttribute('fill',key==='svg'?'none':'currentColor');path.setAttribute('stroke','currentColor');path.setAttribute('stroke-width','1.8');path.setAttribute('stroke-linejoin','round');path.setAttribute('d',symbol);icon.append(path);
   a.append(icon,document.createTextNode(label));out.append(a)
 }
}
const caps=['100','500','1000','unlimited'];
const label=k=>k==='unlimited'?'Unlimited':fmt(+k)+' strokes';
const query=new URLSearchParams(location.search);
let firstSeek=query.has('stroke')&&/^\d+$/.test(query.get('stroke'))?Number(query.get('stroke')):null;
const requested=items.findIndex(it=>it.id===query.get('tree'));
let specimen=requested>=0?requested:(base??0),selected=caps.includes(query.get('budget'))?query.get('budget'):'1000',index=0,mode='photo',scale=1,x=0,y=0,drag=null,focused=false;
function variant(i,k=selected){return {...items[i],...items[i].variants[k],budget:k}}
function methods(){return [refs[0],{...variant(base),label:'SketchTree',name:'SketchTree'}]}
function limits(el,all=false){
 el.replaceChildren();
 for(const k of all?['all',...caps]:caps){
   const b=node('button','',k==='all'?'All':k==='unlimited'?'Unlimited':fmt(+k));
   b.setAttribute('aria-label',k==='all'?'All stroke counts':label(k));
   b.type='button';b.dataset.limit=k;b.setAttribute('aria-pressed',all&&mode==='multi'?k==='all':k===selected);
   b.onclick=()=>{
     if(k!=='all')selected=k;
     if(el.id==='detailCaps'){
       const nextMode=k==='all'?'multi':mode==='multi'?'single':mode;
       openItem(index,nextMode,focused,true);
       el.querySelector('[data-limit="'+k+'"]').focus({preventScroll:true})
     }else{
       renderSelection();
       el.querySelector('[data-limit="'+k+'"]').focus({preventScroll:true})
     }
   };
   el.append(b)
 }
}
function renderSelection(){
 if(!$('gallery').hidden){
  const grid=$('grid');
  if(grid.children.length===items.length){
   for(const b of $('galleryCaps').children)b.setAttribute('aria-pressed',b.dataset.limit===selected);
   [...grid.children].forEach((card,i)=>{
    const r=variant(i),img=card.querySelector('.open img:last-child');
    if(img.getAttribute('src')!==r.preview)img.src=r.preview;
    card.querySelector('.count').textContent=fmt(r.strokes)+' strokes';
    const [svg,replay]=card.querySelectorAll('.actions a');
    svg.href=r.svg;replay.href=r.replay;
   });
   return;
  }
  limits($('galleryCaps'));
  items.forEach((_,i)=>{
   const r=variant(i),card=node('article','tile'),op=node('button','open'),cap=node('div','caption row'),meta=node('div','meta'),links=node('div','actions');
   op.type='button';op.setAttribute('aria-label','Zoom in on the photo and sketch of '+r.name);
   op.append(photo(r.input,r.name+' photo'),photo(r.preview,r.name+' sketch'));
   op.onclick=()=>openItem(i,'photo');
   meta.append(node('h2','name',r.name),node('span','count',fmt(r.strokes)+' strokes'));
   destinations(r,links);
   const all=node('button','compareCounts','All counts');
   all.type='button';all.title='Compare all four stroke counts for '+r.name;
   all.setAttribute('aria-label',all.title);
   all.onclick=()=>openItem(i,'multi');
   links.prepend(all);cap.append(meta,links);card.append(op,cap);grid.append(card);
  });
 }else if(!$('compare').hidden&&base!==null){
  limits($('methodCaps'));$('versions').replaceChildren();
  methods().forEach(v=>{
   const fig=node('figure'),op=node('button'),cap=node('figcaption','row'),meta=node('div','meta'),links=node('div','actions');
   op.type='button';op.setAttribute('aria-label','Zoom both drawings · '+v.label);
   op.append(photo(v.preview,v.label));op.onclick=()=>openItem(base,'compare');
   meta.append(node('h2','name',v.label),node('span','count',fmt(v.strokes)+' strokes'));
   destinations(v,links);cap.append(meta,links);fig.append(op,cap);$('versions').append(fig);
  });
 }
}
$('summary').textContent=items.length+' trees';
$('compareTab').hidden=base===null;
RIBBON_JS
HOME_JS

function tab(){
 const show=location.hash==='#order'?'order':location.hash==='#compare'&&base!==null?'compare':'gallery';
 for(const [id,link] of [['gallery','allTab'],['order','orderTab'],['compare','compareTab']]){
   $(id).hidden=id!==show;
   if(id===show)$(link).setAttribute('aria-current','page');else $(link).removeAttribute('aria-current')
 }
 if($('detail').open)$('detail').close();
 if(show==='order')inspector.show();else{inspector.stop();renderSelection()}
 document.title='SketchTree 12.5 · '+document.querySelector('nav [aria-current]').textContent;
 window.scrollTo(0,0);
}
window.addEventListener('hashchange',tab);


function transform(){
 const limit=(scale-1)/2;
 const clamp=t=>Math.max(-limit,Math.min(limit,t));
 const qlist=document.querySelectorAll('.art');
 qlist.forEach((q,k)=>{
   const img=q.firstChild, r=items[index];
   // Raster thumbnails keep the grid light. Magnification uses the actual SVG,
   // including its masks, so bark fissures stay sharp above native PNG scale.
   if(scale>1&&img.dataset.vector){
     const src=img.dataset.vector,preview=img.src;
     delete img.dataset.vector;
     img.onerror=()=>{img.onerror=null;img.src=preview};
     img.src=src
   }
   let dx=0,dy=0;
   if(focused){
     const [u,v]=mode==='photo'&&k===0?r.inputFocus:r.focus;
     // object-fit: contain can leave margins above/below or at the sides.
     const ratio=img.naturalWidth/img.naturalHeight||1;
     const fitRatio=ratio*q.clientHeight/Math.max(q.clientWidth,1);
     dx=clamp((.5-u)*scale*Math.min(1,fitRatio));
     dy=clamp((.5-v)*scale*Math.min(1,1/fitRatio));
   }
   const tx=clamp(dx+x),ty=clamp(dy+y);
   if(k===qlist.length-1){x=tx-dx;y=ty-dy}
   img.style.transform='translate('+(tx*100)+'%,'+(ty*100)+'%) scale('+scale+')';
   q.classList.toggle('panned',scale>1)
 });
 $('focusTrunk').setAttribute('aria-pressed',String(focused));
 $('focusTrunk').textContent=focused?'Full tree':'Trunk detail';
 if(mode==='compare')$('title').textContent=focused?'Trunk comparison':'Method comparison';
 $('percent').textContent=Math.round(scale*100)+'%';$('minus').disabled=scale<=1;$('plus').disabled=scale>=8;
}
function focusTrunk(on=true){
 focused=on;x=y=0;scale=on?items[index].focus[2]:1;transform()
}
window.addEventListener('resize',()=>{if($('detail').open)transform()});
function zoom(next,u=0,v=0){
 next=Math.max(1,Math.min(next,8));
 if(next===1)return focusTrunk(false);
 x=u-(u-x)*next/scale;y=v-(v-y)*next/scale;scale=next;transform();
}
function zoomHere(e,el,next){
 const b=el.getBoundingClientRect();
 zoom(next,(e.clientX-b.left)/b.width-.5,(e.clientY-b.top)/b.height-.5);
}
function pane(f,caption,svg){
 const box=node('figure','pane'),art=node('div','art');art.append(photo(f,caption));box.append(art,node('figcaption','',caption));
 if(svg)art.firstChild.dataset.vector=svg;
 art.firstChild.onload=()=>{if(art.isConnected&&focused)transform()};
 art.onwheel=e=>{if(e.ctrlKey)return;e.preventDefault();zoomHere(e,art,scale*(e.deltaY<0?1.25:.8))};
 art.onpointerdown=e=>{if(!e.isPrimary||e.button!==0)return;drag={x:e.clientX,y:e.clientY,ox:x,oy:y,moved:false};art.setPointerCapture(e.pointerId)};
 art.onpointermove=e=>{
   if(!e.isPrimary||!drag||!art.hasPointerCapture(e.pointerId))return;
   const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
   if(Math.hypot(dx,dy)>4)drag.moved=true;
   if(scale>1&&drag.moved){x=drag.ox+dx/art.clientWidth;y=drag.oy+dy/art.clientHeight;transform()}
 };
 art.onpointerup=e=>{if(e.isPrimary&&drag){if(!drag.moved)zoomHere(e,art,scale>=4?1:scale*2);drag=null}};
 art.onpointercancel=art.onlostpointercapture=()=>{drag=null};
 return box;
}
function openItem(i,kind='photo',focus=false,preserve=false){
 index=i;mode=kind;drag=null;
 if(kind!=='compare')specimen=i;
 const r=variant(i),stage=$('stage'),dlg=$('detail'),extra=$('extra'),links=$('links');
 $('prev').hidden=$('next').hidden=mode==='compare';
 $('title').textContent=mode==='compare'?'Method comparison':r.name;
 $('current').textContent=mode==='compare'?'tree.jpg':(i+1)+' / '+items.length;
 stage.replaceChildren();extra.replaceChildren();links.replaceChildren();
 stage.className=mode;
 limits($('detailCaps'),mode==='multi'||mode==='single');
 if(mode==='compare'){
   methods().forEach(v=>{
     stage.append(pane(v.preview,v.label+' · '+fmt(v.strokes)+' strokes',v.svg));
     const actions=node('span','actions');destinations(v,actions);
     links.append(node('strong','',v.label),actions)
   });
 }else if(mode==='multi'){
   for(const k of caps){
     const v=variant(i,k);stage.append(pane(v.preview,k==='unlimited'?'Unlimited · '+fmt(v.strokes)+' strokes':label(k),v.svg))
   }
   const pair=node('button','smallbtn','Photo & sketch');
   pair.type='button';pair.onclick=()=>openItem(i,'photo',focused);links.append(pair)
 }else{
   if(mode==='photo')stage.append(pane(r.input,'Photo · '+r.w+' × '+r.h));
   stage.append(pane(r.preview,'SketchTree · '+fmt(r.strokes)+' strokes'+(r.erasures?' · '+fmt(r.erasures)+' erasures':''),r.svg));
   destinations(r,links);
   if(mode==='single'){
     const pair=node('button','smallbtn','Photo & sketch');pair.type='button';pair.onclick=()=>openItem(i,'photo',focused);links.append(pair)
   }else{
     const lab=node('button','smallbtn','Compare all counts');lab.type='button';lab.onclick=()=>openItem(i,'multi',focused);links.append(lab)
   }
 }
 if(!dlg.open)dlg.showModal();dlg.scrollTop=0;
 if(preserve)transform();else focusTrunk(focus);
}
const advance=delta=>{if(mode!=='compare')openItem((index+items.length+delta)%items.length,mode,focused)};
$('detail').addEventListener('close',()=>{if($('order').hidden)renderSelection()});
$('trunk').onclick=()=>openItem(base,'compare',true);


$('focusTrunk').onclick=()=>focusTrunk(!focused);
$('enlarge').onclick=()=>openItem(base,'compare');$('pair').onclick=()=>openItem(base,'photo');
$('close').onclick=()=>$('detail').close();$('prev').onclick=()=>advance(-1);$('next').onclick=()=>advance(1);
$('plus').onclick=()=>zoom(scale*1.5);$('minus').onclick=()=>zoom(scale/1.5);$('fit').onclick=()=>zoom(1);
$('detail').onclick=e=>{if(e.target!==$('detail'))return;const b=e.target.getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)e.target.close()};
$('detail').onkeydown=e=>{
 if(e.altKey||e.ctrlKey||e.metaKey||e.target.tagName==='SELECT')return;
 if(e.key.toLowerCase()==='t'){e.preventDefault();focusTrunk(!focused);return}
 if(e.key==='ArrowRight')advance(1);else if(e.key==='ArrowLeft')advance(-1);else if(e.key==='+'||e.key==='=')zoom(scale*1.5);else if(e.key==='-')zoom(scale/1.5);else if(e.key==='0')zoom(1);else return;e.preventDefault();
};
tab();
</script>
</body>
</html>"""


if __name__ == "__main__":
    print(build())
