import {samples} from './samples.mjs';
import {exportSVG} from './ink.mjs';

const $=id=>document.getElementById(id);
const all=s=>[...document.querySelectorAll(s)];
const fmt=n=>n.toLocaleString('en-US');
const studio=$('studio'),board=$('board'),model=$('model'),seek=$('seek');
const ctx=board.getContext('2d'),ink=$('sketch').getContext('2d');
const roles=['planner','executor','judger'];
const intro=roles.map(id=>$(id).textContent);
const viewButtons=all('[data-view]'),layerButtons=all('[data-layer]');
let history=[],future=[],strokes=[],tool='auto',active=null,worker,task=0,result=null;
let yaw=0,pitch=0,orbit=null,view='model',viewID=0,busy=false,queued=null;
let frame=0,painted=0,paths=[];
let userDrawing=null;
ctx.scale(2,2);
ink.scale(2,2);
ctx.lineCap=ctx.lineJoin='round';
const isBare=()=>$('bare').checked;
const input=()=>({width:600,height:660,strokes,foliage:isBare()?'bare':'auto'});
const setStatus=(state,message)=>{studio.dataset.state=state;$('status').textContent=message;controls()};
function controls(){
  $('generate').disabled=!strokes.length||studio.dataset.state==='building';
  $('json').disabled=!strokes.length;
  $('undo').disabled=!history.length;
  $('redo').disabled=!future.length;
  for(const b of [$('glb'),$('svg'),$('play'),seek,...viewButtons,...layerButtons])b.disabled=!result;
  $('reset').disabled=!result||view!=='model';
}
function redraw(){
  ctx.clearRect(0,0,600,660);
  for(const line of strokes){
    const p=line.points;if(!p.length)continue;
    ctx.strokeStyle=line.kind==='canopy'?'#235d47':'#26372f';
    ctx.lineWidth=line.kind==='branch'?3.7:2.85;
    ctx.beginPath();ctx.moveTo(...p[0]);
    for(let i=1;i<p.length-1;i++){
      const [x,y]=p[i],q=p[i+1];
      ctx.quadraticCurveTo(x,y,(x+q[0])*.5,(y+q[1])*.5);
    }
    ctx.lineTo(...p.at(-1));ctx.stroke();
  }
  $('hint').hidden=strokes.length>0;
  controls();
}
function invalidate(){
  task++;
  if(studio.dataset.state==='building'){worker?.terminate();worker=null}
  result=null;orbit=null;busy=false;queued=null;viewID++;
  pause();paths=[];painted=0;
  layerButtons.forEach(b=>b.setAttribute('aria-pressed','false'));
  model.getContext('2d').clearRect(0,0,model.width,model.height);
  model.classList.add('fixed');
  ink.clearRect(0,0,600,660);seek.max=1;seek.value=0;
  $('faceCount').textContent=$('number').textContent='';
  $('modelHint').hidden=$('inkHint').hidden=false;
  $('modelHint').textContent='Generate a tree to see the model';
  $('inkHint').textContent='Your ink drawing will appear here';
  $('progress').textContent='0 / 0';$('play').textContent='Play';
  roles.forEach((id,i)=>$(id).textContent=intro[i]);
  setStatus(strokes.length?'edited':'empty',strokes.length?'Select Generate tree to update the model and sketch.':'Draw on the blank canvas or choose an example.');
}
function remember(){
  history.push(strokes.slice());if(history.length>80)history.shift();
  future=[];
}
function edited(){
  $('sample').value='custom';userDrawing=input();invalidate();redraw();
}
function back(from,to){
  if(!from.length||active)return;
  to.push(strokes.slice());strokes=from.pop();edited();
}
$('undo').onclick=()=>back(history,future);
$('redo').onclick=()=>back(future,history);
$('clear').onclick=()=>{if(strokes.length)remember();strokes=[];active=null;$('bare').checked=false;chooseTool('auto');edited()};
document.addEventListener('keydown',e=>{
  if(!(e.ctrlKey||e.metaKey)||e.target.matches('select,input'))return;
  if(e.key.toLowerCase()==='z'){e.preventDefault();$(e.shiftKey?'redo':'undo').click()}
  if(e.key.toLowerCase()==='y'){e.preventDefault();$('redo').click()}
});
function chooseTool(next){
  tool=next;
  for(const b of all('[data-tool]'))b.setAttribute('aria-pressed',b.dataset.tool===next);
  board.style.cursor=tool==='erase'?'cell':'crosshair';
  if(next==='canopy'&&isBare()){$('bare').checked=false;invalidate()}
}
for(const b of all('[data-tool]'))b.onclick=()=>chooseTool(b.dataset.tool);
function point(e){
  const r=board.getBoundingClientRect();
  return [Math.max(0,Math.min(600,600*(e.clientX-r.left)/r.width)),Math.max(0,Math.min(660,660*(e.clientY-r.top)/r.height))];
}
function erase([x,y]){
  const pad=board.getBoundingClientRect().width<450?17:12;
  for(let k=strokes.length-1;k>=0;k--){
    const p=strokes[k].points;
    for(let j=1;j<p.length;j++){
      const [a,b]=p[j-1],u=p[j][0]-a,v=p[j][1]-b;
      const t=Math.max(0,Math.min(1,((x-a)*u+(y-b)*v)/(u*u+v*v||1)));
      if(Math.hypot(a+t*u-x,b+t*v-y)<pad){strokes.splice(k,1);return}
    }
  }
}
board.onpointerdown=e=>{
  if(active||e.button!==0)return;
  if(tool!=='erase'&&strokes.length>=256){$('status').textContent='Erase a stroke before adding another.';return}
  board.setPointerCapture(e.pointerId);
  remember();active={id:e.pointerId,kind:tool};
  if(tool==='erase')erase(point(e));
  else{active.line={kind:tool,points:[point(e)]};strokes.push(active.line)}
  edited();
};
board.onpointermove=e=>{
  if(active?.id!==e.pointerId)return;
  if(active.kind==='erase')erase(point(e));
  else{
    const p=active.line.points,samples=e.getCoalescedEvents?.();
    for(const sample of samples?.length?samples:[e]){
      const q=point(sample),a=p.at(-1);
      if(Math.hypot(q[0]-a[0],q[1]-a[1])>1.8&&p.length<2800)p.push(q);
    }
  }
  redraw();
};
function finish(e){
  if(active?.id!==e.pointerId)return;
  if(active.line){
    const p=active.line.points;
    if(e.type==='pointerup')p.push(point(e));
    if(!p.some(q=>Math.hypot(q[0]-p[0][0],q[1]-p[0][1])>=5))strokes.pop();
  }
  if(history.at(-1)?.length===strokes.length)history.pop();
  active=null;userDrawing=input();redraw();
}
board.onpointerup=board.onpointercancel=board.onlostpointercapture=finish;
$('bare').onchange=()=>{if(isBare()&&tool==='canopy')chooseTool('auto');edited()};
for(const id of ['budget','light'])$(id).onchange=()=>invalidate();

