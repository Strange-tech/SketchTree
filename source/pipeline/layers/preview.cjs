#!/usr/bin/env node
/**
 * node preview.cjs RESULT_DIRECTORY [--check]
 *
 * Offline. Use a local Playwright install or NODE_PATH.
 * CHROME_PATH can point to an existing Chrome executable. Otherwise use a
 * Puppeteer-cached Chrome on Windows, then Playwright's installed Chromium.
 * On a new machine without these dependencies, run:
 *   npm install playwright
 *   npx playwright install chromium
 */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {homedir} = require('node:os');
const {pathToFileURL} = require('node:url');
const assert = require('node:assert/strict');

function localPlaywright() {
  return require('playwright');
}

function chromePath() {
  if (process.env.CHROME_PATH) return process.env.CHROME_PATH;
  const cache = path.join(process.env.PUPPETEER_CACHE_DIR || path.join(homedir(), '.cache', 'puppeteer'), 'chrome');
  if (process.platform !== 'win32' || !fs.existsSync(cache)) return undefined;
  const builds = fs.readdirSync(cache).filter(d => /^win64-\d/.test(d));
  builds.sort((a,b) => b.localeCompare(a, 'en', {numeric:true}));
  return builds.map(d => path.join(cache, d, 'chrome-win64', 'chrome.exe')).find(file => fs.existsSync(file));
}

async function checkReplay(page, url, counts) {
  const keys=Object.keys(counts);
  if (keys.includes('100')) keys.unshift(...keys.splice(keys.indexOf('100'),1));
  const replay={};
  await page.goto(url+'#'+keys[0]);
  for(const key of keys){
    const button=page.locator('[data-budget="'+key+'"]');
    if(key!==keys[0])await button.click();
    await page.waitForFunction(k=>typeof model!=='undefined' && !busy && !!model && activeBudget===k &&
      session && session.events.length>0 && location.hash==='#'+k,key,{timeout:60000});
    assert.equal(await button.getAttribute('aria-pressed'),'true');
    const info=await page.evaluate(k=>{
      if(position!==total || frame!=='whole'|| !model)throw Error('Incomplete initial record');
      if(session.version!==12.5 || events.length!==session.draws+session.erases)
        throw Error('Expected matching stroke record');
      if(k!=='unlimited'&&session.draws>Number(k))throw Error('Stroke cap exceeded');
      if($('inkCount').querySelector('strong').textContent!==fmt(session.draws))throw Error('Incorrect pen count');
      let maxError=0,checked=0;
      for(const e of events){
        if(!e.world||!e.xy)continue;
        const [u,v]=model.project(e.world);
        maxError=Math.max(maxError,Math.hypot((u-.5)*view[2]+view[0]-e.xy[0],(v-.5)*view[2]*.75+view[1]-e.xy[1]));
        checked++;
      }
      if(groups.length!==session.visits||lookup.size!==session.clusters)
        throw Error('Unique cluster and visit counts must match the record');
      const stages=[];
      for(const pass of passes.values()){
        const b=$(passButton[pass.id]);
        if(b.disabled)continue;
        b.click();
        if(position!==pass.end||drawCount[position]!==pass.drawEnd||chosenPass().id!==pass.id)
          throw Error('Incorrect stroke checkpoint for '+pass.id);
        if(!pass.entries.every((v,i)=>activeGroup(v.start)===v&&activeGroup(v.end-1)===v&&v.local===i&&v.layer===pass.id))
          throw Error('Wrong visit index in '+pass.id);
        const g=pass.entries.find(v=>lookup.get(v.cluster).length>1&&v.full.length);
        if(g){
          pick(g.mesh);
          if(cluster!==g||Number($('which').value)!==g.index||chosenPass().id!==pass.id)
            throw Error('Picking must stay in this layer');
          if(!g.full.every(e=>e.layer===g.layer&&e.cluster===g.cluster))
            throw Error('Isolated strokes belong to another visit');
        }
        stages.push({id:pass.id,drawEnd:pass.drawEnd,groups:pass.entries.length});
      }
      const first=events.findIndex(e=>e.kind==='erase'&&e.targets.length);
      if(first>=0){
        jump(first);
        const target=events[first].targets[0],before=cutters[target].length;
        jump(first+1);
        if(cutters[target].length!==before+1)throw Error('Missing erasure target');
      }
      const seconds=times[total]/Number($('speed').value)/1000;
      checkpoint(total);
      return {groups:groups.length,clusters:lookup.size,stages,draws:session.draws,erases:session.erases,projected:checked,
              maxProjectionError:Number(maxError.toFixed(5)),duration:Number(seconds.toFixed(1))};
    },key);
    assert.equal(info.draws,counts[key],key+' SVG and replay stroke counts should agree');
    replay[key]=info;
  }
  await page.locator('[data-budget="'+keys[0]+'"]').click();
  await page.waitForFunction(k=>!busy&&activeBudget===k,keys[0]);
  await page.locator('#trunk').click();
  assert(await page.evaluate(()=>frame==='trunk'&&view[2]<880));
  await page.locator('#structure').click();
  assert(await page.evaluate(()=>position===session.mass&&phase()==='wood'&&frame==='trunk'));
  await page.locator('#single').click();
  assert(await page.evaluate(()=>limit===session.mass&&frame==='trunk'));
  await page.locator('#structure').click();
  await page.locator('#whole').click();
  if(replay[keys[0]].groups){
    await page.locator('#route').click();
    assert(await page.evaluate(()=>routeOn));
    await page.locator('#structure').click();
    await page.locator('#play').click();
    await page.waitForFunction(()=>cluster&&position>=session.mass,null,{timeout:8000});
    assert(await page.evaluate(()=>$('phaseReadout').textContent.includes(passName[cluster.layer])));
    await page.locator('#play').click();
    assert(await page.evaluate(()=>!timeline&&position<=total));
    await page.locator('#outline').click();
    assert(await page.evaluate(()=>position===passes.get('outline').end));
    if(await page.locator('#tone').isEnabled()){
      await page.locator('#tone').click();
      assert(await page.evaluate(()=>position===passes.get('tone').end));
    }
    await page.locator('#end').click();
    await page.locator('#next').click();
    const pos=await page.evaluate(()=>groups.find(g=>g.full.length).index);
    await page.locator('#which').selectOption(String(pos));
    await page.locator('#isolated').click();
    assert(await page.evaluate(()=>cluster&&solo&&cluster.full.length>0));
  }
  await page.locator('#model').press('ArrowRight');
  assert(await page.evaluate(()=>rotated));
  await page.locator('#end').click();
  assert(await page.evaluate(()=>position===total&&!rotated&&!solo&&phase()==='end'));
  return replay;
}

