"""Build the local, synchronized comparison for the 12.5 ordering experiment."""
import json
import sys
from pathlib import Path
from urllib.parse import quote


def build(root):
    root = Path(root).resolve()
    raw = (root / 'results-v12.5' / 'manifest.json').read_text(encoding='utf-8-sig')
    rows = []
    for item in json.loads(raw)['items']:
        name = item['id']
        src = str(item['input']).replace('\\', '/')
        if any(part.startswith('/') or '..' in part.split('/') or ':' in part for part in [src, name]):
            raise ValueError('Expected project-relative paths')
        rows.append(dict(id=name, file=src.split('/')[-1], src=quote(src, safe='/')))
    if not rows:
        raise ValueError('At least one tree is needed')
    output = root / 'compare-12.5.html'
    output.write_text(PAGE.replace('__TREES__', json.dumps(rows, ensure_ascii=False).replace('<', '\\u003c')), encoding='utf-8')
    return output


PAGE = r"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SketchTree · V12 vs V12.5 stroke order</title>
<style>
:root{--ink:#1c342e;--muted:#586d65;--line:#d6dfd8;--green:#086453;--paper:#f4f6f1;--lc:#a55028;--rc:#007363;--h:clamp(360px,100svh - 325px,790px);color:var(--ink);background:var(--paper);font-family:Inter,"Segoe UI",sans-serif;font-size:14px;font-variant-numeric:tabular-nums}
*{box-sizing:border-box}
body{margin:0}
a,select,button,input,label{color:inherit;font:inherit;cursor:pointer;accent-color:var(--green)}
button,select{background:none;border:0}
a{text-decoration:none}
button:hover:not(:disabled),select:hover{background:#e6efe8}
a:hover{text-decoration:underline}
button:disabled{cursor:default;opacity:.36}
:focus-visible{outline:2px solid #288c73;outline-offset:2px}
svg{display:block;flex:none}
.row{display:flex;align-items:center}
.space{justify-content:space-between}
main{margin:auto;padding:0 24px;max-width:1380px}
header{min-height:84px;gap:16px}
h1,h2,p{margin:0}
h1{font-size:18px;font-weight:550;gap:15px;white-space:nowrap}
h1 a{font-size:32px;letter-spacing:-1.3px;font-family:Georgia,serif;color:#164d3e}
h1 a:hover{text-decoration:none}
h1 span{border-left:1px solid #c1cec7;padding-left:15px}
#caps,.source,.panel,.tools{background:white;border:1px solid var(--line);border-radius:12px}
#caps{padding:4px;gap:2px}
#caps button{padding:7px 16px;white-space:nowrap;border-radius:8px;color:var(--muted);font-size:14px;font-weight:550}
#caps button[aria-pressed=true],#play,#play:hover{background:var(--green);color:white}
.source{margin-right:10px;padding:4px 9px 4px 5px;gap:4px}
#photo{padding:0;position:relative;width:35px;height:34px;display:grid;place-items:center}
#thumb{width:100%;height:100%;object-fit:contain}
#tree{font-size:14px;min-height:32px;padding:0 6px;max-width:170px;border-radius:6px}
#photo:hover:after{content:'+';color:white;background:#14483dde;border-radius:50%;position:absolute;width:100%;height:100%;font-size:24px;display:grid;place-items:center}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.panel{position:relative;min-width:0;overflow:hidden;background:white;--accent:var(--lc);--tint:#faece1}
.panel.right{--accent:var(--rc);--tint:#dff1eb}
.head{margin:0 22px;gap:12px;min-height:66px;flex-wrap:wrap;border-bottom:1px solid #edf0eb}
h2{gap:11px;font-size:21px;letter-spacing:.01em}
.badge{display:inline-block;font:700 15px/28px "Segoe UI",sans-serif;color:var(--accent);background:var(--tint);border-radius:6px;padding:0 10px}
.head p{color:var(--muted);font-size:13px}
.foot{padding:0 22px;height:48px;gap:14px;border-top:1px solid #edf0eb;color:var(--muted);font-size:13px}
.foot a{display:flex;gap:5px;align-items:center}
.foot a+a{padding-left:13px;border-left:1px solid #e2e8e3}
.status{gap:10px;color:var(--accent);margin-right:auto;font-weight:600}
.status:before{content:"";width:7px;height:7px;border-radius:50%;background:currentColor}
.viewport{position:relative;overflow:hidden;display:grid;place-items:center;touch-action:manipulation}
.paper{position:relative;height:var(--h);max-width:100%;aspect-ratio:600/660;transform-origin:top left;cursor:zoom-in}
.viewport.big .paper{cursor:zoom-out}
canvas{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
.wood{display:none}
.tools{position:relative;margin-top:16px;overflow:hidden;padding:4px 20px 13px}
#stages{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;padding:9px 0 12px;border-bottom:1px solid #e3e8e3}
#stages button{display:flex;align-items:center;gap:13px;padding:10px 15px;border:1px solid transparent;border-radius:8px;color:var(--muted);font-size:14px;background:#f4f6f3}
#stages button:hover{border-color:#b4cbc1}
#stages button[aria-pressed=true]{border-color:#8bb7a6;background:#e6f3ec;color:var(--green)}
#stages b{font-weight:650;color:var(--green)}
#stages strong{font-weight:600;font-size:15px}
#stages span{font-size:13px;margin-left:auto}
.transport{gap:10px;margin-top:12px}
.transport button,.transport select{padding:0;border-radius:8px;height:38px;min-width:32px;display:flex;gap:7px;justify-content:center;align-items:center}
#play{padding:0 16px;min-width:118px;font-weight:600}
#play:hover{background:#044f43}
#play[aria-pressed=true] .p1,#play:not([aria-pressed=true]) .p2{display:none}
#range{width:100%;flex:1;min-width:36px;height:24px;appearance:none;margin:0 5px;background:transparent}
#range::-webkit-slider-runnable-track{border-radius:20px;height:6px;background:linear-gradient(to right,var(--green) var(--pct,0%),#dce6df var(--pct,0%))}
#range::-webkit-slider-thumb{appearance:none;width:16px;height:16px;margin-top:-5px;border-radius:50%;background:var(--green);box-shadow:0 0 0 2px white,0 1px 3px 1px #17432e50}
output{color:var(--muted);white-space:nowrap;font-size:14px;min-width:8.9em;text-align:right}
output b{font-size:18px;color:var(--ink)}
#speed{font-size:14px;padding-inline:6px;margin-left:6px;border:1px solid var(--line);background-color:white;height:34px}
label{gap:5px;white-space:nowrap;color:var(--muted);font-size:13px}
#tips{height:15px;width:15px}
footer{color:var(--muted);font-size:13px;line-height:1.55;padding:13px 1px 15px;gap:15px}
footer a{font-weight:600;white-space:nowrap;color:var(--green)}
dialog{border:1px solid var(--line);border-radius:14px;padding:20px;max-height:94svh;max-width:94vw;color:var(--ink)}
dialog::backdrop{background:#172e26a3}
dialog img{display:block;max-width:80vw;max-height:74svh;object-fit:contain}
dialog button{padding:6px 12px;background:var(--paper);border-radius:6px}
#load:not([hidden]){display:grid;place-items:center;position:absolute;inset:0;background:#ffffffed;z-index:2;color:var(--muted)}
#boards{position:relative}
@media(max-width:1110px){.head{flex-direction:column;align-items:flex-start;justify-content:center;gap:3px;min-height:77px}.head p{font-size:12px}.head h2{font-size:19px}.foot{padding:0 15px;gap:10px}.grid{gap:10px}#caps button{padding:7px 10px}#stages button{gap:8px;padding:9px 11px}.transport{gap:6px}main{padding:0 14px}.transport label{font-size:12px}.tools{padding-inline:13px}.paper{height:auto;width:min(100%,var(--h) * .90909)}}
@media(max-width:850px){header{flex-direction:column;justify-content:center;gap:10px;padding:12px 0}.head{margin:0 10px}.head p{max-width:100%}.foot{padding:0 8px;font-size:12px}.foot a+a{padding-left:7px}.foot a{gap:1px}#stages{gap:6px}#stages span{font-size:11px}#stages button{padding:7px}#stages strong{font-size:14px}#speed{margin-left:0}.transport{flex-wrap:wrap}#range{min-width:150px}.status{gap:4px}.tools{margin-top:10px}}
@media(max-width:680px){:root{--h:620px}main{padding:0 9px}.selectors{flex-direction:column;gap:9px;width:100%}header{position:relative;align-items:flex-start;padding:14px 0 10px}h1{font-size:14px;gap:8px;min-height:34px}h1 a{font-size:24px}h1 span{padding-left:8px}.source{position:absolute;right:0;top:12px;margin-right:0;padding:3px}#photo{width:24px;height:25px}#tree{max-width:104px;min-height:25px;font-size:12px;padding:0}#caps{width:100%;justify-content:space-between}#caps button{flex:auto;font-size:13px;padding:7px 5px}.grid{gap:7px}.head{margin:0 8px;padding:10px 0;min-height:0}.head h2{font-size:14px;gap:5px}.badge{font-size:11px;padding:0 5px;line-height:22px}.head p{display:none}.panel{border-radius:10px}.viewport{padding:10px 0}.paper{width:100%}.foot{gap:6px;flex-wrap:wrap;padding:7px 6px;height:auto;justify-content:center}.foot a{font-size:11px}.foot a svg{display:none}.status{font-size:11px;justify-content:center;width:100%}.tools{padding:0 7px 8px}#stages{padding-bottom:8px}#stages button{padding:6px 2px;flex-direction:column;gap:2px}#stages strong{font-size:13px}#stages span{margin:0;font-size:11px}#stages b{display:none}.transport{margin-top:8px;justify-content:space-between;gap:5px}#range{order:-2;min-width:calc(100% - 146px)}output{order:-1;font-size:13px}output b{font-size:16px}.transport button{min-width:23px;height:33px}.transport button svg{width:16px}#play{min-width:85px;padding:0 5px;gap:3px;font-size:12px}#speed{font-size:12px;padding:2px}.transport label{font-size:11px;gap:1px}#tips{margin:0 3px}footer{flex-wrap:wrap;justify-content:center!important;font-size:12px;gap:6px}.desktop{display:none}}
@media(max-width:365px){h1 span{display:none}#home{display:none!important}.status{font-size:10px}.foot a{font-size:10px}}
header.row{min-width:0}
.viewport{grid-template-columns:minmax(0,1fr)}
.paper{width:min(100%,var(--h) * .90909);height:auto}
@media(min-width:851px){:root{--h:clamp(296px,100svh - 380px,790px)}header{min-height:76px}.head{min-height:61px}.foot{height:42px}.tools{margin-top:12px}footer{padding:9px 1px}}
@media(min-width:851px) and (max-height:800px){:root{--h:clamp(296px,100svh - 332px,550px)}header{min-height:66px}.head{min-height:54px}.tools{margin-top:9px;padding:2px 16px 9px}#stages{padding:7px 0 9px}#stages button{padding-block:7px}.transport{margin-top:8px}.foot{height:37px}footer{font-size:12px;padding:7px 1px}}
@media(min-width:851px) and (max-width:1090px){.head{min-height:68px}.head p{font-size:12px}}
@media(max-width:680px){header.row{align-items:flex-start}}
#trace{width:15px;height:15px;margin:0;accent-color:var(--green)}
.trace{color:var(--green);cursor:pointer;font-weight:600;gap:7px}
.moves{color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums;white-space:nowrap}
.foot:has(.moves:not([hidden])) .status{margin-right:0}
.moves{margin-right:auto}
@media(max-width:900px){.moves{font-size:11px}.foot:has(.moves:not([hidden])){gap:6px}}
@media(max-width:680px){.moves{width:100%;text-align:center}footer span:first-child{width:100%;text-align:center}footer label.trace{margin-right:12px}}
@media(max-width:1220px){
 .head p{font-size:12px}
}
@media(max-width:1040px){
 #caps button{padding:7px 11px}
 #tree{max-width:136px}
}
@media(max-width:985px){.cap-unit{display:none}}
@media(max-width:850px){
 .head{margin-inline:12px}
 .foot{padding-inline:9px}
 .moves{font-size:11px}
 footer .desktop{display:none}
}
@media(max-width:680px){
 #caps button{padding-inline:5px}
 #range{min-width:calc(100% - 185px)}
 output{min-width:150px}
 #stages span{font-size:11px}
 .foot a{white-space:nowrap}
 .trace{margin-bottom:2px}
 .head h2{font-size:13px}
}
@media(max-width:438px){h1 span{display:none}}
@media(max-width:369px){
 .transport{gap:3px}
 .transport button{min-width:20px}
 #play{min-width:70px;padding-inline:3px}
 .transport select{margin-left:1px}
}
</style>
<body>
<svg xmlns="http://www.w3.org/2000/svg" width="0" height="0" style="position:absolute">
<symbol id="arrow" viewBox="0 0 16 16"><path d="M3 13 13 3M4 3h9v9" stroke="currentColor" stroke-width="1.6" fill="none"/></symbol>
</svg>
<main>
<header class="row space">
<h1 class="row"><a href="index.html">SketchTree</a><span>Stroke order</span></h1>
<div class="row selectors">
<div class="row source"><button id="photo" aria-label="View reference photo" title="View reference photo"><img id="thumb" alt=""></button><select id="tree" aria-label="Choose a tree"></select></div>
<div id="caps" class="row" role="group" aria-label="Stroke limit"><button data-cap="100">100<span class="cap-unit"> strokes</span></button><button data-cap="500">500<span class="cap-unit"> strokes</span></button><button data-cap="1000">1,000<span class="cap-unit"> strokes</span></button><button data-cap="unlimited">Unlimited</button></div>
</div>
</header>
<section id="boards" class="grid" aria-label="Drawings at the same stroke count">
<div id="load" role="status">Loading strokes…</div>
</section>
<section class="tools" aria-label="Synchronized playback controls">
<div id="stages" role="group" aria-label="Jump to the end of a V12.5 stage"></div>
<div class="transport row">
<button id="play" aria-pressed="false" title="Play or pause (Space)"><svg width="17" height="17" viewBox="0 0 20 20" fill="currentColor"><path class="p1" d="M4 2 18 10 4 18Z"/><path class="p2" d="M4 3H8V17H4ZM12 3H16V17H12Z"/></svg><span>Play</span></button>
<button id="home" title="Restart" aria-label="Restart"><svg width="19" height="19" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="2"><path d="M5 4v16M20 5 9 12 20 19Z"/></svg></button>
<button id="prev" title="Previous stroke" aria-label="Previous stroke"><svg width="18" height="18" viewBox="0 0 20 20" stroke="currentColor" fill="none" stroke-width="2"><path d="M13 3 6 10 13 17"/></svg></button>
<button id="next" title="Next stroke" aria-label="Next stroke"><svg width="18" height="18" viewBox="0 0 20 20" stroke="currentColor" fill="none" stroke-width="2"><path d="M7 3 14 10 7 17"/></svg></button>
<input id="range" type="range" aria-label="Stroke count for both versions" min="0" max="1000" value="0">
<output><b id="count">0</b> / <span id="total">1,000</span> strokes</output>
<select id="speed" aria-label="Playback speed"><option value=".25">0.25×</option><option value=".5">0.5×</option><option value="1" selected>1×</option><option value="2">2×</option><option value="4">4×</option></select>
<label class="row"><input type="checkbox" id="tips" checked>Pen tip</label>
</div>
</section>
<footer class="row space"><span>Both versions use the same strokes. Select a stage to compare progress at that stroke count. <span class="desktop">Click either drawing to zoom both in or out.</span></span><label class="trace row" title="Dashed lines show the last six pen lifts. The average covers only the distances between canopy strokes and excludes erasures."><input id="trace" type="checkbox">Show pen lifts</label><a href="index.html">Back to drawing ↗</a></footer>
<dialog id="original"><div class="row space"><strong id="filename"></strong><button id="close">Close</button></div><img id="full" alt="Reference photo of the tree"></dialog>
</main>
<script>
'use strict';
const trees=__TREES__, $=s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)];
const fmt=n=>n.toLocaleString('en-US'), params=new URLSearchParams(location.search);
const caps=all('#caps button'), select=$('#tree'), range=$('#range'), tips=$('#tips');
let tree=trees.find(v=>v.id===params.get('tree')) || trees.find(v=>v.id==='tree') || trees[0];
let cap=caps.some(b=>b.dataset.cap===params.get('budget'))?params.get('budget'):'1000';
let boards=[], data, total=0, position=0, running=false, initial=true, zoom=false, stageBtns=[], script, version=0;
for (const t of trees) select.add(new Option(t.file,t.id));
select.value=tree.id;
const arrow='<svg width="12" height="12"><use href="#arrow"/></svg>';
for (const [side,label,title,note] of [['left','12','By cluster','Finish one cluster before moving to its neighbor.'],['right','12.5','By layer','Outline all clusters, then add shading and detail.']]){
 const el=document.createElement('article');
 el.className='panel '+side;
 el.innerHTML='<div class="head row space"><h2 class="row"><span class="badge">V'+label+'</span>'+title+'</h2><p>'+note+'</p></div>'+
  '<div class="viewport"><div class="paper" title="Click to zoom both drawings in or out"><canvas class="ink" width="1200" height="1320"></canvas><canvas class="wood" width="1200" height="1320"></canvas><canvas class="tip" width="600" height="660"></canvas></div></div>'+
  '<div class="foot row"><span class="status row"></span><a class="replay" target="_blank" rel="noopener">3D replay'+arrow+'</a><a class="svg" target="_blank" rel="noopener">SVG'+arrow+'</a></div>';
 $('#boards').appendChild(el);
}
function resetZoom(x,y){
 zoom=!!x || !!y;
 for (const el of all('.paper')){
   el.parentElement.classList.toggle('big',zoom);
   el.style.transform=zoom?'translate('+(-x*100)+'%,'+(-y*100)+'%) scale(2)':'none';
 }
}
for (const el of all('.paper')) el.addEventListener('click',e=>{
 if(zoom)return resetZoom();
 const r=el.getBoundingClientRect(),norm=v=>Math.min(1,Math.max(.0001,2*v-.5));
 resetZoom(norm((e.clientX-r.left)/r.width),norm((e.clientY-r.top)/r.height));
});
function erasePlan(d){
 // Partition target strokes by their exact sets of erasers. Each cropped
 // transparent buffer receives only the masks assigned to those strokes.
 const ids=new Map(),sets=new Map(),lookup=new Map(),byErase=(d.erasures||[]).map(()=>[]);
 for (const [k,e] of (d.erasures||[]).entries()) {
  e.path=new Path2D(e.d);
  for (const n of e.targets){if(!ids.has(n))ids.set(n,[]);ids.get(n).push(k)}
 }
 for (const [i,keys] of ids){
  const sig=keys.join(',');
  if(!sets.has(sig)){
   const g={i:sets.size,x:600,y:660,x1:0,y1:0};
   sets.set(sig,g);
   for(const k of keys)byErase[k].push(g.i);
  }
  lookup.set(i,sets.get(sig));
 }
 for (const r of d.after){
  const g=lookup.get(r[5]);if(!g)continue;
  const v=r[6].match(/-?[\d.]+/g).map(Number);
  for(let j=0;j<v.length;j+=2){
   g.x=Math.min(g.x,Math.floor(v[j])-1);g.y=Math.min(g.y,Math.floor(v[j+1])-1);
   g.x1=Math.max(g.x1,Math.ceil(v[j])+1);g.y1=Math.max(g.y1,Math.ceil(v[j+1])+1);
  }
 }
 return {lookup,sets:[...sets.values()],byErase}
}
function board(side,ver,field,plan){
 const el=$('.'+side), ink=el.querySelector('.ink').getContext('2d'), tip=el.querySelector('.tip').getContext('2d');
 const status=el.querySelector('.status'), color=getComputedStyle(el).getPropertyValue('--accent');
 const source='results-v'+ver+'/'+encodeURIComponent(tree.id)+'/';
 el.querySelector('.svg').href=source+cap+'/front.svg';
 el.querySelector('.replay').href=side==='left'
   ?'results-v12.5/'+encodeURIComponent(tree.id)+'/replay-v12.html#'+cap
   :source+'replay.html#'+cap;
 const wood=el.querySelector('.wood').getContext('2d'), masked=plan.sets.length>0;
 wood.canvas.style.display=masked?'block':'none';
 const targets=plan.sets.map(g=>{
  const canvas=document.createElement('canvas');canvas.width=2*(g.x1-g.x);canvas.height=2*(g.y1-g.y);
  const ctx=canvas.getContext('2d');ctx.setTransform(2,0,0,2,-2*g.x,-2*g.y);return ctx
 });
 const erasures=(data.erasures||[]).map((e,i)=>({n:e[field],p:e.path,a:e.a,groups:plan.byErase[i]})).sort((a,b)=>a.n-b.n);
 const rows=data[field], left=field==='before';
 const meter=document.createElement('span');
 meter.className='moves';meter.hidden=true;
 meter.title='Average distance between canopy strokes on a 600 × 660 canvas, excluding erasures.';
 el.querySelector('.moves')?.remove();
 status.after(meter);
 const sum=new Float64Array(rows.length+1);
 for(let i=data.crownStart+1;i<rows.length;i++){
  const a=rows[i-1],b=rows[i];
  sum[i+1]=sum[i]+Math.hypot(a[2]-b[0],a[3]-b[1])
 }
 ink.setTransform(2,0,0,2,0,0);
 let done=-1, erased=0;
 function paint(n){
  let dirty=false;
  if(n<done||done<0){
   ink.clearRect(0,0,600,660);tip.clearRect(0,0,600,660);wood.clearRect(0,0,1200,1320);
   for (const c of targets)c.clearRect(0,0,600,660);
   done=0;erased=0;
  }
  for(;done<n;done++){
   const r=rows[done], g=masked && plan.lookup.get(left?done:r[5]);
   const c=g?targets[g.i]:ink;
   if(g)dirty=true;
   c.globalAlpha=r[7];c.fill(r[6]);
  }
  while(erased<erasures.length&&erasures[erased].n<=n){
   const e=erasures[erased++];
   for(const k of e.groups){const c=targets[k];c.globalCompositeOperation='destination-out';c.globalAlpha=e.a;c.fill(e.p);c.globalCompositeOperation='source-over'}
   dirty=true;
  }
  if(dirty){
   wood.clearRect(0,0,1200,1320);
   for(const g of plan.sets)wood.drawImage(targets[g.i].canvas,2*g.x,2*g.y);
  }
  const r=rows[n-1], cluster=r&&r[4], part=cluster==null||cluster<0?'Branches':'Cluster '+String(cluster).padStart(3,'0');
  status.textContent=!n?'Ready':n===total?'Complete':part;
  tip.clearRect(0,0,600,660);
  meter.hidden=!$('#trace').checked;
  if(!meter.hidden){
   const count=n-data.crownStart-1;
   meter.textContent='Avg. lift '+(count>0?(sum[n]/count).toFixed(1):'—');
   tip.save();
   tip.strokeStyle=color;tip.fillStyle=color;
   for(let j=Math.max(1,n-6);j<n;j++){
    const a=rows[j-1],b=rows[j];
    tip.globalAlpha=.88-(n-1-j)*.13;
    tip.lineWidth=2.3;
    tip.setLineDash([5,4]);
    tip.beginPath();tip.moveTo(a[2],a[3]);tip.lineTo(b[0],b[1]);tip.stroke();
    tip.setLineDash([]);
    tip.beginPath();tip.arc(a[2],a[3],3,0,Math.PI*2);tip.stroke();
    tip.beginPath();tip.arc(b[0],b[1],3,0,Math.PI*2);tip.fill()
   }
   tip.restore()
  }
  if(n&&n<total&&tips.checked){
   tip.fillStyle=color;tip.globalAlpha=.77;tip.fill(r[6]);
   tip.globalAlpha=.19;tip.beginPath();tip.arc(r[2],r[3],16,0,Math.PI*2);tip.fill();
   tip.globalAlpha=1;tip.beginPath();tip.arc(r[2],r[3],6,0,Math.PI*2);tip.fill();
   tip.strokeStyle='white';tip.lineWidth=2;tip.stroke();
  }
 }
 return {paint, get erased(){return erased}}
}
function seek(n){
 if(!data)return;
 position=Math.min(total,Math.max(0,Math.round(n)));
 range.value=position;range.style.setProperty('--pct',100*position/total+'%');
 $('#count').textContent=fmt(position);
 $('#prev').disabled=$('#home').disabled=!position;$('#next').disabled=position===total;
 const active=data.layers.findIndex(l=>position<=l.drawEnd);
 stageBtns.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===active)));
 for(const b of boards)b.paint(position);
}
function playState(){
 $('#play').setAttribute('aria-pressed',String(running));
 $('#play span').textContent=running?'Pause':initial||position===total||!position?'Play':'Resume';
}
let anim;
function pause(){running=false;cancelAnimationFrame(anim);playState()}
function go(n){if(!data)return;initial=false;pause();seek(n);playState()}
function play(){
 if(!data)return;
 if(running){pause();return}
 if(initial||position===total)seek(0);
 initial=false;running=true;playState();
 let tick=performance.now(),cursor=position;
 const duration=total<=100?14500:total<=500?22500:total<=1000?30000:60000;
 function advance(now){
  if(!running)return;
  cursor+=total/duration*Number($('#speed').value)*Math.max(0,Math.min(now-tick,180));
  tick=now;
  if(Math.floor(cursor)!==position)seek(Math.floor(cursor));
  if(position===total)pause();else anim=requestAnimationFrame(advance);
 }
 anim=requestAnimationFrame(advance);
}
function error(msg){$('#load').textContent=msg;$('#load').hidden=false}
window.SketchTreeMotion=d=>{
 if(String(d.limit)!==cap||d.name!==tree.id)return;
 try{
  const names={outline:'Outline',tone:'Shading',detail:'Details'};
  for(const layer of d.layers)layer.label=names[layer.id];
  const plan=erasePlan(d);
  if(!d.after.length||d.before.length!==d.after.length)throw Error('Stroke counts differ between versions');
  for(const r of d.after){
   const old=d.before[r[5]];
   old[6]=r[6]=new Path2D(r[6]);old[7]=r[7]
  }
  data=d;total=d.after.length;
  boards=[board('left','12','before',plan),board('right','12.5','after',plan)];
  $('#total').textContent=fmt(total);range.max=total;$('#stages').replaceChildren();
  stageBtns=d.layers.map((l,i)=>{
   const b=document.createElement('button');
   b.innerHTML='<b>0'+(i+1)+'</b><strong></strong><span>'+fmt(l.drawEnd)+' strokes</span>';
   b.querySelector('strong').textContent=l.label;
   b.title='Jump to the end of the V12.5 '+l.label+' stage';
   b.onclick=()=>go(l.drawEnd);$('#stages').appendChild(b);return b;
  });
  const jump=version===1&&params.has('stroke')?Number(params.get('stroke')):NaN;
  initial=!Number.isFinite(jump);seek(initial?d.layers[0].drawEnd:jump);playState();
  $('#load').hidden=true;$('#play').disabled=false;range.disabled=false;
  document.documentElement.dataset.ready=tree.id+'/'+cap;
 }catch(e){console.error(e);error('Could not display the drawing. Check motion.js for this stroke limit.')}
};
function load(){
 pause();version++;data=null;boards=[];total=0;
 $('#play').disabled=true;range.disabled=true;
 document.documentElement.dataset.ready='';
 resetZoom();if(script)script.remove();
 $('#thumb').src=tree.src;$('#filename').textContent=tree.file;
 const home='index.html?'+new URLSearchParams({tree:tree.id,budget:cap});
 $('h1 a').href=home+'#gallery';
 $('footer a').href=home+'#order';
 for(const b of caps)b.setAttribute('aria-pressed',String(cap===b.dataset.cap));
 error('Loading strokes…');
 script=document.createElement('script');
 script.src='results-v12.5/'+encodeURIComponent(tree.id)+'/'+cap+'/motion.js';
 script.onerror=e=>{if(e.target===script)error('Could not load the strokes. Check the local drawing files.')};
 document.body.appendChild(script);
}
select.onchange=()=>{tree=trees.find(t=>t.id===select.value);load()};
for(const b of caps)b.onclick=()=>{if(cap!==b.dataset.cap){cap=b.dataset.cap;load()}};
$('#play').onclick=play;$('#home').onclick=()=>go(0);
$('#prev').onclick=()=>go(position-1);$('#next').onclick=()=>go(position+1);
range.oninput=()=>go(Number(range.value));tips.onchange=$('#trace').onchange=()=>seek(position);
$('#photo').onclick=()=>{pause();$('#full').src=tree.src;$('#original').showModal()};
$('#close').onclick=()=>$('#original').close();
document.addEventListener('keydown',e=>{
 if($('#original').open||e.ctrlKey||e.altKey||e.metaKey||e.target.matches('select,input,button,a'))return;
 if(e.code==='Space'){e.preventDefault();play()}
 if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();go(position+(e.key==='ArrowLeft'?-1:1))}
 if(e.key==='Escape')resetZoom();
});
load();
</script>
</body>
</html>"""

if __name__ == '__main__':
    print(build(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]))