function displayImage(pixels,w=600,h=660){
  if(model.width!==w||model.height!==h){model.width=w;model.height=h}
  model.getContext('2d').putImageData(new ImageData(pixels,w,h),0,0);
}
function selectView(key){
  if(!result)return;
  view=key;viewID++;queued=null;
  model.classList.toggle('fixed',key!=='model');
  for(const b of viewButtons)b.setAttribute('aria-pressed',key===b.dataset.view);
  $('modelNote').textContent={model:'Drag to rotate',depth:'Near surfaces appear lighter',light:'Darker areas receive less light'}[key];
  $('faceCount').textContent=key==='model'?fmt(result.meta.triangles)+' triangles':'Front view';
  if(key==='model'&&(yaw||pitch))turn(false);
  else displayImage(result[{model:'rgba',depth:'heightMap',light:'lightMap'}[key]]);
  controls();
}
for(const b of viewButtons)b.onclick=()=>selectView(b.dataset.view);
function turn(fast){
  if(!result||view!=='model')return;
  if(busy){queued={fast};return}
  busy=true;
  worker.postMessage({id:task,op:'turn',yaw,pitch,fast,view:viewID});
}
function rotate(dx,dy,fast){
  yaw+=dx;pitch=Math.max(-1.22,Math.min(1.22,pitch+dy));turn(fast);
}
model.onpointerdown=e=>{
  if(!result||view!=='model'||e.button!==0||orbit)return;
  model.setPointerCapture(e.pointerId);orbit={id:e.pointerId,x:e.clientX,y:e.clientY};
};
model.onpointermove=e=>{
  if(e.pointerId!==orbit?.id)return;
  const scale=5/model.getBoundingClientRect().width;
  rotate((e.clientX-orbit.x)*scale,(e.clientY-orbit.y)*scale,true);
  orbit.x=e.clientX;orbit.y=e.clientY;
};
model.onpointerup=model.onpointercancel=model.onlostpointercapture=e=>{
  if(orbit?.id!==e.pointerId)return;
  orbit=null;turn(false);
};
model.onkeydown=e=>{
  if(!result||view!=='model')return;
  const delta={ArrowLeft:[-.2,0],ArrowRight:[.2,0],ArrowUp:[0,-.13],ArrowDown:[0,.13]}[e.key];
  if(delta){e.preventDefault();rotate(...delta,false)}
};
$('reset').onclick=()=>{yaw=pitch=0;selectView('model')};

