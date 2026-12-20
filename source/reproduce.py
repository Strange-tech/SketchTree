"""Recompute the layer schedule from public replay geometry without Blender."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

from pipeline.layers.order_layers import PRESETS, flip, schedule_layers, vector
from pipeline.layers.audit import check_events, check_layers

HERE = Path(__file__).resolve().parent
DOCS = HERE.parent/'docs'
CENTERS = json.loads((HERE/'pipeline/centroids.json').read_bytes())


def restore_strokes(record):
    """Recover V12 pressure ribbons, directions and mask targets.

    This is a scheduling input, not a reconstruction of every historical
    viewer field. The optimizer reads only the stable metadata of each group.
    """
    events = record['events']
    source = [e['sourceIndex'] for e in events]
    if sorted(source) != list(range(len(events))):
        raise ValueError('Missing or duplicate source indices')
    ordered = [None]*len(events)
    for e in events:
        d = e.copy()
        d.pop('layer', None)
        if d.pop('reversed'):
            d['d'] = flip(d['d'])
        if 'targets' in d:
            d['targets'] = [source[j] for j in d['targets']]
        ordered[d.pop('sourceIndex')] = d
    groups = {}
    for g in record['groups']:
        groups[g['cluster']] = {k:g[k] for k in (
            'cluster', 'color', 'center', 'depth', 'leaves', 'area', 'mesh', 'parent')}
    keep = ('view', 'viewBox', 'camera', 'focus', 'span', 'lighting', 'clusters', 'draws',
            'erases', 'structure', 'mass', 'budget', 'max_strokes')
    return dict({k:record[k] for k in keep}, version=12, groups=list(groups.values()), events=ordered)


def reproduce(tree, budget, *, strict=False, out=None):
    path = DOCS/'results-v12.5'/tree/'3d'/f'ink-{budget}.bin'
    with gzip.open(path, 'rt', encoding='utf8') as f:
        published = json.load(f)
    before = restore_strokes(published)
    projected = {int(k):v for k,v in CENTERS[tree].items()}
    result, _ = schedule_layers(before, tree, budget, projected)
    check_layers(result, {g['cluster']:g for g in before['groups']})
    check_events(before, result, budget)
    same = (result['events'] == published['events'] and result['layers'] == published['layers'])
    if strict and not same:
        raise ValueError('Recomputed schedule differs from the published order or directions.')
    ends = [p['drawEnd'] for p in result['layers']]
    print(f"{tree}, {budget}: {result['draws']} strokes, {result['erases']} erasures, "
          f"{result['visits']} visits, layer endpoints {ends}, published schedule match = {same}")
    if out:
        out.mkdir(parents=True, exist_ok=True)
        svg = out/'front.svg'
        vector(svg, result)
        svg.write_bytes(svg.read_bytes().replace(
            b'SketchTree 10 | Bark and branch junctions', b'SketchTree 12.5 | Layered cluster order', 1))
        (out/'front.json').write_text(json.dumps(result, separators=(',', ':'), ensure_ascii=False,
                                                allow_nan=False), encoding='utf8')
    return result


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--tree', choices=sorted(CENTERS), default='tree')
    ap.add_argument('--budget', choices=PRESETS, default='100')
    ap.add_argument('--strict', action='store_true', help='Also require exact equality of the schedule')
    ap.add_argument('--out', type=Path, help='Optional output directory for front.svg and front.json')
    args = ap.parse_args()
    reproduce(args.tree, args.budget, strict=args.strict, out=args.out)
