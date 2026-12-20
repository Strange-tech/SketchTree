#!/usr/bin/env node
// Usage: node render.cjs DRAWING_DIR [DRAWING_DIR ...]
// Each drawing directory contains a front.svg and receives a preview.png.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {homedir} = require('node:os');
const {pathToFileURL} = require('node:url');
const assert = require('node:assert/strict');
const {chromium} = require(require.resolve('playwright', {paths:[__dirname,process.cwd()]}));

function chromePath(){
  if (process.env.CHROME_PATH) return process.env.CHROME_PATH;
  if (fs.existsSync(chromium.executablePath())) return undefined;
  const folder = path.join(process.env.PUPPETEER_CACHE_DIR || path.join(homedir(), '.cache', 'puppeteer'), 'chrome');
  if (process.platform !== 'win32' || !fs.existsSync(folder)) return undefined;
  return fs.readdirSync(folder).filter(d => /^win64-\d/.test(d))
    .sort((a,b)=>b.localeCompare(a,'en',{numeric:true}))
    .map(d=>path.join(folder,d,'chrome-win64','chrome.exe')).find(f=>fs.existsSync(f));
}

async function main(dirs) {
  if(!dirs.length) throw Error('Expected at least one drawing directory');
  const browser = await chromium.launch({headless:true,executablePath:chromePath()});
  try {
    const viewport={width:1200,height:1320};
    const page=await browser.newPage({viewport,deviceScaleFactor:1,offline:true});
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.setDefaultTimeout(90000);
    for(const dir of dirs){
      const src=path.resolve(dir,'front.svg'),dest=path.resolve(dir,'preview.png');
      await page.goto(pathToFileURL(src).href);
      const svg=page.locator('svg').first();
      await svg.waitFor({state:'visible'});
      assert.deepEqual(await svg.boundingBox(),{x:0,y:0,...viewport});
      const count=await svg.locator('path').evaluateAll(list=>list.filter(x=>!x.closest('defs,mask,clipPath')).length);
      assert(count>0 && (!/^\d+$/.test(path.basename(dir)) || count===Number(path.basename(dir))), 'Incorrect SVG stroke count');
      const bytes=await page.screenshot({type:'png'});
      assert.deepEqual([bytes.readUInt32BE(16),bytes.readUInt32BE(20)],[1200,1320]);
      assert.deepEqual(errors,[]);
      fs.writeFileSync(dest,bytes);
    }
  } finally {await browser.close()}
}
main(process.argv.slice(2)).catch(e=>{console.error(e.stack||e);process.exitCode=1});
