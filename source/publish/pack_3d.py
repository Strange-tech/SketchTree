"""Turn SketchTree's English single-file 3D players into a static HTTP bundle.

Each tree has one shared GLB, four independent V12.5 sessions and tiny V12
overlays.  A V12 overlay stores original cluster studies, not a second set of
the same 3D geometry and drawing events.  All assets are loaded on demand.

Example: python pack_3d.py --root <desktop-project> --out <public-docs>
"""
import argparse
import base64
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import gzip
import json
from pathlib import Path
import re
import struct

import numpy as np

CAPS = ('100', '500', '1000', 'unlimited')
DATA = re.compile(rb'<script type="application/octet-stream" id="(scene|ink-[^"]+)">([A-Za-z0-9+/=]+)</script>')


def extract(path):
    data = {}
    def pop(match):
        name = match[1].decode()
        if name == 'scene' or name[4:] in CAPS:
            data[name] = base64.b64decode(match[2], validate=True)
        return b''
    source = DATA.sub(pop, path.read_bytes()).decode('utf-8')
    if len(data) != len(CAPS) + 1:
        raise ValueError(f'Missing embedded content in {path}')
    return source, data


def checked(data):
    # Private workstation paths must never leak through embedded metadata.
    if any(k in data for k in (b':\\\\', b':/Users/', b'/home/', b'/Users/', b'file://', b'127.0.0.1:')):
        raise ValueError('Local filesystem or loopback reference found in export')
    return data


def shuffle_glb(packed):
    """Lossless byte planes for GLB accessors and modular deltas for indices."""
    raw = bytearray(gzip.decompress(packed))
    if raw[:4] != b'glTF' or struct.unpack_from('<I', raw, 4)[0] != 2:
        raise ValueError('Expected a binary glTF 2.0 model')
    size = struct.unpack_from('<I', raw, 12)[0]
    meta = json.loads(checked(raw[20:20+size]))
    # Keep the original header, identity, materials, bounds and padding.
    start = 28 + size
    views = meta['bufferViews']
    seen = set()
    for a in meta['accessors']:
        i = a['bufferView']
        v = views[i]
        if i in seen or v.get('byteStride') or a.get('byteOffset') or v.get('buffer'):
            raise ValueError('Expected non-interleaved local buffer views')
        seen.add(i)
        size = v['byteLength']
        at = start + v.get('byteOffset', 0)
        arr = np.frombuffer(raw, 'u1', count=size, offset=at)
        if a['type'] == 'SCALAR' and a['componentType'] in (5123,5125):
            ix = arr.view('<u2' if a['componentType']==5123 else '<u4')
            ix[1:] -= ix[:-1].copy()
        elif a['type'] != 'VEC3' or a['componentType'] != 5126:
            raise ValueError('Expected float32 coordinates/normals or integer indices')
        arr[:] = arr.reshape(a['count'], -1).T.flatten()
    return raw


def flipped(path):
    left, right = path[1:-1].split('L')
    return 'M'+right+'L'+left+'Z'


