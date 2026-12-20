"""Build the SketchTree 12.5 website, 3D replays and synchronized comparison."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

if __package__:
    from .manifest import make_manifest
else:
    from manifest import make_manifest

TOOL = Path(__file__).resolve().parent
ROOT = TOOL.parents[1]
OUT = ROOT/'results-v12.5'
PY = sys.executable


def call(*args, capture=False):
    env = {**os.environ,'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1',
           'PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1'}
    return subprocess.run([str(v) for v in args],cwd=ROOT,env=env,check=True,
                          encoding='utf8',stdout=subprocess.PIPE if capture else None)


def prepare_budgets(name, budgets, trials):
    """Make missing custom-cap inputs in the new output tree only."""
    pending = [k for k in budgets if not (ROOT/'results-v12'/name/k/'front.json').is_file()]
    if not pending:
        return
    base = ROOT/'results-v10'/name
    old = ROOT/'results-v11'/name
    cache = OUT/name/'source'
    custom = [k for k in pending if not (old/k/'front.json').is_file()]
    if custom:
        call(PY,'-B',ROOT/'pipeline/budget/generate.py','--base',base,'--out',cache/'v11',
             '--max-strokes',*custom,'--trials',trials)
    for source, caps in ((old,[k for k in pending if k not in custom]),(cache/'v11',custom)):
        if caps:
            call(PY,'-B',ROOT/'pipeline/local/order.py','--base',base,'--previous',source,
                 '--out',cache/'v12','--budgets',*caps)


def scene(src, args):
    name = src['id']
    data = OUT/name
    if not args.verify:
        prepare_budgets(name,args.custom,args.trials)
        call(PY,'-B',TOOL/'order_layers.py','--only',name,'--budgets',*args.budgets)
    if args.order_only:
        return
    if not args.verify or args.refresh_player:
        call(PY,'-B',TOOL/'studio/viewer.py','--data',data,'--base',ROOT/'results-v10'/name,
             '--title',Path(src['input']).name)
    test = json.loads(call('node',TOOL/'preview.cjs',data,'--check',capture=True).stdout)
    test.pop('previews',None)
    test['replay_sha256'] = hashlib.sha256((data/'replay.html').read_bytes()).hexdigest()
    (data/'playback-test.json').write_text(json.dumps(test,indent=2,ensure_ascii=False), encoding='utf8')
    print(name,'checked',list(test['replay']),flush=True)


def main(argv=None):
    catalog = json.loads((ROOT/'results-v12/manifest.json').read_bytes())
    names = [row['id'] for row in catalog['items']]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--only',nargs='+',choices=names,help='Subset of photo IDs to rebuild')
    ap.add_argument('--budgets','--max-strokes',nargs='+',default=catalog['budgets'],
                    help='Positive integer limits or unlimited. Custom limits are available in the 3D player.')
    ap.add_argument('--trials',type=int,default=3,help='Candidates per custom drawing')
    ap.add_argument('--v10',action='store_true',help='Also check the original 3D geometry')
    ap.add_argument('--jobs',type=int,default=3)
    ap.add_argument('--verify',action='store_true',help='Recheck existing files without rescheduling')
    ap.add_argument('--refresh-player',action='store_true',help='Also repack replay.html during --verify')
    ap.add_argument('--order-only',action='store_true',help='Generate the JSON, SVG and motion data only')
    ap.add_argument('--demo',action='store_true',help='Record a new MP4 of the synchronized comparison')
    args = ap.parse_args(argv)
    if min(args.jobs,args.trials)<1:
        ap.error('Choose positive jobs and trials')
    args.budgets = list(dict.fromkeys(args.budgets))
    args.custom = [cap for cap in args.budgets if cap not in catalog['budgets']]
    for cap in args.budgets:
        if cap != 'unlimited' and not (cap.isascii() and cap.isdecimal() and not cap.startswith('0')):
            ap.error('Use positive integer caps or unlimited')
    active = [r for r in catalog['items'] if not args.only or r['id'] in args.only]
    OUT.mkdir(exist_ok=True)
    if args.v10:
        call(PY,'-B',ROOT/'pipeline/checkscene.py',ROOT,'--no-write')
        call(PY,'-B',ROOT/'pipeline/checkwood.py','--wood',ROOT/'results-v10','--out',OUT/'wood-check.json')
    if not args.order_only:
        for row in active:
            for b in catalog['budgets']:
                if (args.verify or b not in args.budgets) and not (OUT/row['id']/b/'front.json').is_file():
                    ap.error('Generate all four budgets on the first build.')
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for f in as_completed([pool.submit(scene,row,args) for row in active]):
            f.result()
    if args.order_only:
        return
    manifest = make_manifest(ROOT)
    call(PY,'-B',TOOL/'legacy.py',ROOT)
    call(PY,'-B',ROOT/'gallery.py')
    call(PY,'-B',TOOL/'gallery.py',ROOT)
    if len(manifest['items']) == len(names) and all((OUT/k/'playback-test.json').is_file() for k in names):
        call(PY,'-B',TOOL/'audit.py','--root',ROOT,'--check-svg')
        call(PY,'-B',TOOL/'report.py',ROOT)
        call('node',TOOL/'checkgallery.cjs',ROOT)
        call('node',TOOL/'checksite.cjs',ROOT)
        call('node',TOOL/'checkhome.cjs',ROOT)
        if args.demo:
            call('node',TOOL/'demo.cjs',ROOT)
            call('node',TOOL/'demo.cjs',ROOT,'100')
    else:
        subset = [r['id'] for r in active]
        call(PY,'-B',TOOL/'audit.py','--root',ROOT,'--only',*subset,'--check-svg',
             '--out',OUT/'audit-subset.json')
    print(ROOT/'index.html')


if __name__ == '__main__':
    main()
