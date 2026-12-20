#!/usr/bin/env node
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium,browserOptions}=require('./checkgallery.cjs');
const {pathToFileURL}=require('node:url');
const root=path.resolve(process.argv[2]||path.join(__dirname,'../..')), out=path.join(root,'results-v12.5');
const folder=path.join(out,'site');
const home=process.argv[3]||pathToFileURL(path.join(root,'index.html')).href;
const read=name=>JSON.parse(fs.readFileSync(path.join(out,name),'utf8'));
async function main(){
 const manifest=read('manifest.json'),rows=manifest.items;
 const browser=await chromium.launch(browserOptions()),errors=[];
 fs.mkdirSync(folder,{recursive:true});
 const p=await browser.newPage({viewport:{width:1440,height:960},offline:home.startsWith('file:')});
 p.on('pageerror',e=>errors.push(e.message));
 p.on('requestfailed',r=>{if(!r.failure().errorText.includes('ABORTED'))errors.push(r.url())});
 p.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])});
 const ready=async()=>{
  await p.waitForSelector('#order[data-ready=true]',{timeout:17000});
  await p.evaluate(()=>document.getElementById('reference').decode());
 };
 const change=async(i,b)=>{
  await p.selectOption('#orderSample',String(i));
  await ready();
  await p.click('#orderCaps [data-limit="'+b+'"]');await ready();
 };
 try{
  await p.goto(home);
  await p.waitForSelector('#gallery .tile');
  assert.equal(await p.isVisible('#order'),false);
  assert.equal(await p.locator('nav a').count(),3);
  assert.equal(await p.locator('html').getAttribute('lang'),'en');
  await p.click('#orderTab');await ready();
  assert.equal(await p.getAttribute('#orderCaps [aria-pressed=true]','data-limit'),'1000');
  assert.equal(await p.locator('#orderSample option').count(),rows.length);
  assert.equal(await p.inputValue('#routeSeek'),'1000');
  const shot=name=>p.screenshot({path:path.join(folder,name+'.png'),fullPage:true});
  await shot('drawing');
  for(const key of ['render','depth','light','input']){
   await p.click('[data-kind="'+key+'"]');await ready();
   assert.equal(await p.getAttribute('#reference','src'),rows[0][key])
  }
  await p.click('#syncZoom');assert(await p.locator('#order.zoomed').count());
  await p.click('#syncZoom');
  await p.locator('#passStops button').first().click();
  await shot('outline');
  await p.click('#routeTrace');await p.click('#stepAhead');
  assert.equal(await p.inputValue('#routeSeek'),'260');
  await p.click('#stepBack');assert.equal(await p.inputValue('#routeSeek'),'259');
  await p.click('#routeReset');assert.equal(await p.inputValue('#routeSeek'),'0');
  await p.click('#routePlay');
  await p.waitForFunction(()=>+document.querySelector('#routeSeek').value>4);
  await p.click('#routePlay');
  await p.click('#routeTrace');
  await p.locator('#passStops button').last().click();
  for(const width of [320,390,740,930,1366,1440]){
   await p.setViewportSize({width,height:width===1366?768:900});
   const layout=await p.evaluate(()=>[document.body.scrollWidth,document.querySelector('#routePlay').getBoundingClientRect().bottom]);
   assert.equal(layout[0],width);
   if(width>1000)assert(layout[1]<=(width===1366?768:900));
   if(width===390)await shot('drawing-mobile');
  }
  const stats=read('audit.json').items;
  let checked=0;
  for(const [i,r] of rows.entries()){
   for(const cap of manifest.budgets){
    await change(i,cap);
    const v=r.variants[cap], audit=stats.find(s=>s.id===r.id&&s.budget===cap);
    const state=await p.evaluate(()=>{
     const attr=(id,name='href')=>document.querySelector('#'+id).getAttribute(name);
     const end=[...document.querySelectorAll('#passStops button')].map(b=>+b.dataset.end);
     return [attr('reference','src'),attr('toSvg'),attr('toReplay'),+attr('routeSeek','max'),end,attr('versionLink')]
    });
    assert.deepEqual(state,[r.input,v.svg,v.replay,v.strokes,['outline','tone','detail'].map(key=>audit.layers[key].draw_end),'compare-12.5.html?tree='+r.id+'&budget='+cap]);
    const ok=await p.evaluate(()=>{
     const input=document.getElementById('routeSeek');
     const at=['routeReset',...Array.from(document.querySelectorAll('#passStops button'))].map(b=>{
      (typeof b==='string'?document.getElementById(b):b).click();return +input.value
     });
     const data=document.querySelector('#ink').getContext('2d').getImageData(0,0,1200,1320).data;
     return at[0]===0&&at[1]<at[2]&&at[2]<at[3]&&at[3]===Number(input.max)&&data.some(v=>v>0)
    });
    assert(ok,r.id+'/'+cap);
    checked++
   }
  }
  await p.goto(home+'?tree=tree_08&budget=500#order');await ready();
  assert.equal(await p.getAttribute('#toReplay','href'),'results-v12.5/tree_08/replay.html#500');
  await p.click('#toReplay');
  await p.waitForSelector('#home[href*="tree_08"][href*="500"]',{timeout:20000});
  await p.click('#home');await ready();
  assert.equal(await p.inputValue('#routeSeek'),'500');
  await p.click('#versionLink');
  await p.waitForSelector('html[data-ready="tree_08/500"]');
  await p.click('footer a');await ready();
  assert.equal(await p.getAttribute('#toReplay','href'),'results-v12.5/tree_08/replay.html#500');
  assert.deepEqual(errors,[]);console.log(JSON.stringify({home,checked,errors}));
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
