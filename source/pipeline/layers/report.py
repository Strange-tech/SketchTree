"""Write per-photo paired measurements and verify the comparison links."""
from __future__ import annotations
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

def signature(f):
    h = sha256()
    with f.open('rb') as stream:
        for chunk in iter(lambda:stream.read(2**20),b''):
            h.update(chunk)
    return h.hexdigest()


def export(root):
    out = root/'results-v12.5'
    audit = json.loads((out/'audit.json').read_bytes())
    scenes = json.loads((out/'manifest.json').read_bytes())['items']
    lookup = {(d['id'],d['budget']): d for d in audit['items']}
    fields = ['id','budget','draws','erasures','unique_clusters','visits_12_5',
              'outline_end','tone_end','detail_end','edge_coverage_12','edge_coverage_12_5',
              'mean_lift_12','mean_lift_12_5','over100_12','over100_12_5','pixel_mae']
    with (out/'measurements.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w = csv.writer(f)
        w.writerow(fields)
        for scene in scenes:
            name = scene['id']
            for cap,variant in scene['variants'].items():
                d = lookup[name,cap]
                for key in ['svg','preview','replay','events','motion']:
                    for record in [variant,variant['baseline']]:
                        if key in record and not (root/record[key].split('#')[0]).is_file():
                            raise FileNotFoundError(record[key])
                if signature(root/variant['svg']) != variant['sha256']:
                    raise ValueError(f'{name}/{cap} stale SVG')
                path = d['crown_draw_only']
                w.writerow([name,cap,d['draws'],d['erases'],d['clusters'],d['visits'],
                            *[d['layers'][layer]['draw_end'] for layer in ['outline','tone','detail']],
                            d['outline']['before']['coverage'],d['outline']['after']['coverage'],
                            path['before']['mean'],path['after']['mean'],
                            path['before']['over100'],path['after']['over100'],d['pixels']['mae']])
    print('Paired measurements',len(lookup))


def check_baseline(root):
    baseline = root/'results-v12.5/v12-files.json'
    if not baseline.is_file():
        return
    stamps = json.loads(baseline.read_bytes())
    for name,expected in stamps.items():
        # At promotion the byte-for-byte V12 homepage was kept beside the current one.
        archived = 'index-v12.html' if name=='index.html' else name
        if signature(root/archived) != expected:
            raise ValueError('Baseline has changed since the 12.5 experiment: '+name)
    print('Verified original gallery and V12 files',len(stamps))


if __name__=='__main__':
    root = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[2]
    export(root)
    check_baseline(root)
