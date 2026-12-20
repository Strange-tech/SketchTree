"""Finish a staged, relit SketchTree drawing without rewriting archived inputs.

Run this after engine/draw.py. The staging root contains results-v10/<tree>/
and a results-v12/manifest.json listing the sample IDs. --source points to
the directory containing pipeline/ and publish/. The optional --desktop is
the original project's read-only directory, used only for its V12 loader.

The web/ subtree contains replacement previews and both sets of ink packets
for the published gallery. Existing model.bin files and player HTML remain
reusable because the model geometry and the drawing camera do not change.
"""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import gzip
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


HERE = Path(__file__).resolve().parent
CAPS = ('100', '500', '1000', 'unlimited')


def module(path):
    spec = importlib.util.spec_from_file_location('finish_' + path.stem, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def call(*cmd):
    subprocess.run(list(map(str,cmd)), check=True, stdout=subprocess.DEVNULL)


def write_packet(path, data, level):
    content = gzip.compress(data, compresslevel=level, mtime=0)
    if len(content)>48_000_000:
        raise ValueError(f'Oversized web packet: {path.name}')
    path.write_bytes(content)


def build_budgets(a, name):
    pipeline = a.source/'pipeline'
    base = a.root/'results-v10'/name
    v11 = a.root/'results-v11'/name
    if not (base/'passes/structure.npz').is_file():
        raise FileNotFoundError(base/'passes/structure.npz')
    # Crown uses the rasterized V10 *ink*, not the RGB or light image.
    call('node', HERE/'render.cjs', base)
    call(sys.executable,'-B',pipeline/'budget/generate.py','--base',base,'--out',v11,
         '--trials',a.trials,'--max-strokes',*CAPS[:-1])


def build_orders(a, name):
    pipeline = a.source/'pipeline'
    call(sys.executable,'-B',pipeline/'local/order.py','--base',a.root/'results-v10'/name,
         '--previous',a.root/'results-v11'/name,'--out',a.root/'results-v12'/name)
    call(sys.executable,'-B',pipeline/'layers/order_layers.py','--root',a.root,'--only',name)
    call('node', HERE/'render.cjs', *(a.root/'results-v12.5'/name/c for c in CAPS))


def compact_v12(record):
    """Equivalent normalization for installations without the old player."""
    for group in record['groups']:
        for k in ('full','form'):
            paths = group.get(k) or group.get('full') or [
                e for e in record['events'][group['start']:group['end']] if e['kind']=='draw']
            group[k] = [dict(d=e['d'], a=e.get('a',1)) for e in paths]
    return record


def pack(a, name):
    import numpy as np
    pipeline = a.source/'pipeline'
    web = a.root/'web'/'results-v12.5'/name
    packets = web/'3d'
    packets.mkdir(parents=True,exist_ok=True)
    base = a.root/'results-v10'/name
    v12 = a.root/'results-v12'/name
    current = a.root/'results-v12.5'/name
    old_viewer = a.desktop/'pipeline/local/studio/viewer.py' if a.desktop else None
    old_loader = module(old_viewer).load_record if old_viewer and old_viewer.is_file() else None
    viewer = module(pipeline/'layers/studio/viewer.py')
    audit = module(pipeline/'layers/audit.py')
    prior_audit = module(pipeline/'local/audit.py')
    codec = module(a.source/'publish/pack_3d.py')
    public_png = module(a.source/'publish/pack_gallery.py').web_image
    with np.load(base/'front-layers.npz') as z:
        camera,span = z['camera'],float(z['span'].item())
    ref = None
    estimates = {}
    for cap in CAPS[::-1]:
        limit = None if cap=='unlimited' else int(cap)
        prior = base if limit is None else a.root/'results-v11'/name/cap
        # First prove that the one-pass order uses exactly the input actions.
        prior_audit.verify_pair(prior, v12/cap, name, cap)
        folder = current/cap
        old = old_loader(v12/cap,limit,ref) if old_loader else compact_v12(audit.read(v12/cap/'front.json'))
        now = audit.read(folder/'front.json')
        if limit is not None and now['draws'] != limit:
            raise ValueError(f'{name} did not fill the {cap} stroke budget')
        if not np.allclose(camera,now['camera']) or abs(now['span']-span)>1e-5:
            raise ValueError(f'{name}/{cap} does not match the scene camera')
        audit.check_layers(now,{g['cluster']:g for g in old['groups']})
        _,_,err = audit.check_events(old,now,cap)
        svg = prior_audit.verify_svg(folder/'front.svg',now['events'])
        estimates[cap]=dict(strokes=now['draws'], erasures=now['erases'],
                           clusters=now['clusters'], visits=now['visits'],
                           draw_end=[l['drawEnd'] for l in now['layers']],
                           projection_error=err, masks=svg['masks'])
        del now
        doc = viewer.load_record(folder,limit,ref)
        if ref is None:
            ref = {k:doc[k] for k in ('focus','lighting','camera','span')}
            ids = base/'front-ids.png'
            if ids.exists():
                old['indexImage'] = doc['indexImage'] = 'data:image/png;base64,'+base64.b64encode(ids.read_bytes()).decode('ascii')
        if doc['lighting']!=ref['lighting']:
            raise ValueError(f'Different lighting records for {name}/{cap}')
        blob = codec.checked(json.dumps(doc,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf8'))
        overlay = codec.legacy_overlay(doc,old)
        write_packet(packets/('ink-'+cap+'.bin'),blob,6)
        write_packet(packets/('v12-'+cap+'.bin'),overlay,4)
        del doc,old,blob,overlay
        preview=folder/'preview.png'
        png = public_png(preview.read_bytes())
        if png[16:24] != b'\x00\x00\x04\xb0\x00\x00\x05\x28':
            raise ValueError(f'Unexpected raster size for {name}/{cap}')
        (web/cap).mkdir(exist_ok=True,parents=True)
        (web/cap/'preview.png').write_bytes(png)
    (current/'finish.json').write_text(json.dumps(estimates,indent=2),encoding='utf8')
    return estimates['unlimited']['strokes']


def scene(name,a):
    ts=time.perf_counter()
    if not a.only_pack:
        if not a.only_order:
            build_budgets(a,name)
            print(name,'budgets',round(time.perf_counter()-ts,1),'s',flush=True)
        if a.only_budget:
            return
        build_orders(a,name)
        print(name,'ordered',round(time.perf_counter()-ts,1),'s',flush=True)
    strokes=pack(a,name)
    print(name,'packed',strokes,'unlimited strokes',round(time.perf_counter()-ts,1),'s',flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,required=True)
    ap.add_argument('--source',type=Path,default=HERE.parent)
    ap.add_argument('--desktop',type=Path)
    ap.add_argument('--only',nargs='+')
    ap.add_argument('--jobs',type=int,default=3)
    ap.add_argument('--trials',type=int,default=3)
    modes=ap.add_mutually_exclusive_group()
    modes.add_argument('--only-budget',action='store_true',help='Render V10 and generate V11 only')
    modes.add_argument('--only-order',action='store_true',help='Resume from V11 including ordering and web export')
    modes.add_argument('--only-pack',action='store_true',help='Check and package already rendered results')
    a=ap.parse_args()
    a.root=a.root.resolve()
    a.source=a.source.resolve()
    if a.desktop:
        a.desktop=a.desktop.resolve()
        if a.desktop==a.root:
            ap.error('Use a new staging directory, separate from the archive.')
    if min(a.jobs,a.trials)<1:
        ap.error('Choose a positive worker count and trial count.')
    manifest=json.loads((a.root/'results-v12/manifest.json').read_bytes())
    ids=[v['id'] for v in manifest['items']]
    names=list(dict.fromkeys(a.only or ids))
    if not names or any(k not in ids or not re.fullmatch('[A-Za-z0-9_-]+',k) for k in names):
        ap.error('Expected valid sample names from the manifest')
    os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',OPENCV_FOR_THREADS_NUM='1',
                      PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',NUMBA_CACHE_DIR=str(a.root/'.numba'))
    if a.jobs==1 or len(names)==1:
        for name in names:
            scene(name,a)
    else:
        with ProcessPoolExecutor(max_workers=min(len(names),a.jobs)) as pool:
            list(pool.map(partial(scene,a=a),names))


if __name__=='__main__':
    main()
