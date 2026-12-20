"""Generate a new set of photo-guided drawings using existing Blender geometry."""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time


def render(name, config, root, desktop, source, profiles):
    t=time.perf_counter()
    photo=desktop/config['input']
    previous=desktop/'results-v10'/name
    out=root/'results-v10'/name
    (out/'passes').mkdir(parents=True,exist_ok=True)
    shutil.copyfile(previous/'passes/structure.npz',out/'passes/structure.npz')
    args=[sys.executable,'-B',source/'pipeline/engine/draw.py','--passes',previous/'passes',
          '--out',out,'--photo',photo,'--mask',source/'pipeline/masks'/(name+'.png')]
    if profiles:
        args.extend(['--profiles',profiles])
    with (out/'render.log').open('w',encoding='utf8') as log:
        completed=subprocess.run(list(map(str,args)),stdout=log,stderr=subprocess.STDOUT)
    if completed.returncode:
        raise RuntimeError((out/'render.log').read_text(encoding='utf8',errors='replace')[-1400:])
    meta=json.loads((out/'sun.json').read_bytes())
    assert meta['type']=='PHOTO_FIELD' and meta['sha256']==config['source_sha256']
    print(name,meta['direction_xy'],round(time.perf_counter()-t,1),'s',flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--desktop',required=True,type=Path)
    ap.add_argument('--root',type=Path,required=True,help='Separate staging directory')
    ap.add_argument('--source',type=Path,default=Path(__file__).resolve().parents[1])
    ap.add_argument('--only',nargs='+')
    ap.add_argument('--jobs',type=int,default=3)
    ap.add_argument('--profiles',type=Path)
    a=ap.parse_args()
    root,desktop=a.root.resolve(),a.desktop.resolve()
    if root==desktop or a.jobs<1:ap.error('Use separate directories and positive worker count')
    catalog=desktop/'results-v12/manifest.json'
    rows={s['id']:s for s in json.loads(catalog.read_bytes())['items']}
    ids=list(dict.fromkeys(a.only or rows))
    if not set(ids).issubset(rows):ap.error('Unknown tree ID')
    (root/'results-v12').mkdir(exist_ok=True,parents=True)
    shutil.copyfile(catalog,root/'results-v12/manifest.json')
    os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',OPENCV_FOR_THREADS_NUM='1',
                      PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
    with ThreadPoolExecutor(a.jobs) as pool:
        list(pool.map(lambda k:render(k,rows[k],root,desktop,a.source.resolve(),a.profiles),ids))


if __name__=='__main__':
    main()
