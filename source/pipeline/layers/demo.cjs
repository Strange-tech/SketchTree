#!/usr/bin/env node
/** Export a 30-second, silent comparison at synchronized pen counts. */
'use strict';
const path=require('node:path'),{spawn}=require('node:child_process'),{once}=require('node:events');
const {chromium,browserOptions,openPage}=require('./checkgallery.cjs');

function prepareFilm(){
 if(![100,1000].includes(total)||data.layers.length!==3)throw Error('Expected the 100- or 1,000-stroke example');
 const canvas=document.createElement('canvas');canvas.width=1920;canvas.height=1080;
 const c=canvas.getContext('2d',{alpha:false});
 const ink='#183930',green='#086453',muted='#516960',line='#d6dfd8',paper='#f4f6f1';
 const boardW=900;
 const stages=data.layers, layerByOldIndex=new Array(total);
 for(let k=0;k<3;k++)for(let i=stages[k].drawStart;i<stages[k].drawEnd;i++){
  layerByOldIndex[data.after[i][5]]=k
 }
 const sides=[
  {x:46,label:'V12',title:'By cluster',note:'Finish one cluster before moving to its neighbor.',accent:'#a55028',tint:'#faece1',rows:data.before},
  {x:974,label:'V12.5',title:'By layer',note:'Outline all clusters, then add shading and detail.',accent:'#007363',tint:'#dff1eb',rows:data.after}
 ];
 for(const [j,s] of sides.entries()){
  s.source=document.querySelector((j?'.right':'.left')+' .ink');
  s.counts=[[0,0,0]];
  for(let i=0;i<total;i++){
   const next=s.counts[i].slice();next[layerByOldIndex[j?s.rows[i][5]:i]]++;s.counts.push(next)
  }
 }
 function label(text,x,y,size,color=ink,bold=false,align='left',font='Arial,sans-serif'){
  c.font=(bold?'bold ':'')+size+'px '+font;
  c.textAlign=align;c.textBaseline='middle';c.fillStyle=color;c.fillText(text,x,y)
 }
 function rect(x,y,w,h,r,fill){
  if(w<=0)return;
  c.fillStyle=fill;c.beginPath();c.roundRect(x,y,w,h,r);c.fill()
 }
 function dot(x,y,r,fill,edge){
  c.fillStyle=fill;c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fill();
  if(edge){c.strokeStyle=edge;c.lineWidth=2;c.stroke()}
 }
 function panel(s,n,phase,opacity){
  const {x,rows,accent,tint}=s;
  rect(x,108,boardW,854,18,'#fff');
  rect(x+28,131,93,40,8,tint);
  label(s.label,x+74,152,24,accent,true,'center');
  label(s.title,x+140,152,30,ink,true);
  label(s.note,x+boardW-28,152,21,muted,false,'right');
  rect(x+26,193,boardW-52,1,0,line);
  c.save();c.translate(x+boardW/2,544);c.scale(1.05,1.05);c.translate(-300,-330);
  c.drawImage(s.source,0,0,600,660);
  if(n&&opacity){
   for(let i=Math.max(0,n-5);i<n;i++){
    c.globalAlpha=opacity*(1-(n-i-1)*.195);c.fillStyle=accent;c.fill(rows[i][6]);
   }
   const [, ,px,py]=rows[n-1];
   c.globalAlpha=opacity*.2;dot(px,py,16,accent);
   c.globalAlpha=opacity;dot(px,py,6.5,accent,'#fff')
  }
  c.restore();
  rect(x+26,889,boardW-52,1,0,line);
  const id=n?rows[n-1][4]:null;
  const status=!n?'Ready':n===total?'Complete':id==null||id<0?'Branches':'Cluster '+String(id).padStart(3,'0');
  dot(x+36,924,5,accent);label(status,x+54,925,22,accent,true);
  const denom=stages[phase].drawEnd-stages[phase].drawStart;
  const num=s.counts[n][phase];
  const noun=['Outline','Shading','Detail'][phase];
  label(noun+' strokes',x+386,925,21,muted);
  rect(x+566,920,170,9,5,'#e4eae6');rect(x+566,920,170*num/denom,9,5,accent);
  label(num+' / '+denom,x+boardW-28,925,22,accent,true,'right')
 }
 const cues=total===100?[
  [0,150,0,data.crownStart,0],
  [150,290,data.crownStart,stages[0].drawEnd,0],
  [290,330,stages[0].drawEnd,stages[0].drawEnd,0],
  [330,510,stages[0].drawEnd,stages[1].drawEnd,1],
  [510,550,stages[1].drawEnd,stages[1].drawEnd,1],
  [550,664,stages[1].drawEnd,total,2],
  [664,720,total,total,2]
 ]:[
  [0,74,0,data.crownStart,0],
  [74,208,data.crownStart,stages[0].drawEnd,0],
  [208,248,stages[0].drawEnd,stages[0].drawEnd,0],
  [248,413,stages[0].drawEnd,stages[1].drawEnd,1],
  [413,452,stages[1].drawEnd,stages[1].drawEnd,1],
  [452,666,stages[1].drawEnd,total,2],
  [666,720,total,total,2]
 ];
 tips.checked=false;go(0);
 window.captureFrame=i=>{
  const [a,b,u,v,k]=cues.find(([a,b])=>a<=i&&i<b);
  const n=Math.round(u+(v-u)*(i-a)/(b-a));
  seek(n);
  rect(0,0,1920,1080,0,paper);
  label('SketchTree',46,56,47,green,true,'left','Georgia,serif');
  rect(349,35,2,42,0,'#b4c7bc');
  label('Drawing sequence comparison',377,57,32,ink,true);
  label(tree.file,1874,58,25,muted,false,'right');
  for(const s of sides)panel(s,n,k,u===v?Math.max(0,1-(i-a)/8):1);
  for(const [j,l] of stages.entries()){
   const x=47+j*509,active=j===k,passed=j<k;
   const ratio=Math.max(0,Math.min(1,(n-l.drawStart)/(l.drawEnd-l.drawStart)));
   label('0'+(j+1)+'   '+l.label,x,1007,24,active?green:muted,active);
   label(fmt(l.drawEnd)+' strokes',x+461,1008,20,muted,false,'right');
   rect(x,1033,461,7,4,'#d5dfd8');rect(x,1033,461*ratio,7,4,active||passed?green:muted)
  }
  label(fmt(n),1654,1018,39,ink,true,'right');
  label('/ '+fmt(total)+' strokes',1667,1019,25,muted);
  return canvas.toDataURL('image/jpeg',.97).split(',')[1]
 }
 return {sample:tree.id,ends:stages.map(l=>l.drawEnd)}
}