function paint(n){
  const {events,layers,draws}=result.plan;
  if(n<painted||n===0){ink.clearRect(0,0,600,660);painted=0}
  for(;painted<n;painted++){
    const e=events[painted];
    ink.globalAlpha=e.a;
    ink.fill(paths[painted]??=new Path2D(e.d));
  }
  ink.globalAlpha=1;
  layerButtons.forEach((b,i)=>b.setAttribute('aria-pressed',n>layers[i].start&&n<=layers[i].end));
  seek.value=n;$('progress').textContent=fmt(n)+' / '+fmt(draws);
  $('play').textContent=frame?'Pause':n===draws?'Replay':n?'Resume':'Play';
}
function pause(){
  cancelAnimationFrame(frame);frame=0;
  if(result)paint(painted);
}
$('play').onclick=()=>{
  if(!result)return;
  if(frame)return pause();
  const n=result.plan.draws,start=painted===n?0:painted,t0=performance.now();
  function tick(t){
    const next=Math.min(n,start+Math.floor(n*Math.max(0,t-t0)/8200));
    frame=next<n?requestAnimationFrame(tick):0;
    paint(next);
  }
  frame=requestAnimationFrame(tick);paint(start);
};
seek.oninput=()=>{const n=seek.valueAsNumber;pause();paint(n)};
layerButtons.forEach((b,i)=>b.onclick=()=>{pause();paint(result.plan.layers[i].end)});
document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()});

function download(name,bytes,type){
  const a=document.createElement('a'),url=URL.createObjectURL(new Blob([bytes],{type}));
  a.href=url;a.download='SketchTree-'+name;document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
}
$('json').onclick=()=>download('input.json',JSON.stringify(input()),'application/json');
$('glb').onclick=()=>download('freehand.glb',result.glb,'model/gltf-binary');
$('svg').onclick=()=>download('freehand.svg',exportSVG(result.plan),'image/svg+xml');
const stages={fit:'Tracing the main branches…',mesh:'Building wood and foliage…',light:'Measuring depth and light…',plan:'Planning ink strokes…',verify:'Checking projected anchors…'};
function failure(message){
  $('modelHint').textContent='Edit the sketch and try again.';
  $('inkHint').textContent='Waiting for a valid tree';
  setStatus('error',message);
}
function receive({data:d}){
  if(d.id!==task)return;
  if(d.op==='stage'){$('status').textContent=stages[d.stage];return}
  if(d.op==='error'){failure(d.message);return}
  if(d.op==='turned'){
    busy=false;
    if(view==='model'&&d.view===viewID)displayImage(d.rgba,d.width,d.height);
    if(queued){const q=queued;queued=null;turn(q.fast)}
    return;
  }
  if(d.op!=='built')return;
  result=d;
  const {meta,plan}=result;
  yaw=pitch=0;selectView('model');
  $('modelHint').hidden=$('inkHint').hidden=true;
  seek.max=plan.draws;paint(plan.draws);
  $('number').textContent=fmt(plan.draws)+' strokes';
  const [a,b,c]=plan.layers.map(l=>fmt(l.end-l.start));
  $('planner').textContent='Allocated '+a+' outline strokes, '+b+' shading strokes and '+c+' details in drawing order.';
  $('executor').textContent='Built '+fmt(meta.triangles)+' triangles and '+fmt(meta.clusters)+' leaf clusters. Depth and light guide the ink.';
  $('judger').textContent='Checked '+fmt(meta.anchors)+' stroke anchors and layer order. The pen made '+fmt(plan.feedback.estimates)+' shading decisions.';
  const tip=meta.inferredCrowns?' Inferred foliage from branch tips.':'';
  setStatus('ready','Drawing complete.'+tip+' Edit the sketch or use Clear to start again.');
}
function generate(){
  if(!strokes.length||active)return;
  invalidate();setStatus('building','Fitting the sketch…');
  $('modelHint').textContent='Building the model…';$('inkHint').textContent='Planning the drawing…';
  try{
    if(!worker){
      worker=new Worker(new URL('./worker.mjs',import.meta.url),{type:'module'});
      worker.onmessage=receive;
      worker.onerror=()=>{worker?.terminate();worker=null;failure('Could not load the drawing tools. Reload the page to retry.')};
    }
    worker.postMessage({op:'build',id:task,input:input(),options:{budget:Number($('budget').value),light:$('light').value}});
  }catch{failure('Open the studio in a browser with web worker support.')}
}
$('generate').onclick=generate;
function loadSample(key){
  const s=samples[key]??userDrawing??{strokes:[]};
  invalidate();strokes=s.strokes.slice();history=[];future=[];
  $('bare').checked=s.foliage==='bare';chooseTool('auto');redraw();
  if(strokes.length)generate();else invalidate();
}
$('sample').onchange=e=>loadSample(e.target.value);
loadSample($('sample').value);
