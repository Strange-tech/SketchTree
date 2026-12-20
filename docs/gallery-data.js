/* The drawing, order comparison and SVG export use the same gzipped event
   stream as the 3D player. Blob URLs are created only when zooming or saving. */
const SketchFiles = (() => {
  const cache = new Map();
  const safe = /^[a-z0-9_-]+$/i;
  const budgets = new Set(['100','500','1000','unlimited']);
  function key(id, cap) {
    if (!safe.test(id) || !budgets.has(cap)) throw Error('Unknown drawing');
    return 'results-v12.5/' + id + '/3d/ink-' + cap + '.bin';
  }
  async function read(url) {
    const r = await fetch(url);
    if (!r.ok) throw Error('Drawing file unavailable (' + r.status + ')');
    const stream = r.body.pipeThrough(new DecompressionStream('gzip'));
    const doc = await new Response(stream).json();
    if (doc.version !== 12.5 || doc.events.length !== doc.draws + doc.erases) throw Error('Invalid stroke data');
    return doc;
  }
  function load(id, cap) {
    const url = key(id, cap);
    if (cache.has(url)) return cache.get(url);
    // Cache the promise, not just the response, to coalesce simultaneous requests.
    const task = read(url).catch(err => {
      if (cache.get(url) === task) cache.delete(url);
      throw err;
    });
    cache.set(url, task);
    if (cache.size > 4) cache.delete(cache.keys().next().value);
    return task;
  }

  // Recover the original drawing order before adding any layer-specific logic.
  function original(events) {
    const records = new Array(events.length);
    for (const e of events) records[e.sourceIndex] = e;
    return records;
  }
  function flip(d) {
    const p = d.indexOf('L');
    return 'M'+d.slice(p+1,-1)+'L'+d.slice(1,p)+'Z';
  }
  function endpoints(d) {
    const p=d.indexOf('L'), q=d.indexOf('Q'), u=d.indexOf('Q',p);
    const pair=s=>s.trim().split(' ').slice(-2).map(Number);
    const start=pair(d.slice(1,q<0?p:q));
    const across=pair(d.slice(p+1,u<0?-1:u));
    const end=pair(d.slice(d.lastIndexOf('Q',p)+1||1,p));
    const back=pair(d.slice(d.lastIndexOf('Q')+1||p+1,-1));
    // Both caps are midpoints of the two edges of the variable-width stroke.
    return [(start[0]+back[0])/2,(start[1]+back[1])/2,
            (across[0]+end[0])/2,(across[1]+end[1])/2].map(v=>Math.round(v*1000)/1000);
  }
  async function motion(id, cap) {
    const doc=await load(id,cap);
    const before=[], after=[], erasures=[];
    const ordinals=new Uint32Array(doc.events.length);
    for (const e of original(doc.events)) {
      ordinals[e.sourceIndex]=before.length;
      if(e.kind==='draw') {
        const [x,y,u,v]=endpoints(e.d);
        before.push([...(e.reversed?[u,v,x,y]:[x,y,u,v]),e.cluster,before.length]);
      }
    }
    for (const e of doc.events) {
      const i=ordinals[e.sourceIndex];
      if(e.kind==='draw') {
        const [x,y,u,v]=before[i];
        after.push([...(e.reversed?[u,v,x,y]:[x,y,u,v]),e.cluster,i,e.d,e.a]);
      } else {
        erasures.push({d:e.d,a:e.a,before:i,after:after.length,
          targets:e.targets.map(j=>ordinals[doc.events[j].sourceIndex])});
      }
    }
    return {name:id,limit:cap,structure:doc.structure,crownStart:doc.mass,
            layers:doc.layers.map(layer=>({...layer})), before,after,erasures};
  }

  // Preserve the original serialization of decimal brush and world attributes.
  function decimal(v) {
    if(Object.is(v,-0))return '-0.0';
    if(Number.isInteger(v))return v.toFixed(1);
    if(Math.abs(v)<.0001)return v.toExponential().replace(/e-(\d)$/,'e-0$1');
    return String(v);
  }
  const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;');
  function svg(doc, legacy=false) {
    const events=legacy?original(doc.events):doc.events;
    const stroke=e=>legacy&&e.reversed?flip(e.d):e.d;
    const masks=new Map(), ids=new Map();
    events.forEach((e,i)=>{
      for(const t of e.targets||[]) {
        const idx=legacy?doc.events[t].sourceIndex:t;
        if(!masks.has(idx))masks.set(idx,[]);
        masks.get(idx).push(i);
      }
    });
    const title=legacy?'12 | Screen-space order':'12.5 | Layered cluster order';
    const paper='<rect x="0" y="0" width="600" height="660" fill="white"/>';
    const out=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 660" width="1200" height="1320">',
               '<title>SketchTree '+title+' | front</title>','<defs>'];
    for(const [i,refs] of masks) {
      const signature=refs.join(',');
      if(ids.has(signature))continue;
      ids.set(signature,i);
      out.push('<mask id="lift'+i+'" maskUnits="userSpaceOnUse" x="0" y="0" width="600" height="660" mask-type="luminance">',paper);
      for(const j of refs) {
        const e=events[j];
        out.push('<path data-erase="'+j+'" data-mesh="'+esc(e.mesh)+'" d="'+stroke(e)+'" fill="black"/>');
      }
      out.push('</mask>');
    }
    out.push('</defs>',paper);
    for(const [i,e] of events.entries()) {
      if(e.kind==='erase')continue;
      let attrs='';
      if(masks.has(i))attrs+=' mask="url(#lift'+ids.get(masks.get(i).join(','))+')"';
      if(e.cluster!=null)attrs+=' data-cluster="'+e.cluster+'"';
      if(e.phase==='mass')attrs+=' data-phase="mass" data-value="'+decimal(e.value)+'"';
      if('occluder' in e)attrs+=' data-occluder="'+esc(e.occluder)+'" data-depth-step="'+decimal(e.depthStep)+'"';
      if('leaf' in e)attrs+=' data-leaf="'+e.leaf+'"';
      if('shoot' in e)attrs+=' data-shoot="'+e.shoot+'"';
      out.push('<path id="e'+i+'" data-mesh="'+esc(e.mesh)+'" data-world="'+e.world.map(decimal).join(' ')+'" data-brush="'+esc(e.brush)+'"'+attrs+' fill="black" opacity="'+decimal(e.a)+'" d="'+stroke(e)+'"/>');
    }
    out.push('</svg>');
    return new Blob([out.join('\r\n')],{type:'image/svg+xml;charset=utf-8'});
  }
  function link(id,cap,legacy=false) {
    key(id,cap);
    return 'svg.html?'+new URLSearchParams({tree:id,budget:cap,version:legacy?'12':'12.5'});
  }
  async function exportFile(url) {
    const p=new URL(url,location.href).searchParams;
    const id=p.get('tree'),cap=p.get('budget'),version=p.get('version');
    if(!id || !['12','12.5'].includes(version))throw Error('Invalid drawing selection');
    const doc=await load(id,cap);
    return {name:'SketchTree-'+version+'-'+id+'-'+cap+'.svg',blob:svg(doc,version==='12')};
  }
  function save(file) {
    const url=URL.createObjectURL(file.blob);
    const a=document.createElement('a');a.href=url;a.download=file.name;
    document.body.appendChild(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  }
  async function magnify(img,src) {
    if(!src.startsWith('svg.html?')){img.src=src;return}
    try {
      const file=await exportFile(src);
      if(!img.isConnected)return;
      const url=URL.createObjectURL(file.blob);
      const clear=()=>URL.revokeObjectURL(url);
      img.addEventListener('load',clear,{once:true});
      img.addEventListener('error',clear,{once:true});
      img.src=url;
    } catch(err) {
      img.dataset.vector=src;
      console.error(err);
    }
  }
  document.addEventListener('click',async event=>{
    const a=event.target.closest('a[href^="svg.html?"]');
    if(!a||event.defaultPrevented||event.button||event.altKey||event.ctrlKey||event.shiftKey||event.metaKey)return;
    event.preventDefault();
    if(a.getAttribute('aria-busy')==='true')return;
    const url=a.href;
    const original=a.innerHTML;
    a.setAttribute('aria-busy','true');
    a.textContent='Saving…';
    try {
      const file=await exportFile(url);save(file);
    } catch(err) {
      console.error(err);
      location.href=url;
    } finally {
      a.removeAttribute('aria-busy');a.innerHTML=original;
    }
  });
  return {link,motion,exportFile,magnify};
})();