def legacy_overlay(current, old):
    """Reconstruct V12 event order via V12.5 sourceIndex and keep solo studies."""
    draws = old.pop('events')
    events = current['events']
    if len(draws) != len(events) or old['version'] != 12 or current['version'] != 12.5:
        raise ValueError('Expected a matched V12/V12.5 pair')
    if old.pop('indexImage', None) != current.get('indexImage'):
        raise ValueError('Different ID maps')
    if sorted(e['sourceIndex'] for e in events) != list(range(len(events))):
        raise ValueError('Bad V12.5 event permutation')
    for src in events:
        orig = draws[src['sourceIndex']]
        d = flipped(src['d']) if src['reversed'] else src['d']
        if d != orig['d'] or src['a'] != orig['a']:
            raise ValueError('Mismatched original ink')
        if 'targets' in orig and orig['targets'] != [events[j]['sourceIndex'] for j in src['targets']]:
            raise ValueError('Mismatched erasure targets')
    studies = []
    for g in old['groups']:
        for key in ('full','form'):
            part = g.pop(key)
            g[key] = len(part)
            studies.extend(part)
    # In the archived player the two single-cluster views contain some paths
    # not present in the main drawing. Encode their original decimal precision
    # losslessly as integer deltas in hundredths of a drawing unit.
    d = [e['d'] for e in studies]
    numbers = ' '.join(d).translate(str.maketrans('MQLZ','    '))
    xy = np.fromstring(numbers, sep=' ', dtype=np.float64)
    coords = np.rint(xy*100).astype(np.int32)
    alpha = np.asarray([e['a'] for e in studies])
    opacity = np.rint(alpha*1000).astype('<u2')
    commands = np.asarray([path.count('Q')//2 for path in d], dtype='<u2')
    if (len(xy) != int(commands.sum())*8 + len(d)*4 or
            not np.array_equal(coords/100, xy) or not np.array_equal(opacity/1000, alpha)):
        raise ValueError('Unexpected precision or topology in archived pressure ribbon')
    if any(not path.startswith('M') or not path.endswith('Z') or path.count('L')!=1 or
           path.partition('L')[0].count('Q')!=int(n) for path,n in zip(d,commands)):
        raise ValueError('Unexpected SVG command')
    coords[2:] -= coords[:-2].copy()
    zigzag = ((coords << 1) ^ (coords >> 31)).astype('<u4')
    meta = checked(json.dumps(old,ensure_ascii=False,separators=(',',':')).encode('utf-8'))
    meta += b' ' * (-len(meta) % 4)
    return b''.join((struct.pack('<II',len(meta),len(studies)), meta,
                     commands.tobytes(), opacity.tobytes(),
                     zigzag.view('u1').reshape(-1,4).T.tobytes()))


FETCH = """
async function unpackAsset(name) {
  const response = await fetch('./3d/'+name+'.bin');
  if (!response.ok) throw Error('Could not load '+name+' ('+response.status+')');
  return new Response(response.body.pipeThrough(new DecompressionStream('gzip')));
}
"""

UNSHUFFLE = """
    const raw = await (await unpackAsset(text)).arrayBuffer();
"""

RESTORE = """
    // Restore the GLB to its precise original bytes before WebGL upload.
    const temp = new Uint8Array(Math.max(...doc.bufferViews.map(v=>v.byteLength)));
    for(const a of doc.accessors){
      const v=doc.bufferViews[a.bufferView], start=v.byteOffset||0;
      const width=v.byteLength/a.count;
      const span=data.subarray(start,start+v.byteLength);
      temp.set(span);
      for(let j=0;j<width;j++){
        for(let i=0,k=j;i<a.count;i++,k+=width)span[k]=temp[j*a.count+i];
      }
      if(a.type==='SCALAR'){
        const Index=a.componentType===5123?Uint16Array:Uint32Array;
        const indices=new Index(raw,data.byteOffset+start,a.count);
        for(let i=1;i<a.count;i++)indices[i]+=indices[i-1];
      }
    }
"""

LEGACY = """
async function legacySession(key) {
  const [base,raw]=await Promise.all([
    unpackAsset('ink-'+key).then(r=>r.json()),
    unpackAsset('v12-'+key).then(r=>r.arrayBuffer())
  ]);
  const [size,count]=new Uint32Array(raw,0,2);
  const session=JSON.parse(new TextDecoder().decode(new Uint8Array(raw,8,size)));
  if(base.indexImage)session.indexImage=base.indexImage;
  session.events=new Array(base.events.length);
  for(const e of base.events){
    const {sourceIndex,reversed,layer,...item}=e;
    if(reversed){
      const [a,b]=e.d.slice(1,-1).split('L');
      item.d='M'+b+'L'+a+'Z';
    }
    if(e.targets)item.targets=e.targets.map(j=>base.events[j].sourceIndex);
    session.events[sourceIndex]=item;
  }
  const lengths=new Uint16Array(raw,8+size,count);
  const opacity=new Uint16Array(raw,8+size+count*2,count);
  const bytes=new Uint8Array(raw,8+size+count*4);
  const stride=bytes.length/4;
  const pen=[0,0];
  let pointer=0,stroke=0;
  function value(){
    const i=pointer++, axis=i&1;
    const z=bytes[i]|(bytes[i+stride]<<8)|(bytes[i+stride*2]<<16)|(bytes[i+stride*3]<<24);
    pen[axis]+=(z>>>1)^-(z&1);
    return pen[axis]/100;
  }
  function point(){return value()+' '+value()}
  for(const group of session.groups){
    for(const key of ['full','form']){
      const end=stroke+group[key],ink=[];
      for(;stroke<end;stroke++){
        const n=lengths[stroke];
        let d='M'+point();
        for(let j=0;j<n;j++)d+='Q'+point()+' '+point();
        d+='L'+point();
        for(let j=0;j<n;j++)d+='Q'+point()+' '+point();
        ink.push({d:d+'Z',a:opacity[stroke]/1000});
      }
      group[key]=ink;
    }
  }
  if(stroke!==count||pointer!==stride)throw Error('Incomplete isolated cluster study');
  return session;
}
"""


def player(source, legacy):
    # Only use the light attached to this ink session, including in old HTML templates.
    source=re.sub(r'session\.lighting\?\.toward_sun_xyz\s*\|\|\s*\[[^\]]+\]',
                  'session.lighting.toward_sun_xyz',source)
    source=source.replace("default-src 'none';img-src", "default-src 'none';connect-src 'self';img-src")
    def section(text, begin, end, replacement):
        i=text.index(begin)
        return text[:i] + replacement + text[text.index(end,i):]
    source=section(source,'    const encoded = atob(text)', '    const header = ', UNSHUFFLE)
    source=source.replace('    function upload(target) {',RESTORE+'    function upload(target) {',1)
    source=source.replace("const scene=$('scene').textContent;$('scene').remove();","const scene='model';")
    session_load = "await legacySession(key)" if legacy else "await (await unpackAsset('ink-'+key)).json()"
    source=section(source,'async function decode(key){','  if(session.indexImage){',
                   FETCH + (LEGACY if legacy else '') + 'async function decode(key){\n  const session='+session_load+';\n')
    source=source.replace("  $('ink-'+key).remove();",'')
    # The scene and session functions live in different script blocks in some exports.
    source=source.replace('async function unpackAsset(name) {','globalThis.unpackAsset = async function unpackAsset(name) {')
    source=source.replace('base64Gzip','sceneAsset')
    if "atob(" in source or "$('scene')" in source or source.count(RESTORE)!=1:
        raise ValueError('Unexpected desktop viewer layout')
    return checked(source.encode('utf-8'))


def process(name, root, out):
    source = root/'results-v12.5'/name
    folder = out/'results-v12.5'/name
    data = folder/'3d'
    data.mkdir(parents=True,exist_ok=True)
    def write(path, raw, level=4):
        packed = gzip.compress(raw,compresslevel=level,mtime=0)
        if len(packed)>48_000_000: raise ValueError(f'Oversized asset: {path}')
        path.write_bytes(packed)
        return len(packed)
    current, blobs=extract(source/'replay.html')
    old, previous=extract(source/'replay-v12.html')
    if blobs['scene']!=previous.pop('scene'):
        raise ValueError('Model differs between views')
    model=write(data/'model.bin',shuffle_glb(blobs.pop('scene')))
    ink=legacy=0
    for cap in CAPS:
        key='ink-'+cap
        raw = checked(gzip.decompress(blobs.pop(key)))
        doc = json.loads(raw)
        if any(l['label'] not in ('Outline','Shading','Details') for l in doc['layers']):
            raise ValueError('Expected an English export')
        ink+=write(data/(key+'.bin'),raw,6)
        orig = json.loads(gzip.decompress(previous.pop(key)))
        legacy+=write(data/('v12-'+cap+'.bin'),legacy_overlay(doc,orig))
        del doc,orig,raw
    (folder/'replay.html').write_bytes(player(current,False))
    (folder/'replay-v12.html').write_bytes(player(old,True))
    print(name,'model',model,'ink',ink,'v12',legacy,flush=True)
    return model+ink+legacy


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--only',nargs='+')
    parser.add_argument('--jobs',type=int,default=3)
    args=parser.parse_args()
    root=args.root.resolve()
    out=args.out.resolve()
    if out==root:parser.error('Choose a separate output folder')
    rows=json.loads((root/'results-v12.5/manifest.json').read_bytes())['items']
    ids=[r['id'] for r in rows]
    names=args.only or ids
    if not all(n in ids and re.fullmatch(r'[a-zA-Z0-9_-]+',n) for n in names):
        parser.error('Unknown example')
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        total=sum(pool.map(partial(process,root=root,out=out),names))
    print(f'{len(names)} replay pairs, {total/1e6:.1f} MB compressed')


if __name__=='__main__':
    main()
