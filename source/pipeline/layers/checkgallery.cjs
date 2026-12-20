#!/usr/bin/env node
/** Offline gallery checks and an aligned, two-row contact sheet. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {pathToFileURL,fileURLToPath}=require('node:url');
const assert=require('node:assert/strict');
const {chromium}=require('playwright');

function browserOptions(){
 if(process.env.CHROME_PATH)return {executablePath:process.env.CHROME_PATH};
 if(fs.existsSync(chromium.executablePath()))return {};
 const folder=path.join(os.homedir(),'.cache','puppeteer','chrome');
 if(fs.existsSync(folder))for(const version of fs.readdirSync(folder).reverse()){
  const bin=path.join(folder,version,'chrome-win64','chrome.exe');if(fs.existsSync(bin))return {executablePath:bin}
 }
 return {channel:'chrome'}
}
async function openPage(browser,root){
 const page=await browser.newPage({viewport:{width:1500,height:1060},offline:true});
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 page.on('requestfailed',r=>{if(!r.failure()?.errorText.includes('ABORTED'))errors.push(r.url())});
 page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push(r.url())});
 await page.goto(pathToFileURL(path.join(root,'compare-12.5.html')).href);
 await page.waitForFunction(()=>!!document.documentElement.dataset.ready);
 await page.evaluate(()=>document.fonts.ready);
 return {page,errors}
}
function stageSheet(){
 const c=document.createElement('canvas');c.width=2180;c.height=1660;
 const ctx=c.getContext('2d',{alpha:false});
 const ink='#142e29',muted='#506761',teal='#086453',rust='#a55028',bg='#f4f6f1';
 function label(text,x,y,size,color=ink,bold=false,align='left',font='Arial,sans-serif'){
  ctx.font=(bold?'bold ':'')+size+'px '+font;
  ctx.textAlign=align;ctx.textBaseline='middle';ctx.fillStyle=color;ctx.fillText(text,x,y)
 }
 function rect(x,y,w,h,rad,fill){
  ctx.fillStyle=fill;ctx.beginPath();ctx.roundRect(x,y,w,h,rad);ctx.fill()
 }
 function line(x,y,w,h,color='#c5d3cb'){ctx.fillStyle=color;ctx.fillRect(x,y,w,h)}
 rect(0,0,c.width,c.height,0,bg);
 label('SketchTree',50,66,53,teal,true,'left','Georgia,serif');
 line(392,41,2,51);
 label('Progress at matched stroke counts',423,68,36,ink,true);
 label(tree.file+'    /    '+fmt(total)+' strokes',2126,67,29,muted,false,'right');
 line(50,120,2080,2);
 const cols=[250,884,1518],rows=[212,915],sides=['left','right'];
 const old=position;
 for(const [i,l] of data.layers.entries()){
  const x=cols[i];
  label('0'+(i+1),x+12,168,27,teal,true);
  label(l.label,x+70,168,30,ink,true);
  label(fmt(l.drawEnd)+' strokes',x+598,168,26,muted,false,'right');
  seek(l.drawEnd);
  for(const [j,side] of sides.entries()){
   const y=rows[j];
   rect(x,y,612,682,15,'#fff');
   for(const key of ['ink','wood']){
    const source=document.querySelector('.'+side+' .'+key);
    if(key==='ink'||source.style.display==='block')ctx.drawImage(source,x+6,y+11,600,660);
   }
  }
 }
 for(const [j,y] of rows.entries()){
  const accent=j===0?rust:teal;
  rect(51,y+282,50,5,2,accent);
  label(j===0?'V12':'V12.5',50,y+334,44,accent,true);
  label(j===0?'By cluster':'By layer',51,y+391,28,ink,true);
 }
 seek(old);
 return c.toDataURL('image/png').split(',')[1]
}
async function check(root){
 const output=path.join(root,'results-v12.5');
 const manifest=JSON.parse(fs.readFileSync(path.join(output,'manifest.json'),'utf8').replace(/^\uFEFF/,''));
 const browser=await chromium.launch(browserOptions());
 try{
  const {page,errors}=await openPage(browser,root);
  const ready=()=>page.evaluate(()=>document.documentElement.dataset.ready);
  const wait=key=>page.waitForFunction(k=>document.documentElement.dataset.ready===k,key);
  const initial=await page.evaluate(()=>({name:tree.id,cap,position,end:data.layers[0].drawEnd,trees:trees.length}));
  assert.equal(await page.locator('html').getAttribute('lang'),'en');
  assert.deepEqual(await page.locator('#stages strong').allTextContents(),['Outline','Shading','Details']);
  assert.equal(initial.position,initial.end);
  assert.equal(initial.cap,'1000');
  assert.equal(initial.trees,manifest.items.length);
  await page.screenshot({path:path.join(output,'comparison.png'),fullPage:true});
  const png=await page.evaluate(stageSheet);
  fs.writeFileSync(path.join(output,'stages.png'),Buffer.from(png,'base64'));
  const tests=[];
  for(const cap of ['1000','100','500','unlimited']){
   await page.click('[data-cap="'+cap+'"]');
   await wait(initial.name+'/'+cap);
   if(cap==='100')fs.writeFileSync(path.join(output,'stages-100.png'),Buffer.from(await page.evaluate(stageSheet),'base64'));
   const links=await page.evaluate(()=>[...document.querySelectorAll('a.replay, a.svg')].map(a=>a.href));
   for(const u of links)assert.ok(fs.existsSync(fileURLToPath(u)),'Link target missing '+u);
   for(const index of [2,0,1,2]){
    await page.locator('#stages button').nth(index).click();
    const state=await page.evaluate(i=>({
     n:position,end:data.layers[i].drawEnd,marker:Number(range.value),
     erased:boards.map(b=>b.erased),
     expected:['before','after'].map(key=>(data.erasures||[]).filter(e=>e[key]<=position).length)
    }),index);
    assert.equal(state.n,state.end);assert.equal(state.n,state.marker);assert.deepEqual(state.erased,state.expected);
   }
   const final=await page.evaluate(()=>{
    function composite(side){
     const c=document.createElement('canvas');c.width=1200;c.height=1320;
     const ctx=c.getContext('2d',{alpha:false});ctx.fillStyle='white';ctx.fillRect(0,0,c.width,c.height);
     ctx.drawImage(document.querySelector('.'+side+' .ink'),0,0);
     ctx.drawImage(document.querySelector('.'+side+' .wood'),0,0);
     return ctx.getImageData(0,0,c.width,c.height).data;
    }
    const a=composite('left'),b=composite('right');let diff=0,sum=0;
    for(let i=0;i<a.length;i+=4){diff+=Math.abs(a[i]-b[i]);sum+=255-b[i]}
    return {cap,total,mae:diff/(a.length/4),ink:sum,erasures:boards[1].erased}
   });
   assert.ok(final.ink>0&&final.mae<0.2,JSON.stringify(final));
   tests.push(final);
  }
  await page.click('[data-cap="100"]');await wait(initial.name+'/100');
  await page.click('#home');await page.click('#next');
  assert.equal(await page.inputValue('#range'),'1');
  await page.click('#play');await page.waitForFunction(()=>Number(document.querySelector('#range').value)>1);
  await page.click('#play');await page.click('#prev');
  await page.click('.panel.right .paper');assert.equal(await page.locator('.viewport.big').count(),2);
  await page.click('.panel.left .paper');assert.equal(await page.locator('.viewport.big').count(),0);
  await page.click('#tips');assert.equal(await page.isChecked('#tips'),false);
  await page.click('#trace');
  await page.locator('#stages button').last().click();
  assert.equal(await page.locator('.moves:visible').count(),2);
  const actual=await page.locator('.moves').allTextContents();
  const auditPath=path.join(output,'audit.json');
  if(fs.existsSync(auditPath)){
   const report=JSON.parse(fs.readFileSync(auditPath,'utf8')).items.find(r=>r.id===initial.name&&r.budget==='100');
   if(report)assert.deepEqual(actual,['before','after'].map(side=>'Avg. lift '+report.crown_draw_only[side].mean.toFixed(1)));
  }
  await page.click('#photo');await page.click('#close');
  if(manifest.items.length>1){
   const id=manifest.items.at(-1).id;await page.selectOption('#tree',id);await wait(id+'/100');
   assert.equal(await ready(),id+'/100')
  }
  await page.setViewportSize({width:390,height:820});
  assert.ok(await page.evaluate(()=>{
   const sel=document.querySelector('.source').getBoundingClientRect();
   return document.body.scrollWidth<=innerWidth&&sel.x>document.querySelector('h1').getBoundingClientRect().right&&
      [...document.querySelectorAll('.paper')].every(el=>el.clientWidth>145);
  }),'Narrow viewport has overlapping controls');
  await page.locator('#stages button').nth(2).click();
  assert.equal(await page.inputValue('#range'),'100');
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({trees:initial.trees,sample:initial.name,tests,mobile:true,offline:true}))
 }finally{await browser.close()}
}
module.exports={chromium,browserOptions,openPage,stageSheet};
if(require.main===module)check(path.resolve(process.argv[2]||path.join(__dirname,'../..'))).catch(e=>{console.error(e);process.exitCode=1});
