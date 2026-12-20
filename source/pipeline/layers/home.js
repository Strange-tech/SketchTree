const inspector=(()=>{
const panel=$('order'),seek=$('routeSeek'),play=$('routePlay'),reference=$('reference');
const stages={outline:'Outline',tone:'Shading',detail:'Details'};
const refNames={input:'Photo',render:'Front view',light:'Lighting',depth:'Depth map'};
let view='input',zoomed=false,ready='',token=0,source=null,total=0,stops=[],draw=null,cursor=0,anim=0;
const tools=['routePlay','stepBack','stepAhead','routeReset','routeSeek'];
const ctx=id=>$(id).getContext('2d');
const tip=ctx('tip'),ink=ctx('ink'),wood=ctx('maskWood');
ink.setTransform(2,0,0,2,0,0);tip.setTransform(2,0,0,2,0,0);

function setReference(k){
 view=k;
 const item=items[specimen];
 reference.src=item[k];reference.alt=item.name+' · '+refNames[k];
 for(const b of panel.querySelectorAll('[data-kind]'))b.setAttribute('aria-pressed',b.dataset.kind===k);
 $('refLabel').textContent=k==='input'?item.w+' × '+item.h+' px':refNames[k]+' · Orthographic view';
}
function resize(x,y){
 zoomed=x!==undefined;
 panel.classList.toggle('zoomed',zoomed);
 const offset=v=>Math.max(0,Math.min(1,v*2-.5))*100;
 for(const el of panel.querySelectorAll('.lens'))
  el.style.transform=zoomed?'translate(-'+offset(x)+'%,-'+offset(y)+'%) scale(2)':'none';
 $('syncZoom').textContent=zoomed?'Reset zoom':'Zoom both';
}
for(const el of panel.querySelectorAll('.lens'))el.onclick=e=>{
 const r=el.getBoundingClientRect();
 if(zoomed)resize();else resize((e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height)
};
$('syncZoom').onclick=()=>zoomed?resize():resize(.5,.4);
for(const b of panel.querySelectorAll('[data-kind]'))b.onclick=()=>setReference(b.dataset.kind);

function buildRenderer(d){
 const rows=d.after,plan=erasePlan(d);
 const targets=plan.sets.map(g=>{
  const c=document.createElement('canvas');c.width=2*(g.x1-g.x);c.height=2*(g.y1-g.y);
  const t=c.getContext('2d');t.setTransform(2,0,0,2,-2*g.x,-2*g.y);return t
 });
 const erasers=d.erasures.map((e,i)=>({at:e.after,g:plan.byErase[i],p:e.path,a:e.a})).sort((a,b)=>a.at-b.at);
 const cached=new Array(rows.length);
 let done=-1,erased=0;
 function paint(t){
  const n=Math.floor(t),fraction=t-n;
  let dirty=false;
  if(n<done||done<0){
   ink.clearRect(0,0,600,660);wood.clearRect(0,0,1200,1320);
   for(const c of targets)c.clearRect(0,0,600,660);
   done=erased=0;
  }
  for(;done<n;done++){
   const r=rows[done],g=plan.lookup.get(r[5]),c=g?targets[g.i]:ink;
   if(g)dirty=true;
   c.globalAlpha=r[7];c.fill(cached[done]??=new Path2D(r[6]));
  }
  while(erased<erasers.length&&erasers[erased].at<=n){
   const e=erasers[erased++];
   for(const j of e.g){
    const c=targets[j];c.globalCompositeOperation='destination-out';
    c.globalAlpha=e.a;c.fill(e.p);c.globalCompositeOperation='source-over';
   }
   dirty=true;
  }
  if(dirty){
   wood.clearRect(0,0,1200,1320);
   for(const g of plan.sets)wood.drawImage(targets[g.i].canvas,2*g.x,2*g.y);
  }
  tip.clearRect(0,0,600,660);
  const idx=fraction?n:n-1;
  const r=rows[idx],cl=r?.[4];
  let pos=r?[r[2],r[3]]:null;
  if(fraction&&r){
    const part=partialStroke(r[6],fraction);
    pos=part.pos;tip.globalAlpha=r[7];tip.fillStyle='black';
    tip.fill(new Path2D(part.d));tip.globalAlpha=1;
  }
  if($('routeTrace').checked&&idx>0){
   tip.save();tip.lineWidth=2;tip.strokeStyle='#ac592b';tip.fillStyle='#ac592b';
   for(let j=Math.max(1,idx-5);j<=idx;j++){
    const a=rows[j-1],b=rows[j];tip.globalAlpha=.86-(idx-j)*.125;
    tip.setLineDash([5,4]);tip.beginPath();tip.moveTo(a[2],a[3]);tip.lineTo(b[0],b[1]);tip.stroke();
    tip.setLineDash([]);tip.beginPath();tip.arc(b[0],b[1],3,0,Math.PI*2);tip.fill()
   }
   tip.restore()
  }
  if(pos&&$('showNib').checked&&n<total){
   tip.save();tip.fillStyle='#08745a';tip.globalAlpha=.19;
   tip.beginPath();tip.arc(...pos,15,0,Math.PI*2);tip.fill();
   tip.globalAlpha=1;tip.beginPath();tip.arc(...pos,6,0,Math.PI*2);tip.fill();
   tip.strokeStyle='white';tip.lineWidth=2;tip.stroke();tip.restore()
  }
  const which=d.layers.findIndex(l=>t<=l.drawEnd);
  stops.forEach((btn,i)=>btn.setAttribute('aria-pressed',String(i===which)));
  $('phase').textContent=!t?'Ready':n===total?'Finished':t<=d.crownStart?'Branches':d.layers[which].label;
  $('spray').textContent=n===total||!t?fmt(d.clusterCount)+' leaf clusters':cl==null?'Stroke '+fmt(idx+1):'Cluster '+String(cl).padStart(3,'0');
 }
 return paint
}
function set(t){
 if(!draw)return;
 cursor=Math.min(total,Math.max(0,t));draw(cursor);
 const n=Math.floor(cursor);seek.value=n;
 seek.style.setProperty('--done',100*cursor/total+'%');
 $('stepBack').disabled=$('routeReset').disabled=!cursor;
 $('stepAhead').disabled=n===total;
 $('penCount').innerHTML='<strong>'+fmt(n)+'</strong> / '+fmt(total)+' strokes';
}
function state(){
 play.setAttribute('aria-pressed',String(!!anim));
 play.querySelector('span').textContent=anim?'Pause':cursor===total||!cursor?'Play':'Resume';
 play.querySelector('path').setAttribute('d',anim?'M4 3H9V17H4ZM12 3H17V17H12Z':'M4 2 17 10 4 18Z');
}
function stop(){cancelAnimationFrame(anim);anim=0;state()}
function go(t){stop();set(t);state()}
function toggle(){
 if(!draw)return;
 if(anim){stop();return}
 if(cursor===total)set(0);
 let last=performance.now(),hold=0;
 const duration=total<=100?25000:total<=500?39000:total<=1000?54000:90000;
 const tick=now=>{
   const dt=Math.min(120,Math.max(0,now-last));last=now;
   if(now>=hold){
    let next=cursor+(dt/duration)*total*Number($('playRate').value);
    const stopAt=stops.find(b=>cursor<+b.dataset.end&&next>=+b.dataset.end);
    if(stopAt){next=+stopAt.dataset.end;hold=now+760}
    set(next)
   }
   if(cursor>=total)stop();else anim=requestAnimationFrame(tick);
 };
 anim=requestAnimationFrame(tick);state()
}
function fail(){
 $('waiting').hidden=false;$('waiting').textContent='Unable to load the strokes. Check the drawing file.';
 panel.dataset.ready='error';
}
window.SketchTreeMotion=d=>{
 if(Number(document.currentScript?.dataset.load)!==token)return;
 const row=variant(specimen);
 try{
  if(d.name!==row.id||d.limit!==selected||d.after.length!==row.strokes||d.layers.length!==3)throw Error('Wrong trajectory');
  for(const l of d.layers)l.label=stages[l.id];
  total=row.strokes;seek.max=total;d.clusterCount=row.clusters;d.before=null;
  stops=d.layers.map((l,i)=>{
   const b=node('button');b.dataset.end=l.drawEnd;
   b.append(node('b','',String(i+1).padStart(2,'0')),node('strong','',l.label),node('span','','Stroke '+fmt(l.drawEnd)));
   b.title='Jump to the end of '+l.label;b.onclick=()=>go(l.drawEnd);return b;
  });
  $('passStops').replaceChildren(...stops);
  draw=buildRenderer(d);tools.forEach(id=>$(id).disabled=false);
  const start=firstSeek;firstSeek=null;
  go(start??total);
  $('waiting').hidden=true;ready=row.motion;panel.dataset.ready='true'
 }catch(e){console.error(e);fail()}
};
function show(){
 const row=variant(specimen);
 $('orderSample').value=specimen;$('specNum').textContent=(specimen+1)+' / '+items.length;
 for(const b of $('orderCaps').children)b.setAttribute('aria-pressed',b.dataset.limit===selected);
 if(ready===row.motion)return;
 stop();resize();setReference(view);
 const params=new URLSearchParams({tree:row.id,budget:selected});
 $('toSvg').href=row.svg;
 $('toReplay').href=row.replay;
 $('versionLink').href='compare-12.5.html?'+params;
 $('demoLink').href=selected==='100'?'results-v12.5/comparison-100.mp4':'results-v12.5/comparison.mp4';
 $('demoLink').textContent=(selected==='100'?'100':'1,000')+'-stroke demo ↗';
 panel.dataset.ready='false';ready='';draw=null;total=0;cursor=0;
 $('waiting').hidden=false;$('waiting').textContent='Loading strokes…';
 $('phase').textContent='Loading';$('spray').textContent='';
 $('passStops').replaceChildren();
 tools.forEach(id=>$(id).disabled=true);
 ink.clearRect(0,0,600,660);wood.clearRect(0,0,1200,1320);tip.clearRect(0,0,600,660);
 if(source)source.remove();
 source=node('script');source.src=row.motion;source.dataset.load=++token;
 source.onerror=e=>{if(e.target===source)fail()};document.body.append(source)
}
function change(i,k=selected){
 specimen=(i+items.length)%items.length;selected=k;
 show()
}
items.forEach((r,i)=>{const opt=node('option','',r.name);opt.value=i;$('orderSample').append(opt)});
for(const k of caps){
 const b=node('button','',k==='unlimited'?'Unlimited':fmt(+k));b.setAttribute('aria-label',label(k));b.dataset.limit=k;b.onclick=()=>change(specimen,k);$('orderCaps').append(b)
}
$('orderSample').onchange=e=>change(+e.target.value);
$('orderPrev').onclick=()=>change(specimen-1);
$('orderNext').onclick=()=>change(specimen+1);
$('routeReset').onclick=()=>go(0);
$('stepBack').onclick=()=>go(Math.ceil(cursor)-1);
$('stepAhead').onclick=()=>go(Math.floor(cursor)+1);
seek.oninput=()=>go(+seek.value);
$('routeTrace').onchange=$('showNib').onchange=()=>set(cursor);
play.onclick=toggle;
document.addEventListener('keydown',e=>{
 if(panel.hidden||$('detail').open||e.altKey||e.ctrlKey||e.metaKey||e.target.matches('input,select,button,a'))return;
 if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();go(Math.floor(cursor)+(e.key==='ArrowRight'?1:-1))}
 if(e.key===' '){e.preventDefault();toggle()}
 if(e.key==='Escape')resize()
});
window.addEventListener('pagehide',stop);
return {show,stop}
})();