async function main() {
  const args = process.argv.slice(2);
  const check = args.includes('--check');
  const dirs = args.filter(arg => arg !== '--check');
  if (dirs.length !== 1) throw Error('Usage: node preview.cjs RESULT_DIRECTORY [--check]');
  const dir = path.resolve(dirs[0]);
  const {chromium} = localPlaywright();
  const browser = await chromium.launch({headless:true, executablePath:chromePath(),
                                         args:check ? ['--enable-unsafe-swiftshader'] : []});
  try {
    const viewport = {width:1200, height:1320};
    const page = await browser.newPage({viewport, deviceScaleFactor:1, offline:true});
    const errors = [];
    page.on('pageerror', err => errors.push(err.message));
    const status={previews:{},...viewport};
    const keys=fs.readdirSync(dir).filter(x=>/^[1-9]\d*$/.test(x)&&fs.existsSync(path.join(dir,x,'front.svg')))
      .sort((a,b)=>Number(a)-Number(b));
    if(!keys.length)throw Error('No budget SVGs found');
    keys.push('unlimited');
    const counts={};
    for(const key of keys){
      await page.goto(pathToFileURL(path.join(dir,key,'front.svg')).href);
      const svg=page.locator('svg').first();
      await svg.waitFor({state:'visible'});
      const box=await svg.boundingBox();
      assert.deepEqual(box,{...viewport,x:0,y:0},'Expected a V12.5 SVG of 1200 × 1320');
      const count=await page.locator('svg path').evaluateAll(paths=>paths.filter(el=>!el.closest('defs,clipPath,mask')).length);
      assert(count>0&&(key==='unlimited'||count<=Number(key)),key+' over its physical path cap ('+count+')');
      counts[key]=count;
      const preview=path.join(dir,key,'preview.png');
      const png=await page.screenshot({path:preview,type:'png'});
      assert.equal(png.readUInt32BE(16),viewport.width);
      assert.equal(png.readUInt32BE(20),viewport.height);
      status.previews[key]=preview;
    }
    if(check)status.replay=await checkReplay(page,pathToFileURL(path.join(dir,'replay.html')).href,counts);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({ok:true,...status}));
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error.stack||error.message);
  process.exitCode = 1;
});
