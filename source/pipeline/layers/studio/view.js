'use strict';
function cut(d,f){
 const n=d.match(/-?[\d.]+/g).map(Number),linear=!d.includes("Q")
 let L=[],R=[]
 if(linear){
   L=[n.slice(0,2),n.slice(2,4)]
   R=[n.slice(6,8),n.slice(4,6)]
   L.splice(1,0,mix(L[0],L[1],.5)); R.splice(1,0,mix(R[0],R[1],.5))
 }else{
   for(let j=0;j<n.length/2;j+=2)L.push([n[j],n[j+1]])
   for(let j=n.length-2;j>=n.length/2;j-=2)R.push([n[j],n[j+1]])
 }
 function mix(a,b,t){return [a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t]}
 function q(p,i,t){return mix(mix(p[i],p[i+1],t),mix(p[i+1],p[i+2],t),t)}
 function c(i,t){return mix(q(L,i,t),q(R,i,t),.5)}
 function quad(a,b){return 'Q'+a+' '+b}
 let table=[0],p=c(0,0)
 for(let i=0;i<L.length-2;i+=2)for(let j=1;j<=6;j++){
   let b=c(i,j/6)
   table.push(table[table.length-1]+Math.hypot(b[0]-p[0],b[1]-p[1]));p=b
 }
 let target=Math.min(1,Math.max(0,f))*table[table.length-1],k=0
 while(k<table.length-2&&table[k+1]<target)k++
 let i=Math.floor(k/6)*2,t=(k%6+(target-table[k])/(table[k+1]-table[k]||1))/6
 let str='M'+L[0]
 for(let j=0;j<i;j+=2)str+=quad(L[j+1],L[j+2])
 str+=quad(mix(L[i],L[i+1],t),q(L,i,t))+'L'+q(R,i,t)+quad(mix(R[i],R[i+1],t),R[i])
 for(let j=i-2;j>=0;j-=2)str+=quad(R[j+1],R[j])
 return {d:str+'Z',pos:c(i,t)}
}


