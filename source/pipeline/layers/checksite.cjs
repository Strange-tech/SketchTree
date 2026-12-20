#!/usr/bin/env node
// node pipeline/layers/checksite.cjs PROJECT_ROOT
// Exercise the gallery stroke controls, method comparison and synchronized zoom from the on-disk homepage.
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const assert = require('node:assert/strict');
const {pathToFileURL, fileURLToPath} = require('node:url');
const cache = path.join(os.homedir(), '.cache');
const {chromium} = require('playwright');
const root = path.resolve(process.argv[2] || path.join(__dirname,'../..'));
const output = path.join(root,'results-v12.5');
const screenshots = path.join(output,'site');
function browserOptions() {
  if (process.env.CHROME_PATH) return {executablePath:process.env.CHROME_PATH};
  if (fs.existsSync(chromium.executablePath())) return {};
  const folder = path.join(cache,'puppeteer','chrome');
  if (fs.existsSync(folder)) for (const version of fs.readdirSync(folder).reverse()) {
    const bin = path.join(folder,version,'chrome-win64','chrome.exe');
    if (fs.existsSync(bin)) return {executablePath:bin};
  }
  return {channel:'chrome'};
}

async function main() {
  const data = JSON.parse(fs.readFileSync(path.join(output,'manifest.json'),'utf8').replace(/^\uFEFF/,''));
  const caps = ['100','500','1000','unlimited'];
  assert.equal(data.version,12.5);
  assert.deepEqual(data.budgets,caps);
  const n = data.items.length;
  const baseIndex = data.items.findIndex(r=>path.basename(r.input).toLowerCase()==='tree.jpg');
  assert.ok(baseIndex>=0,'Missing the shared input tree.jpg');
  const base=data.items[baseIndex];
  const native={preview:'references/Tree-01/preview.png',svg:'references/Tree-01/Tree.svg',
                replay:'results-v12.5/tree/native.html',strokes:16663};
  const focus = row=>Math.round(100*row.focus[2])+'%';
  const browser = await chromium.launch(browserOptions());
  try {
    const ctx = await browser.newContext({offline:true,viewport:{width:1460,height:1000}});
    const p = await ctx.newPage();
    p.setDefaultTimeout(20000);
    const errors = [], files = new Set();
    p.on('pageerror',e=>errors.push(String(e)));
    p.on('request',r=>{if(/^https?:/i.test(r.url()))errors.push('Unexpected request '+r.url())});
    p.on('requestfailed',r=>{if(!r.failure()?.errorText.includes('ABORTED'))errors.push(r.url())});
    fs.mkdirSync(screenshots,{recursive:true});
    const ready = () => p.evaluate(async () => {
      await Promise.all([document.fonts.ready,...Array.from(document.images)
        .filter(i=>i.getAttribute('src')&&i.getClientRects().length).map(async i=>{
          try{await i.decode()}catch(e){throw Error([i.src, i.complete,i.isConnected,i.naturalWidth,location.hash,e].join(' / '))}
        })]);
      await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
    });
    const screen = async (file,el) => {
      await p.mouse.move(0,0);
      await ready();
      const options={path:path.join(screenshots,file+'.png'), animations:'disabled'};
      if (el) await p.locator(el).screenshot(options);
      else await p.screenshot({...options,fullPage:true});
    };
    const tab = async (link,view)=>{
      await p.click('#'+link);
      await p.locator('#'+view).waitFor({state:'visible'});
      await ready();
    };
    const choose = async (target,cap)=>{
      await p.locator('#'+target+' [data-limit="'+cap+'"]').click();
      await ready();
    };
    const images = async (selector,expected) => {
      const actual=await p.locator(selector).evaluateAll(a=>a.map(x=>x.getAttribute('src')));
      assert.deepEqual(actual,expected.map(encodeURI),selector+' source mismatch');
    };
    const links = async (selector,rows) =>{
      const urls=await p.locator(selector).evaluateAll(a=>a.map(x=>x.getAttribute('href')));
      assert.deepEqual(urls,rows.flatMap(v=>[v.svg,v.replay].map(encodeURI)),selector+' destination mismatch');
      for (const relative of urls) {
        const file=fileURLToPath(new URL(relative,p.url()));
        if(!files.has(file))assert.ok(fs.statSync(file).size>0,file);
        files.add(file);
      }
    };
    const close = async () => {
      await p.keyboard.press('Escape');
      await p.locator('#detail').waitFor({state:'hidden'});
    };
    await p.goto(pathToFileURL(path.join(root,'index.html')).href);
    await ready();
    const english=async()=>{
      const text=await p.evaluate(()=>[document.documentElement.lang,document.title,document.body.innerText,...[...document.querySelectorAll('[title],[aria-label],[alt]')].map(x=>[x.title,x.getAttribute('aria-label'),x.getAttribute('alt')].join(' '))]);
      assert.equal(text[0],'en');
      assert(!/[一-鿿]/.test(text.join(' ')),'Non-English label on '+p.url())
    };
    await english();
    assert.ok(await p.isVisible('#gallery'));
    assert.deepEqual(await p.locator('nav a').allTextContents(),['Gallery','Drawing','Methods']);
    assert.equal(await p.locator('#budgetTab,#budgets,[href="#budgets"]').count(),0);
    assert.equal(await p.locator('#galleryCaps [aria-pressed=true]').getAttribute('data-limit'),'1000');
    assert.equal(await p.locator('#gallery .tile').count(),n);
    await screen('home');
    await p.setViewportSize({width:390,height:844});
    await screen('home-mobile');
    await p.setViewportSize({width:1880,height:960});
    await p.locator('.compareCounts').first().click();
    await p.locator('#stage.multi').waitFor();
    for(const [i,row] of data.items.entries()){
      if(i)await p.click('#next');
      await ready();await english();
      assert.equal(await p.textContent('#title'),path.basename(row.input));
      await images('#stage img',caps.map(k=>row.variants[k].preview));
      if(i===0)await screen('budgets','#detail');
      await screen('budgets-'+row.id,'#stage');
    }
    await p.click('#next');
    assert.equal(await p.locator('#stage.multi .pane').count(),4);
    await p.click('#plus');
    await ready();
    assert.equal(await p.textContent('#percent'),'150%');
    await images('#stage .art img',caps.map(k=>base.variants[k].svg));
    const transforms=()=>p.locator('#stage img').evaluateAll(imgs=>imgs.map(i=>i.style.transform));
    assert.equal(new Set(await transforms()).size,1);
    await p.click('#close');
    await p.locator('.compareCounts').first().click();
    await choose('detailCaps','100');
    assert.equal(await p.locator('#stage.single .pane').count(),1);
    await choose('detailCaps','500');
    await images('#stage img',[base.variants['500'].preview]);
    await choose('detailCaps','all');
    assert.equal(await p.locator('#stage.multi .pane').count(),4);
    await p.click('#focusTrunk');
    assert.equal(await p.textContent('#percent'),focus(base));
    await screen('trunk-study','#detail');
    await choose('detailCaps','unlimited');
    await close();

    await p.setViewportSize({width:1460,height:1000});
    await tab('compareTab','compare');
    await choose('methodCaps','unlimited');
    const names=await p.locator('#versions h2').allTextContents();
    assert.equal(names.length,2);
    assert.match(names[0],/Native\s*Codex/);
    assert.match(names[1],/SketchTree/);
    await english();await screen('comparison');
    await p.click('#trunk');
    await ready();
    assert.equal(await p.locator('#stage .pane').count(),2);
    assert.equal(await p.textContent('#percent'),focus(base));
    assert.equal(await p.getAttribute('#focusTrunk','aria-pressed'),'true');
    await images('#stage .art img',[native.svg,base.variants.unlimited.svg]);
    await screen('trunk','#detail');
    await p.click('#fit');
    assert.equal(await p.textContent('#percent'),'100%');
    await close();
    await p.click('#enlarge');
    assert.equal(await p.locator('#stage .pane').count(),2);
    await links('#links a',[native,base.variants.unlimited]);
    await p.click('#plus');
    assert.equal(await p.textContent('#percent'),'150%');
    assert.equal(new Set(await transforms()).size,1);
    await close();
    for (const k of caps) {
      await choose('methodCaps',k);
      const v=base.variants[k];
      await images('#versions img',[native.preview,v.preview]);
      await links('#versions a',[native,v]);
      const count=await p.locator('#versions .count').allTextContents();
      assert.deepEqual(count.map(s=>Number(s.replace(/[^\d]/g,''))),[native.strokes,v.strokes]);
    }

    await p.setViewportSize({width:2180,height:960});
    await tab('allTab','gallery');
    assert.equal(await p.locator('#gallery .tile').count(),n);
    await choose('galleryCaps','unlimited');
    await screen('overview');
    for (const k of caps) {
      await choose('galleryCaps',k);
      await images('.tile img',data.items.flatMap(row=>[row.input,row.variants[k].preview]));
      await links('.tile .actions a',data.items.map(row=>row.variants[k]));
    }
    await p.locator('#gallery .tile .open').first().click();
    assert.equal(await p.locator('#stage .pane').count(),2);
    await links('#links a',[data.items[0].variants.unlimited]);
    await p.click('#focusTrunk');
    assert.equal(await p.textContent('#percent'),focus(data.items[0]));
    await p.keyboard.press('ArrowLeft');
    assert.equal(await p.textContent('#title'),path.basename(data.items[n-1].input));
    assert.equal(await p.textContent('#percent'),focus(data.items[n-1]));
    await p.click('#next');
    assert.equal(await p.textContent('#title'),path.basename(data.items[0].input));
    await p.click('#close');

    for (const width of [1280,768,390,320]) {
      await p.setViewportSize({width,height:760});
      for (const [id,view] of [['compareTab','compare'],['allTab','gallery']]) {
        await tab(id,view);
        assert.equal(await p.getAttribute('#'+id,'aria-current'),'page');
        assert.ok(await p.evaluate(()=>document.body.scrollWidth<=innerWidth),id+' overflow at '+width);
      }
      await english();
      await p.locator('.compareCounts').first().click();
      await ready();
      assert.ok(await p.locator('#detail').evaluate(el=>el.scrollWidth<=el.clientWidth),'dialog overflow at '+width);
      if(width===390)await screen('viewer-mobile','#detail');
      await p.click('#close');
    }
    await p.goto(pathToFileURL(path.join(root,'index.html')).href+'#budgets');
    await p.waitForSelector('#gallery .tile');
    await english();
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({pairs:n,limits:caps,drawings:n*caps.length,linkedFiles:files.size,screenshots,errors}));
  } finally { await browser.close(); }
}
main().catch(e=>{console.error(e);process.exitCode=1});
