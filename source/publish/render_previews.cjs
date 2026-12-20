#!/usr/bin/env node
// Offline build for GitHub Pages. Use Node, Playwright Chromium and FFmpeg.
// Run after pack_3d.py. Each clip uses its own full stroke and erasure timeline.
'use strict';
const {chromium}=require('playwright');
const {spawn}=require('node:child_process');
const {once}=require('node:events');
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const root=path.resolve(process.argv[2]||path.join(__dirname,'../../docs'),'results-v12.5');
const caps=['unlimited','100','500','1000'];
const jobs=Number(process.env.JOBS||3);
if (!Number.isInteger(jobs)||jobs<1)throw new Error('JOBS must be a positive integer');
const FPS=30,drawingFrames=246,holdFrames=48;
function initTimeline(doc) {
 const canvas=(w,h)=>{
   const node=document.createElement('canvas');node.width=w;node.height=h;
   return node.getContext('2d',{willReadFrequently:true});
 };
 const ink=canvas(1200,1320),out=canvas(600,660);
 ink.scale(2,2);out.imageSmoothingEnabled=true;out.imageSmoothingQuality='high';
 const draws=[],erasures=[];
 for(const [i,e] of doc.events.entries()) {
   if(e.kind==='draw')draws.push([0,0,0,0,e.cluster,i,e.d,e.a]);
   else erasures.push({...e,after:draws.length});
 }
 const plan=erasePlan({after:draws,erasures});
 const masks=plan.sets.map(g=>{
   const ctx=canvas(2*(g.x1-g.x),2*(g.y1-g.y));
   ctx.setTransform(2,0,0,2,-2*g.x,-2*g.y);return ctx;
 });
 const wood=canvas(1200,1320),frame=canvas(1200,1320);
 let drawn=0, erased=0;
 // Normalize the duration of each pass, so even the large unbounded record
 // spends time on its scaffold and leaf silhouette before building the tones.
 const keys=[[0,0],[42,doc.mass],[88,doc.layers[0].drawEnd],[155,doc.layers[1].drawEnd],[246,draws.length]];
 window.frameAt=(f)=>{
   let k=1;while(f>keys[k][0])k++;
   const [a,u]=keys[k-1],[b,v]=keys[k];
   const t=f===b?v:u+(v-u)*((f-a)/(b-a));
   const n=Math.floor(t);
   let refresh=false;
   for(;drawn<n;drawn++){
     const row=draws[drawn],g=plan.lookup.get(row[5]);
     const ctx=g?masks[g.i]:ink;
     if(g)refresh=true;
     ctx.globalAlpha=row[7];ctx.fill(new Path2D(row[6]));
   }
   while(erased<erasures.length&&erasures[erased].after<=n){
     const e=erasures[erased];
     for(const i of plan.byErase[erased]){
       const ctx=masks[i];ctx.globalCompositeOperation='destination-out';ctx.globalAlpha=e.a;
       ctx.fill(e.path);ctx.globalCompositeOperation='source-over'
     }
     erased++;refresh=true;
   }
   if(refresh){
     wood.clearRect(0,0,1200,1320);
     for(const g of plan.sets)wood.drawImage(masks[g.i].canvas,2*g.x,2*g.y);
   }
   frame.fillStyle='white';frame.fillRect(0,0,1200,1320);
   frame.drawImage(ink.canvas,0,0);frame.drawImage(wood.canvas,0,0);
   if(n<t && n<draws.length){
     const r=draws[n],partial=partialStroke(r[6],t-n);
     frame.save();frame.scale(2,2);frame.fillStyle='black';frame.globalAlpha=r[7];
     frame.fill(new Path2D(partial.d));frame.restore()
   }
   out.drawImage(frame.canvas,0,0,600,660);
   if(f===246&&(drawn!==doc.draws||erased!==doc.erases))throw Error('Event mismatch');
   return out.canvas.toDataURL('image/png').split(',')[1]
 };
 return [draws.length,erasures.length]
}

async function render(browser,tree,cap) {
 const folder=path.join(root,tree);
 const doc=JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(folder,'3d','ink-'+cap+'.bin'))));
 if(doc.version!==12.5 || !doc.draws || (cap!=='unlimited' && doc.draws!==Number(cap)))throw Error('Unexpected stroke record');
 const slim={mass:doc.mass,draws:doc.draws,erases:doc.erases,layers:doc.layers,
   events:doc.events.map(({kind,cluster,d,a,targets})=>({kind,cluster,d,a,targets}))};
 const dest=path.join(folder,cap,'drawing.mp4');
 const p=await browser.newPage();
 try {
  await p.addScriptTag({path:path.join(__dirname,'../pipeline/layers/ribbons.js')});
  const totals=await p.evaluate(initTimeline,slim);
  const ff=spawn(process.env.FFMPEG||'ffmpeg',['-hide_banner','-loglevel','error','-y',
    '-framerate',String(FPS),'-f','image2pipe','-c:v','png','-i','-','-an',
    '-vf','tpad=stop_mode=clone:stop='+holdFrames,'-c:v','libx264','-threads','2',
    '-pix_fmt','yuv420p','-preset','fast','-crf','14','-g','300','-movflags','+faststart',dest],
    {stdio:['pipe','ignore','inherit'],windowsHide:true});
  const done=once(ff,'close');
  try{
   for(let f=1;f<=drawingFrames;f+=6){
    const frames=await p.evaluate(first=>Array.from({length:6},(_,j)=>window.frameAt(first+j)),f);
    for(const data of frames)if(!ff.stdin.write(Buffer.from(data,'base64')))await once(ff.stdin,'drain');
   }
  }finally{ff.stdin.end()}
  const [code]=await done;
  if(code!==0)throw Error('FFmpeg exited '+code);
  console.log(tree,cap,totals,fs.statSync(dest).size+' bytes');
 }finally{await p.close()}
}
(async()=>{
 const trees=fs.readdirSync(root).filter(k=>/^tree(?:_[0-9]+)?$/.test(k)&&fs.existsSync(path.join(root,k,'3d')));
 if(!trees.length)throw Error('No packed trees in '+root);
 const selected=process.argv.length>3 ? process.argv.slice(3) : trees;
 if(selected.some(id=>!trees.includes(id)))throw Error('Unknown tree in selection');
 const tasks=caps.flatMap(cap=>selected.map(tree=>[tree,cap]));
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||undefined});
 try{
  await Promise.all(Array.from({length:Math.min(tasks.length,jobs)},async()=>{
   while(tasks.length)await render(browser,...tasks.shift());
  }));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