const $=id=>document.getElementById(id);
const paper=$('paper'),pen=paper.getContext('2d');
const W=paper.width,H=paper.height;
const fmt=n=>n.toLocaleString('en-US'), countText=(n,s)=>fmt(n)+' '+s+(n===1?'':'s'),accent='#c24c13';
const twigs=n=>'Twigs.'+String(n).padStart(3,'0');
const woodBrush={
 'bark ridge':'Bark ridge','bark split':'Bark split',collar:'Branch collar',
 'broken edge':'Broken contour','wood shade':'Branch shadow',axis:'Branch axis',
 'dry edge':'Dry edge','near edge':'Near edge','bark chip':'Bark chips','bark scale':'Bark scales',
 grain:'Wood grain',edge:'Branch contour',root:'Root flare',bark:'Bark',shoot:'Shoot'
};
const marked=(id,yes)=>$(id).setAttribute('aria-pressed',String(yes));
const layer=()=>Object.assign(document.createElement('canvas'),{width:W,height:H}).getContext('2d');
const wood=layer(), leaves=layer(), scratch=layer(), probe=layer();
function clearCanvas(c){c.resetTransform();c.clearRect(0,0,W,H)}
const choices=Array.from(document.querySelectorAll('[data-budget]'));
const records=new Map();
const meshes=new Set();
let activeBudget='',loadNumber=0,boot=null;
const unlimited=()=>activeBudget==='unlimited';
let model=null,branch=null,busy=true,session,events=[],groups=[],lookup=new Map(),palette;
let indexImage=null,soloStep=Infinity,visits=[],passes=new Map(),drawCount=[];
const soloInk=()=>cluster.full;
const passName={outline:'Outline',tone:'Shading',detail:'Details'};
const passButton={outline:'outline',tone:'tone',detail:'end'};
function chosenPass(){
 return passes.get(cluster?.layer||activeEvent()?.layer||'outline')
}
function visitFor(id){
 const entries=lookup.get(id)||[];
 return entries.find(g=>g.layer===chosenPass().id)||entries[0]
}
let total=0,times,position=0,cluster=null,solo=false,colour=false,rotated=false;
let frame='whole',view=[300,330,880],pivot,crown;
let rendered=-1,woodStep=-1,cutters=[],timeline=0,scope=null,limit=0;
let woodOnly=false,spotlight=false,routeOn=false;
let air=null,stops=[],penDown=[];
const centre=g=>g.screen||g.center||[g.box[0]+g.box[2]/2,g.box[1]+g.box[3]/2];
function endPoints(d){
 const a=d.match(/-?[\d.]+/g).map(Number),n=a.length;
 return [[(a[0]+a[n-2])/2,(a[1]+a[n-1])/2],[(a[n/2-2]+a[n/2])/2,(a[n/2-1]+a[n/2+1])/2]]
}
// The optional overlay uses projected cluster positions in canvas space.
// It never enters the SVG, the stroke count or the lookup for drawing hits.
function drawRoute(){
 if(!routeOn||solo||!groups.length||phase()==='wood')return;
 const pts=chosenPass().entries.map(centre);
 if(!pts.length)return;
 const current=cluster?.local??-1;
 const progress=current>=0?current:pts.length-1;
 const all=current<0&&!timeline;
 const k=view[2]/Math.max(paper.clientWidth,250);
 pen.save();projection(pen);
 pen.lineCap='round';pen.lineJoin='round';
 const line=(a,b,ink,width)=>{
   pen.beginPath();pen.moveTo(...a);pen.lineTo(...b);pen.strokeStyle=ink;pen.lineWidth=width*k;pen.stroke()
 };
 for(let i=1;i<pts.length;i++){
   const near=current>=0&&Math.abs(i-current)<=1;
   if(!all&&!near&&i>progress+1)continue;
   const a=pts[i-1],b=pts[i];
   pen.globalAlpha=all?.97:near?1:.42;
   line(a,b,'#ffffff',near?4.4:3.5);
   line(a,b,near?'#ae410f':'#1f7059',near?2.2:1.55);
   const dx=b[0]-a[0],dy=b[1]-a[1],len=Math.hypot(dx,dy)/k;
   if(len>23){
     const x=a[0]+dx*.57,y=a[1]+dy*.57,m=4.7/len;
     for(const side of [-1,1])line([x-(dx+side*.58*dy)*m,y-(dy-side*.58*dx)*m],[x,y],near?'#ae410f':'#1f7059',1.6)
   }
 }
 const occupied=[];
 const label=(i,p,forced=false)=>{
   if(!forced&&occupied.some(q=>Math.hypot(q[0]-p[0],q[1]-p[1])<29*k))return;
   occupied.push(p);pen.globalAlpha=1;
   pen.beginPath();pen.arc(p[0],p[1],(i>98?11:9.5)*k,0,Math.PI*2);
   pen.fillStyle=i===current||all&&i===pts.length-1?'#b54913':'#11533d';pen.fill();
   pen.lineWidth=1.5*k;pen.strokeStyle='white';pen.stroke();
   pen.font='bold '+(10.6*k)+'px system-ui';pen.textAlign='center';pen.textBaseline='middle';
   pen.fillStyle='white';pen.fillText(String(i+1),...p)
 };
 for(let i=0;i<pts.length;i++){
   if(!all&&i>progress+1)break;
   pen.globalAlpha=all?.95:.72;
   pen.beginPath();pen.arc(pts[i][0],pts[i][1],2.7*k,0,Math.PI*2);
   pen.fillStyle=i===current?'#b54913':'#11533d';pen.fill();
   pen.lineWidth=1.15*k;pen.strokeStyle='white';pen.stroke()
 }
 if(current>=0)label(current,pts[current],true);
 if(all){
   label(0,pts[0]);
   if(pts.length>1)label(pts.length-1,pts.at(-1));
   const step=Math.max(4,Math.round(pts.length/8));
   for(let i=step-1;i<pts.length-1;i+=step)label(i,pts[i])
 }
 pen.restore()
}
const keys=new WeakMap(),bounds=new WeakMap();
function shape(e){
 if(!keys.has(e))keys.set(e,new Path2D(e.d));
 return keys.get(e)
}
function edges(e){
 if(e.bounds?.length===4)return e.bounds;
 if(!bounds.has(e)){
   const c=e.d.match(/-?[\d.]+/g).map(Number);
   let l=Infinity,r=-Infinity,t=Infinity,b=-Infinity;
   for(let i=0;i<c.length;i+=2){l=Math.min(l,c[i]);r=Math.max(r,c[i]);t=Math.min(t,c[i+1]);b=Math.max(b,c[i+1])}
   bounds.set(e,[l,t,r,b])
 }
 return bounds.get(e)
}
function projection(c){
 const [x,y,w]=view,s=W/w;
 c.setTransform(s,0,0,s,W*.5-x*s,H*.5-y*s)
}
function visible(e){
 const [a,b,c,d]=edges(e),[x,y,w]=view;
 return c>=x-w/2-2&&a<=x+w/2+2&&d>=y-w*.375-2&&b<=y+w*.375+2
}
function mark(c,e,tint,p){
 c.fillStyle=tint;c.globalAlpha=e.a??1;c.fill(p||shape(e));c.globalAlpha=1
}
const tint=e=>colour?(lookup.get(e.cluster)?.[0].color||'#111'):'#000';
function advance(n){
 if(rendered<0||rendered>n){
   clearCanvas(leaves);projection(leaves);rendered=0;woodStep=-1;
   cutters=Array.from({length:session.structure},()=>[])
 }
 if(rendered<session.structure&&rendered<n)woodStep=-1;
 for(let i=Math.max(rendered,session.structure);i<n;i++){
   const e=events[i];
   if(e.kind==='erase'){
     for(const j of e.targets)cutters[j].push(e);
     woodStep=-1
   }else if(visible(e))mark(leaves,e,tint(e))
 }
 rendered=n
}
// Blot only the branch strokes listed by a particular eraser. Work in the
// magnified view so pen edges remain sharp even at the scale of a single leaf.
function drawWood(n,partial,p){
 const lifting=partial?.kind==='erase';
 if(woodStep>=0&&!lifting)return;
 clearCanvas(wood);projection(wood);
 const [x,y,w]=view,s=W/w;
 for(let i=0;i<Math.min(n,session.structure);i++){
   const e=events[i];if(!visible(e))continue;
   const ink=branch===e.mesh?accent:branch?'#cdcdcd':'#000';
   const cutHere=lifting&&partial.targets.includes(i);
   if(!cutters[i].length&&!cutHere){mark(wood,e,ink);continue}
   const [l,t,r,b]=edges(e),u=Math.max(0,Math.floor(W/2+(l-x)*s)-3),v=Math.max(0,Math.floor(H/2+(t-y)*s)-3);
   const width=Math.min(W,Math.ceil(W/2+(r-x)*s)+3)-u,height=Math.min(H,Math.ceil(H/2+(b-y)*s)+3)-v;
   if(width<=0||height<=0)continue;
   scratch.resetTransform();scratch.clearRect(u,v,width,height);projection(scratch);
   mark(scratch,e,ink);
   scratch.globalCompositeOperation='destination-out';
   for(const cut of cutters[i])scratch.fill(shape(cut));
   if(cutHere)scratch.fill(p);
   scratch.globalCompositeOperation='source-over';
   wood.resetTransform();wood.drawImage(scratch.canvas,u,v,width,height,u,v,width,height);projection(wood)
 }
 woodStep=lifting?-1:n
}
function activeGroup(n){
 if(n<session.mass)return null;
 return visits[Math.min(n,total-1)]||null
}
function phase(){
 if(solo)return 'solo';
 if(cluster)return cluster.layer;
 if(position===total)return 'end';
 return position<=session.mass?'wood':chosenPass().id
}
function activeEvent(){
 return air?events[air.next]:(position>0?events[Math.ceil(position)-1]:null)
}
function draw(){
 if(!session||busy)return;
 const n=Math.floor(position),e=position>n?events[n]:null;
 let segment=null,tip;
 if(air)tip=air.xy;
 if(e){
   try{const partial=cut(e.d,position-n);segment=new Path2D(partial.d);tip=partial.pos}
   catch{segment=shape(e);tip=e.xy}
 }
 clearCanvas(pen);pen.fillStyle='white';pen.fillRect(0,0,W,H);
 if(solo&&cluster?.full?.length){
   projection(pen);
   const list=soloInk(),upto=Math.min(soloStep,list.length)
   for(let j=0;j<Math.floor(upto);j++)mark(pen,list[j],colour?cluster.color:'#000')
   if(upto%1!==0){
     const item=list[Math.floor(upto)],part=cut(item.d,upto%1)
     mark(pen,item,colour?cluster.color:'#000',new Path2D(part.d))
     pen.beginPath();pen.arc(part.pos[0],part.pos[1],4.6*view[2]/W,0,2*Math.PI)
     pen.fillStyle=accent;pen.fill()
   }
 }else{
   advance(n);drawWood(n,e,segment);
   const selected=spotlight&&cluster&&!timeline;
   if(colour&&unlimited()&&indexImage&&n===total&&!selected&&!branch){
     pen.save();projection(pen);pen.globalAlpha=.29;pen.drawImage(indexImage,0,0,600,660);pen.restore()
   }
   pen.globalAlpha=selected ? .17 : routeOn && !timeline ? .52 : 1;
    pen.drawImage(wood.canvas,0,0);
    if(branch)pen.globalAlpha=.14;
    pen.drawImage(leaves.canvas,0,0);
    pen.globalAlpha=1;projection(pen);
    if(branch){
      for(let i=session.structure;i<Math.min(n,session.mass);i++){
        if(events[i].mesh===branch&&events[i].kind==='draw')mark(pen,events[i],accent)
      }
    }else if(selected){
     for(let i=cluster.start;i<Math.min(n,cluster.end);i++){
       const m=events[i];
       if(m.kind==='draw')mark(pen,m,m.mesh.startsWith('Twigs.')?'#773e21':accent)
     }
   }
   if(e&&e.kind==='draw')mark(pen,e,tint(e),segment);
   drawRoute();
   if(tip){
     const s=view[2]/W;
     pen.lineWidth=(air?3.4:3)*s;pen.fillStyle=air?'white':e?.kind==='erase'?'#267e9f':accent;pen.strokeStyle=air?accent:'white';
     pen.beginPath();pen.arc(tip[0],tip[1],(air?5.2:6.7)*s,0,Math.PI*2);pen.fill();pen.stroke()
   }
 }
 pen.resetTransform()
}
function updateAngle(yaw,tilt){
 const v=(yaw+540)%360-180;
 rotated=Math.abs(v)+Math.abs(tilt)>.05;
 $('angle').textContent=rotated?'Rotation '+Math.round(v)+'° · Tilt '+Math.round(tilt)+'°':'Aligned with sketch'
}
function alignCamera(){
 model?.setFrame(view[0],view[1],view[2],view[2]*.75,pivot)
}
function modelState(){
 if(!model)return;
 model.setColors(colour?palette:null);
 model.setIsolate(solo);
 const stage=phase(),e=activeEvent();
 model.setWood(stage==='wood');
 if(branch)model.focus(branch);
 else if(cluster)model.focus(cluster.mesh,twigs(cluster.cluster));
 else if(stage==='wood'&&position<session.mass&&e)model.focus(e.mesh);
 else model.clear()
}
function progressText(n){
 const count=drawCount[n];
 $('seek').value=n;$('steps').textContent=fmt(count)+' / '+fmt(session.draws)+' strokes';
 $('seek').setAttribute('aria-valuetext',countText(count,'stroke')+(n===count?'':', '+countText(n-count,'erasure')))
}
function showProgress(){
 const n=Math.ceil(position),e=activeEvent(),stage=phase();
 progressText(n);
 if(stage==='wood'){
   const part=n>0&&n<session.mass&&e?(e.mesh.startsWith('Root')?'Trunk':e.mesh):'';
   $('mesh').textContent=part||'Branch structure';
   $('status').textContent=n===session.mass?'Full branch structure':woodBrush[e?.brush]||'Branch structure';
   $('phaseReadout').textContent='Branch structure';
   $('info').textContent=' · '+fmt(n)+' / '+fmt(session.mass)+' strokes';
   modelState()
 }else if(cluster&&!spotlight){
   $('info').textContent=' · '+fmt(Math.max(0,n-cluster.start))+' / '+fmt(cluster.end-cluster.start)+' steps';
   const labels={'crown edge':'Canopy edge','leaf hatch':'Cluster hatching','edge leaf':'Leaf tip','fold line':'Cluster fold','turn hatch':'Form hatching','mass tone':'Base shading','broad shade':'Shadow','fork':'Cluster fork','blade':'Leaf blade','bud':'Bud','under tip':'Lower leaf tip','leaf fold':'Leaf fold','leaf flank':'Leaf flank','sheltered leaf':'Shaded leaf'};
   $('status').textContent=air?'Pen lifted':e?.kind==='erase'?'Erasing hidden branches':(labels[e?.brush]||'Foliage')+' · '+cluster.mesh
 }
}
function refresh(){
 if(busy)return;
 const has=!!cluster,run=!!timeline,stage=phase(),pass=chosenPass();
 const inWood=stage==='wood',layerName=passName[pass.id];
 document.body.toggleAttribute('data-highlight',!!branch||has&&!solo&&spotlight);
 for(const b of document.querySelectorAll('[data-stage]')){
   if(b.dataset.stage===(inWood?'wood':pass.id))b.setAttribute('aria-current','step');
   else b.removeAttribute('aria-current')
 }
 for(const key of ['whole','trunk','crown'])marked(key,frame===key);
 marked('zoom',frame==='zoom'&&has);marked('isolated',solo);
 marked('colors',colour);marked('black',!colour);
 marked('route',routeOn&&!solo);$('route').disabled=solo||!groups.length;
 $('isolated').textContent=solo?'Show tree':'Isolate';
 $('which').value=has?cluster.index:'';
 $('clear').disabled=!has&&!branch;
 for(const id of ['isolated','zoom'])$(id).disabled=!!branch||!groups.length;
 for(const id of ['prev','next','which'])$(id).disabled=!groups.length;
 $('single').disabled=!!branch||(!groups.length&&!inWood);
 $('structure').disabled=session.mass===0;
 $('mesh').textContent=has?cluster.mesh+' · '+twigs(cluster.cluster):'Full tree';
 $('status').textContent=has?cluster.mesh+' · '+layerName:countText(lookup.size,'cluster');
 $('titleInk').textContent=solo?layerName+' · Cluster':inWood?'Branch structure':stage==='end'?'Final sketch':pass.label;
 $('mode').textContent=solo?'Current layer only':routeOn&&!inWood?layerName+' · Orange marks the '+(has?'selection':'end'):colour?'Click a color to see the cluster ID':'Click a stroke to locate it in 3D';
 $('phaseReadout').textContent=has?layerName+' · Cluster '+(cluster.local+1)+' / '+pass.entries.length:stage==='end'?'Complete':pass.label;
 $('info').textContent=has?' · '+countText(cluster.full.length,'stroke')+(cluster.erased?' · '+countText(cluster.erased,'erasure'):''):
   stage==='end'?' · '+countText(lookup.size,'cluster')+' · '+countText(groups.length,'visit'):' · '+countText(pass.entries.length,'cluster');
 $('hint').textContent=solo?'Showing only this cluster in the current layer. Use the menu to see its strokes in other layers.':
   frame==='trunk'?'Select Branches for the full structure or Details to see which branches the leaves cover.':
   routeOn?'The green line tracks the drawing order. Cluster numbering restarts in each layer. Select Outline, Shading or Details to see each route.':
   run?'A solid dot shows the pen drawing. A hollow dot shows movement between strokes. Press Space to pause.':
   'Select a layer to see the sketch at that stroke count. Click a stroke to locate its cluster on the 3D model.';
 const end=solo?soloInk().length:total,now=solo?Math.min(end,Math.ceil(soloStep)):Math.ceil(position);
 $('play').textContent=run?'Pause':now>=end?'Replay':'Play';
 $('seek').max=end;$('seek').value=now;
 $('single').textContent=solo?'Redraw':inWood?'Play branches':has?'Play cluster':'First cluster';
 if(solo){
   $('steps').textContent=fmt(now)+' / '+fmt(end)+' strokes';
   $('seek').setAttribute('aria-valuetext',$('steps').textContent)
 }else showProgress();
 if(!inWood)modelState();
 if(branch){
   $('mesh').textContent=branch;
   $('status').textContent=branch.startsWith('Root')?'Trunk':branch;
   $('mode').textContent='Selected branch in orange';
   $('hint').textContent='Select Branches to see the full structure or Details to return to the finished tree.'
 }
}
function moveFrame(mode,reset=false){
 frame=mode;
 if(mode==='zoom'&&cluster){
   const [x,y,w,h]=cluster.box;
   view=[x+w*.5,y+h*.5,Math.max(38,1.24*w,1.24*h/.75)];pivot=cluster.depth
 }else if(mode==='whole'){view=[300,330,880];pivot=undefined}
 else if(mode==='trunk'){
   const [u,v,z]=session.focus||[.5,.69,2.7];
   view=[600*u,660*v,880/z];pivot=undefined
 }
 else if(mode==='crown'){view=crown;pivot=undefined}
 rendered=-1;
 if(reset)model?.reset();
 alignCamera();refresh();draw()
}
function stop(){
 if(timeline)cancelAnimationFrame(timeline);timeline=0;air=null;
 if(branch){branch=null;woodStep=-1}
}
function finishAll(){
 woodOnly=false;
 stop();position=total;cluster=null;solo=false;scope=null;spotlight=false;
 if(frame==='zoom')moveFrame('crown',true);else{refresh();draw()}
}
function choose(g,zoom=false){
 if(!g)return finishAll();
 woodOnly=false;
 stop();position=g.end;scope=null;cluster=g;soloStep=Infinity;spotlight=true;
 if(solo||zoom||frame==='zoom')moveFrame('zoom',zoom);
 else{refresh();draw()}
}
function jump(n,fromSlider=false){
 stop();solo=false;spotlight=false;
 position=Math.max(0,Math.min(total,n));
 if(position>=session.mass)woodOnly=false;
 
 if(!scope||position<scope.start||position>scope.end)scope=null;
 cluster=position===total?null:activeGroup(Math.ceil(position)-1);
 if(fromSlider&&frame==='zoom'&&(!scope||scope!==cluster))moveFrame('crown',true);
 else{refresh();draw()}
}
function tickFrom(start,end,only=null){
 const resume=air?.next===start?air.clock:null;
 stop();solo=false;scope=only;limit=end;position=start;cluster=only||activeGroup(Math.floor(start));
 spotlight=false;woodOnly=end===session.mass;
 if(frame==='zoom'&&!only)moveFrame('crown',true);
 const at=Math.floor(start);
 let virtual=resume??(at===start?times[at]:penDown[at]+(times[at+1]-penDown[at])*(start-at)),last=null;
 function tick(t){
   virtual+=last===null ? .01 : Math.min(120,t-last)*Number($('speed').value);last=t;
   if(virtual>=times[limit]){
     timeline=0;air=null;position=limit;cluster=only;scope=null;woodOnly=false;refresh();draw();return
   }
   let l=0,r=limit;
   while(r-l>1){const m=(r+l)>>1;if(times[m]<=virtual)l=m;else r=m}
   const before=phase();
   air=null;
   if(l>0&&virtual<penDown[l]){
      const u=(virtual-times[l])/(penDown[l]-times[l]),f=u*u*(3-2*u);
      const a=stops[l-1][1],b=stops[l][0];
      air={next:l,clock:virtual,xy:[a[0]+f*(b[0]-a[0]),a[1]+f*(b[1]-a[1])]};
      position=l
   }else{
      position=l+Math.max(.00001,(virtual-penDown[l])/(times[l+1]-penDown[l]));
   }
   const g=only||activeGroup(l);
   if(cluster!==g||before!==phase()){cluster=g;refresh()}
   else showProgress();
   draw();timeline=requestAnimationFrame(tick)
 }
 timeline=requestAnimationFrame(tick);refresh();draw()
}
function drawSolo(start=0){
 stop()
 let stamp=null;soloStep=start
 const n=soloInk().length
 function playFrame(t){
   soloStep=Math.min(n,soloStep+Math.min(96,t-(stamp??t-1))*Number($('speed').value)/128)
   stamp=t;draw()
   $('seek').value=Math.ceil(soloStep);$('steps').textContent=fmt(Math.ceil(soloStep))+' / '+fmt(n)
   if(soloStep>=n){timeline=0;refresh();return}
   timeline=requestAnimationFrame(playFrame)
 }
 timeline=requestAnimationFrame(playFrame);refresh();draw()
}
function setIsolatedStep(q){
 stop();soloStep=Math.min(soloInk().length,Math.max(0,q));refresh();draw()
}
function toggle(){
 if(solo){
   if(timeline){stop();refresh();return}
   drawSolo(soloStep>=soloInk().length?0:soloStep)
   return
 }
 if(timeline){const hold=air;stop();air=hold;refresh();draw();return}
 const start=position>=total?0:position;
 if(woodOnly&&start<session.mass)tickFrom(start,session.mass);
 else if(scope&&start<scope.end)tickFrom(start,scope.end,scope);
 else{
   if(!start)moveFrame(frame==='trunk'?'trunk':'whole',true);
   tickFrom(start,total)
 }
}
function single(){
 if(solo){drawSolo();return}
 if(phase()==='wood'){
   checkpoint(0);tickFrom(0,session.mass);return
 }

 stop();const g=cluster||chosenPass().entries[0]||groups[0];if(!g)return;
 cluster=g;solo=false;position=g.start;spotlight=false;moveFrame('zoom',true);
 tickFrom(g.start,g.end,g)
}
function checkpoint(step){
 woodOnly=false;
 stop();solo=false;cluster=null;spotlight=false;scope=null;position=step;
 moveFrame(frame==='trunk'?'trunk':'whole',true)
}
function pick(name){
 if(busy||solo)return;
 if(!name){if(branch||cluster)finishAll();return}
 const match=/^(?:Spray|Twigs)\.(\d+)$/.exec(name);
 if(match){
   const id=Number(match[1]),g=visitFor(id);
   if(g)return choose(g);
   if(!meshes.has(name)){
     stop();spotlight=false;scope=null;cluster=null;refresh();draw();
     $('hint').textContent='This cluster has no strokes at the current limit. Choose another cluster or raise the stroke limit.';
     return
   }

 }
 if(!meshes.has(name)&&!match){
   stop();cluster=null;spotlight=false;scope=null;refresh();draw();
   $('hint').textContent='This branch has no strokes. Select a drawn branch.';
   return
 }
 stop();position=Math.ceil(position);scope=null;cluster=null;spotlight=false;
 branch=name;woodStep=-1;refresh();draw()
}
function hit(x,y){
 if(solo||busy)return;
 const m=Math.floor(position);
 const match=[],isErased=new Map();
 for(let i=0;i<m;i++){
   const e=events[i],[l,t,r,b]=edges(e);
   if(x<l-7||x>r+7||y<t-7||y>b+7)continue;
   if(e.kind==='erase'){
     for(const id of e.targets){if(!isErased.has(id))isErased.set(id,[]);isErased.get(id).push(e)}
   }else match.push(i)
 }
 match.reverse();
 for(const radius of [0,.5,1.1,2.2,4,6]){
   for(const i of match){
     const e=events[i];
     for(let j=0;j<(radius?16:1);j++){
       const a=x+radius*Math.cos(j*Math.PI/8),b=y+radius*Math.sin(j*Math.PI/8);
       if(!probe.isPointInPath(shape(e),a,b)||isErased.get(i)?.some(o=>probe.isPointInPath(shape(o),a,b)))continue;
       if(visits[i])choose(visits[i]);else pick(e.mesh);
       return
     }
   }
 }
 if(branch||cluster)finishAll()
}
let gesture=null,panFrame=0;
function panRefresh(){
 cancelAnimationFrame(panFrame);
 panFrame=requestAnimationFrame(()=>{if(!busy)moveFrame('custom')})
}
for(const canvas of [paper,$('model')]){
 canvas.addEventListener('pointerdown',e=>{
   if(busy||!e.isPrimary||e.button!==0||canvas!==paper&&!e.shiftKey)return;
   canvas.setPointerCapture(e.pointerId);gesture={id:e.pointerId,x:e.clientX,y:e.clientY,v:view,moved:false}
 });
 canvas.addEventListener('pointermove',e=>{
   if(!gesture||gesture.id!==e.pointerId)return;
   const dx=e.clientX-gesture.x,dy=e.clientY-gesture.y;
   if(!gesture.moved&&Math.hypot(dx,dy)<4)return;
   gesture.moved=true;
   const [x,y,w]=gesture.v,s=w/canvas.clientWidth;
   view=[x-dx*s,y-dy*s,w];panRefresh()
 });
 canvas.addEventListener('pointerup',e=>{
   if(!gesture||gesture.id!==e.pointerId)return;
   const b=canvas.getBoundingClientRect(),[x,y,w]=view;
   if(!gesture.moved&&canvas===paper)hit(x+(e.clientX-b.left-b.width/2)*w/b.width,y+(e.clientY-b.top-b.height/2)*w/b.width);
   gesture=null
 });
 canvas.addEventListener('pointercancel',()=>{gesture=null});
 canvas.addEventListener('wheel',e=>{
   if(busy)return;
   e.preventDefault();
   const b=canvas.getBoundingClientRect(),[x,y,w]=view,n=Math.max(28,Math.min(1200,w*Math.exp(.00135*e.deltaY)));
   view=[x+(e.clientX-b.left-b.width/2)*(w-n)/b.width,y+(e.clientY-b.top-b.height/2)*(w-n)/b.width,n];
   panRefresh()
 },{passive:false})
}
$('which').onchange=()=>choose(groups[Number($('which').value)]);
$('prev').onclick=()=>choose(cluster?groups[(cluster.index+groups.length-1)%groups.length]:chosenPass().entries.at(-1)||groups.at(-1));
$('next').onclick=()=>choose(cluster?groups[(cluster.index+1)%groups.length]:chosenPass().entries[0]||groups[0]);
$('clear').onclick=finishAll;
$('zoom').onclick=()=>choose(cluster||chosenPass().entries[0]||groups[0],true);
$('isolated').onclick=()=>{
 const g=cluster||chosenPass().entries[0]||groups[0];
 if(!g?.full?.length){$('hint').textContent='This visit only erases hidden strokes. Select Play cluster to see the changes.';return}
 solo=!solo;choose(g,true)
};
for(const id of ['whole','trunk','crown'])$(id).onclick=()=>{
 if(branch||solo||spotlight)finishAll();
 moveFrame(id,true)
};
$('align').onclick=()=>model?.reset();
for(const k of ['black','colors'])$(k).onclick=()=>{colour=k==='colors';rendered=-1;refresh();draw()};
$('play').onclick=toggle;
$('single').onclick=single;
$('route').onclick=()=>{routeOn=!routeOn;refresh();draw()};
$('structure').onclick=()=>checkpoint(session.mass);
for(const [key,id] of Object.entries(passButton))$(id).onclick=()=>{
 if(frame==='trunk')frame='whole';
 checkpoint(passes.get(key).end)
};
$('seek').oninput=()=>solo?setIsolatedStep(+$('seek').value):jump(+$('seek').value,true);
document.addEventListener('keydown',e=>{
 if(busy||e.target.matches('input,select,#model')||e.altKey||e.metaKey||e.ctrlKey)return;
 if(e.target.matches('button')&&e.key===' '&&!timeline&&!['play','single'].includes(e.target.id))return;
 if(solo&&['ArrowLeft','ArrowRight'].includes(e.key)){
   e.preventDefault();setIsolatedStep(Math.ceil(Math.min(soloStep,soloInk().length))+(e.key==='ArrowLeft'?-1:1));return
 }
 const fn={ArrowLeft:()=>jump(Math.ceil(position)-1,true),ArrowRight:()=>jump(Math.floor(position)+1,true),' ':toggle,Escape:finishAll}[e.key];
 if(fn){e.preventDefault();fn()}
});
document.addEventListener('visibilitychange',()=>{if(document.hidden&&timeline)toggle()});
async function decode(key){
  const raw=atob($('ink-'+key).textContent),bytes=new Uint8Array(raw.length);
  for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);
  const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
  const session=await new Response(stream).json();
  if(session.indexImage){
    const ids=new Image();ids.src=session.indexImage;delete session.indexImage;
    try{await ids.decode();indexImage=ids}catch(err){console.warn(err)}
  }
  $('ink-'+key).remove();
  return session;
}
function initialBudget(){
 const key=location.hash.slice(1);
 return choices.some(b=>b.dataset.budget===key)?key:choices.some(b=>b.dataset.budget==='100')?'100':choices[0].dataset.budget;
}
async function load(key=initialBudget()){
 if(!busy&&key===activeBudget)return;
 const treeName=decodeURIComponent(location.pathname.split('/').at(-2));
 const query=new URLSearchParams({tree:treeName,budget:key});
 $('home').href='../../index.html?'+query+'#order';
 $('compare').href='../../compare-12.5.html?'+query;
 const seq=++loadNumber;
 stop();busy=true;gesture=null;cancelAnimationFrame(panFrame);
 $('controls').inert=true;
 $('loading').hidden=false;$('loading').textContent='Loading strokes…';
 for(const b of choices)b.setAttribute('aria-pressed',String(b.dataset.budget===key));
 $('inkCount').textContent='Reading strokes…';
 try {
  if(!records.has(key))records.set(key,decode(key));
  const data=await records.get(key);
  if(seq!==loadNumber)return;
  activeBudget=key;
  session=data;
  events=session.events;groups=session.groups;total=events.length;
  soloStep=Infinity;cluster=null;solo=false;scope=null;spotlight=false;woodOnly=false;
  meshes.clear();
  for(const e of events)if(e.kind==='draw')meshes.add(e.mesh);
  const counter=document.createElement('strong');
  counter.textContent=fmt(session.draws);
  $('inkCount').replaceChildren(counter,session.draws===1?' stroke':' strokes');
  $('speed').value=unlimited()?'36':total>1650?'12':total>680?'4':total>240?'2':'1';
  const x=Math.min(...groups.map(g=>g.box[0])),y=Math.min(...groups.map(g=>g.box[1]));
  const r=Math.max(...groups.map(g=>g.box[0]+g.box[2])),b=Math.max(...groups.map(g=>g.box[1]+g.box[3]));
  crown=groups.length?[(x+r)/2,(y+b)/2,Math.max(r-x,(b-y)/.75)*1.07]:[300,250,665];
  session.erases??=events.filter(e=>e.kind==='erase').length;
  session.draws??=total-session.erases;
  lookup=new Map();palette=new Map();visits=new Array(total);drawCount=[0];
  passes=new Map();
  $('which').innerHTML='<option disabled value="">Layer and cluster</option>';
  for(const pass of session.layers){
    const section=document.createElement('optgroup');
    section.label=pass.label;
    $('which').append(section);
    passes.set(pass.id,{...pass,entries:[],section});
    const button=$(passButton[pass.id]);
    const n=document.createElement('span');
    n.textContent=fmt(pass.drawEnd);
    button.replaceChildren(passName[pass.id],n);
    button.title='Show the sketch after '+pass.label+' · '+countText(pass.drawEnd,'stroke');
    button.disabled=pass.end===pass.start
  }
  groups.forEach((g,i)=>{
    const pass=passes.get(g.layer);
    g.index=i;g.local=pass.entries.length;pass.entries.push(g);
    if(!lookup.has(g.cluster))lookup.set(g.cluster,[]);
    lookup.get(g.cluster).push(g);
    visits.fill(g,g.start,g.end);
    g.full=events.slice(g.start,g.end).filter(e=>e.kind==='draw');
    const text=passName[g.layer]+' '+(g.local+1)+' · '+g.mesh;
    pass.section.append(new Option(text,String(i)));
    g.color||='#526952';const hex=parseInt(g.color.slice(1),16);
    palette.set(g.mesh,[(hex>>16)/255,((hex>>8)&255)/255,(hex&255)/255])
  });
  times=[0];stops=[];penDown=[];let clock=0;
  for(let i=0;i<events.length;i++){
    const e=events[i],[l,t,r,b]=edges(e),span=Math.hypot(r-l,b-t);
    const pair=endPoints(e.d);stops.push(pair);
    const distance=i?Math.hypot(pair[0][0]-stops[i-1][1][0],pair[0][1]-stops[i-1][1][1]):0;
    drawCount.push(drawCount[i]+(e.kind==='draw'?1:0));
    const newGroup=visits[i]?.start===i;
    // Pen-up travel is shown without adding a stroke or moving the camera.
    const crossing=i&&events[i-1].layer!==e.layer?(unlimited()?18000:650*Number($('speed').value)):i===session.mass?275:newGroup?81:0;
    const flight=i?Math.min(290,24+distance*1.45):0;
    clock+=crossing+(unlimited()?flight*.25:flight);
    penDown.push(clock);
    const rate=unlimited()?(i<session.structure?117:i<session.mass?24:43):(i<session.mass?240:129);
    clock+=(e.kind==='erase'?150:rate)+Math.min(620,span*(i<session.structure?1.7:unlimited() ? .5 : 1.52));
    times.push(clock)
  }
  $('seek').max=total;position=total;rendered=-1;
  $('steps').title=session.erases?'Playback includes erasing. Only strokes count toward the total.':'Current and total strokes';
  busy=false;moveFrame('whole',true);
  $('loading').hidden=true;$('controls').inert=false;
  if(!boot)boot=start();
  await boot;
 }catch(err){
   if(seq!==loadNumber)return;
   records.delete(key);console.error(err);$('loading').textContent='Could not load the drawing. Use a browser that supports gzip decompression.';
   $('inkCount').textContent='Data unavailable'
 }
}
async function start(){
 const scene=$('scene').textContent;$('scene').remove();
 try{
   model=await createTreeModel($('model'),scene,pick,updateAngle,session);
   alignCamera();modelState();$('load3d').hidden=true
 }catch(err){console.warn(err);$('load3d').textContent='WebGL 2 is required for the 3D model. You can still explore and replay the sketch.';$('align').disabled=true}
}
for(const button of choices)button.onclick=()=>{
 const key=button.dataset.budget;
 if(location.hash!=='#'+key)location.hash=key;
 else load(key)
};
window.addEventListener('hashchange',()=>load());
load();