async function render(root){
 const browser=await chromium.launch(browserOptions());
 let ff;
 try{
  const {page,errors}=await openPage(browser,root);
  const sparse=process.argv[3]==='100';
  if(sparse){
   await page.click('[data-cap="100"]');
   await page.waitForFunction(()=>document.documentElement.dataset.ready.endsWith('/100'));
  }
  const status=await page.evaluate(prepareFilm);
  const output=path.join(root,'results-v12.5',sparse?'comparison-100.mp4':'comparison.mp4');
  ff=spawn(process.env.FFMPEG||'ffmpeg',[
    '-hide_banner','-loglevel','error','-y','-f','image2pipe','-framerate','24','-vcodec','mjpeg','-i','-',
    '-an','-c:v','libx264','-preset','fast','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',output
  ],{stdio:['pipe','ignore','inherit'],windowsHide:true});
  const done=once(ff,'close');
  for(let i=0;i<720;i++){
   if(i%180===0)console.log('frame',i);
   const frame=await page.evaluate(i=>window.captureFrame(i),i);
   if(!ff.stdin.write(Buffer.from(frame,'base64')))await once(ff.stdin,'drain')
  }
  ff.stdin.end();const [code]=await done;
  if(code!==0)throw Error('Video encoder exited with code '+code);
  if(errors.length)throw Error(errors.join('\n'));
  console.log(JSON.stringify({...status,output,frames:720,fps:24,seconds:30}))
 }finally{if(ff&&ff.exitCode===null)ff.kill();await browser.close()}
}
module.exports={prepareFilm};
if(require.main===module)render(path.resolve(process.argv[2]||path.join(__dirname,'../..'))).catch(e=>{console.error(e);process.exitCode=1});
