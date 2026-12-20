"""Independent SketchTree V12 event, lift-distance and raster audit.

Usage: python audit.py --root PROJECT [--only tree tree_7] --out audit.json

Distances are from an action's terminal pressure-ribbon cap to the next
action's starting cap. Coordinates use the 600 by 660 SVG drawing frame.
The crown includes all strokes and erasures that carry a spray ID, including
the global shade marks of V11. Both versions use exactly the same action set.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image

PRESETS = ('100', '500', '1000', 'unlimited')
THRESHOLD = 100.0


def expect(condition, note):
    if not condition:
        raise ValueError(note)


def read(path):
    return json.loads(path.read_bytes())


def ribbon(d):
    """Read only the two caps, retaining both full sides for exact comparison."""
    if not d.startswith('M') or not d.endswith('Z') or d.count('M') != 1 or d.count('L') != 1:
        raise ValueError('Expected a single closed V10/V11 quadratic pressure ribbon')
    left, right = d[1:-1].split('L')
    a = left.partition('Q')[0].split()
    b = left.rpartition('Q')[2].split()[-2:]
    c = right.partition('Q')[0].split()
    d = right.rpartition('Q')[2].split()[-2:]
    if len(a) != 2 or len(c) != 2:
        raise ValueError('Missing a pressure-ribbon cap')
    return (((float(a[0]) + float(d[0])) * .5, (float(a[1]) + float(d[1])) * .5),
            ((float(b[0]) + float(c[0])) * .5, (float(b[1]) + float(c[1])) * .5))


def reversed_shape(d):
    left, right = d[1:-1].split('L')
    return 'M' + right + 'L' + left + 'Z'


def dist(tips):
    return np.linalg.norm(tips[1:, 0] - tips[:-1, 1], axis=1)


def stats(d):
    if not d.size:
        return dict(count=0, mean=0., p90=0., max=0., over100=0, total=0.)
    return dict(count=len(d), mean=round(float(d.mean()), 6),
                p90=round(float(np.percentile(d, 90)), 6), max=round(float(d.max()), 6),
                over100=int(np.count_nonzero(d > THRESHOLD)), total=round(float(d.sum()), 6))


def compare_dist(a, b):
    old = stats(a)
    new = stats(b)
    ratio = 1. - new['total'] / old['total'] if old['total'] else 0.
    return dict(before=old, after=new, reduction=round(ratio, 6))


def visible(path):
    with Image.open(path) as im:
        if 'A' in im.getbands():
            base = Image.new('RGBA', im.size, 'white')
            base.alpha_composite(im.convert('RGBA'))
            im = base
        return np.asarray(im.convert('L'), dtype=np.int16)


def pixel_test(old, new):
    a, b = old / 'preview.png', new / 'preview.png'
    if not (a.is_file() and b.is_file()):
        return None
    x, y = visible(a), visible(b)
    expect(x.shape == y.shape, 'Inconsistent preview dimensions')
    delta = np.abs(x-y)
    return dict(width=int(x.shape[1]), height=int(x.shape[0]),
                mae=round(float(delta.mean()), 8), max=int(delta.max()),
                changed=int(np.count_nonzero(delta)),
                over8=int(np.count_nonzero(delta > 8)), over8_fraction=round(float(np.mean(delta > 8)), 10),
                over16=int(np.count_nonzero(delta > 16)), over16_fraction=round(float(np.mean(delta > 16)), 10))


def verify_groups(doc):
    ev = doc['events']
    cursor = doc['mass']
    expect(0 <= doc['structure'] <= cursor <= len(ev), 'Invalid structure/mass boundary')
    expect(all(e.get('cluster') is None for e in ev[:cursor]), 'Cluster in initial wood block')
    sprays = set()
    for g in doc['groups']:
        k = g['cluster']
        expect(k is not None and k not in sprays, f'Repeated spray {k}')
        sprays.add(k)
        expect(cursor == g['start'] < g['end'] <= len(ev), f'Group {k} has noncontiguous indices')
        block = ev[cursor:g['end']]
        expect(all(e.get('cluster') == k for e in block), f'Mixed spray IDs in group {k}')
        ncut = sum(e['kind'] == 'erase' for e in block)
        expect(ncut == g.get('erased', ncut) and all(e['kind'] == 'erase' for e in block[:ncut]),
               f'Spray {k} erases after drawing')
        cursor = g['end']
    expect(cursor == len(ev) and len(sprays) == doc['clusters'], 'Groups do not cover the entire crown')
    return len(sprays)


def count_runs(events):
    previous = None
    n = 0
    for e in events:
        k = e.get('cluster')
        if k is not None and k != previous:
            n += 1
            previous = k
    return n


def verify_svg(path, events):
    """Verify that each visible SVG stroke matches its timeline event.

    Definitions may be shared by multiple wood strokes. Resolve each mask
    reference to the corresponding event indices before comparing it.
    """
    expected = {}
    for index, event in enumerate(events):
        for target in event.get('targets', []):
            expected.setdefault(target, set()).add(index)
    masks = {}
    current = None
    defs = False
    cursor = total = 0
    for op, node in ET.iterparse(path, events=('start','end')):
        tag = node.tag.rsplit('}',1)[-1]
        if op == 'start':
            if tag == 'defs': defs = True
            if tag == 'mask':
                current = 'url(#' + node.attrib['id'] + ')'
                expect(current not in masks, 'Duplicate erase mask')
                masks[current] = set()
            continue
        if tag == 'mask': current = None
        if tag == 'defs': defs = False
        if tag in ('image', 'use', 'script', 'foreignObject'):
            raise ValueError(f'Unexpected embedded SVG element: {tag}')
        if tag == 'path' and current is not None:
            index = int(node.attrib['data-erase'])
            expect(0 <= index < len(events) and events[index]['kind'] == 'erase' and
                   events[index]['d'] == node.attrib['d'], f'Incorrect SVG erase path {index}')
            masks[current].add(index)
        elif tag == 'path' and not defs:
            while cursor < len(events) and events[cursor]['kind'] == 'erase':
                cursor += 1
            expect(cursor < len(events), 'Unexpected SVG stroke')
            e = events[cursor]
            expect(node.get('id') == f'e{cursor}', f'Incorrect SVG event ID at {cursor}')
            expect(e['d'] == node.attrib['d'] and float(node.attrib['opacity']) == e['a'],
                   f'SVG and playback differ at event {cursor}')
            ref = node.get('mask')
            actual = masks[ref] if ref else set()
            expect(actual == expected.get(cursor, set()), f'Incorrect mask for event {cursor}')
            total += 1
            cursor += 1
        node.clear()
    expect(total == sum(e['kind'] == 'draw' for e in events), 'Missing SVG strokes')
    return dict(paths=total, masks=len(masks))


def verify_pair(src, dst, name, budget, check_svg=False):
    old = read(src/'front.json')
    # Drop oversized auxiliary isolated studies before reading the second tree.
    old.pop('groups', None)
    new = read(dst/'front.json')
    for g in new['groups']:
        g.pop('full', None)
        g.pop('form', None)
    a, b = old['events'], new['events']
    n = len(a)
    expect(n == len(b) and n > 0, 'Changed number of actions')
    expect(new['version'] == 12 and new['view'] == old['view'], 'Incorrect version or camera view')
    for key in ('camera', 'viewBox', 'span', 'draws', 'erases'):
        expect(old[key] == new[key], 'Changed '+key)
    expect(new['draws']+new['erases'] == n, 'Action totals disagree')
    if budget != 'unlimited':
        expect(new['draws'] <= int(budget), 'Stroke limit exceeded')
    order = [e['sourceIndex'] for e in b]
    expect(all(type(i) is int for i in order) and sorted(order) == list(range(n)), 'Index map is not a permutation')
    before = np.empty((n,2,2), np.float64)
    after = np.empty_like(before)
    flipped = erases = 0
    for j, e in enumerate(b):
        i = order[j]
        original = a[i]
        for attr in ('kind','mesh','cluster','a','xy','world','brush'):
            if e.get(attr) != original.get(attr):
                raise ValueError(f'Action {j} changed {attr} of source {i}')
        shape = original['d']
        endpoints = ribbon(shape)
        before[i] = endpoints
        if e['d'] == shape:
            after[j] = endpoints
        elif e['d'] == reversed_shape(shape):
            after[j] = endpoints[::-1]
            flipped += 1
        else:
            raise ValueError(f'Action {j} changed geometry of source {i}')
        if e['kind'] == 'erase':
            erases += 1
            ids = e['targets']
            expect(ids and all(0 <= t < new['structure'] <= j for t in ids), f'Invalid erasure at {j}')
            expect(sorted(order[t] for t in ids) == sorted(original['targets']), f'Changed erase targets at {j}')
            expect(e['behind'] == original['behind'] and all(b[t]['mesh'] == e['behind'] for t in ids),
                   f'Erasure affects a different branch at {j}')
        elif e['kind'] != 'draw':
            raise ValueError(f'Unknown action {j}')
    expect(new['erases'] == erases, 'Eraser count mismatch')
    expect(np.isfinite(after).all(), 'Invalid stroke endpoint')
    cam = np.asarray(new['camera'])
    pts = np.asarray([e['world'] for e in b], dtype=float)
    uv = np.asarray([e['xy'] for e in b], dtype=float)
    projected = (pts @ cam[:2,:3].T + cam[:2,3])*[1,-1]*(660./new['span']) + [300,330]
    error = float(np.linalg.norm(projected-uv, axis=1).max())
    expect(error < .011, f'3D anchor error {error}')
    clusters = verify_groups(new)
    crown = np.asarray([e.get('cluster') is not None for e in a])
    draw = np.asarray([e['kind'] == 'draw' for e in a])
    result = dict(id=name, budget=budget, draws=n-erases, erases=erases, reversed=flipped, clusters=clusters,
                  before_visits=count_runs(a), after_visits=count_runs(b),
                  max_anchor_error=round(error, 8), pixels=pixel_test(src,dst))
    if check_svg:
        result['svg'] = verify_svg(dst/'front.svg', b)
    metrics = {}
    for key, use in [('all', np.ones(n,bool)), ('crown', crown), ('wood', ~crown),
                     ('draw_only', draw), ('crown_draw_only', draw & crown)]:
        d1 = dist(before[use])
        d2 = dist(after[use[order]])
        result[key] = compare_dist(d1,d2)
        if key in ('all','crown'):
            metrics[key] = (d1,d2)
    return result, metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--only', nargs='+')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--budgets', nargs='+', default=PRESETS)
    parser.add_argument('--check-svg', action='store_true', help='Also check path order, opacity and erase masks in each output SVG')
    args = parser.parse_args()
    root = args.root.resolve()
    cases = args.only or sorted(p.name for p in (root/'results-v12').glob('*') if p.is_dir() and p.name.startswith('tree'))
    if not cases:
        parser.error('No samples selected')
    output = dict(ok=True, coordinate_system='600 x 660 SVG units',
                  pen_lift='distance between consecutive pressure-ribbon end and start cap midpoints',
                  crown='all actions with a projected cluster ID, including mass and eraser actions',
                  image_error='8-bit luminance on white; over8 and over16 are absolute gray-level differences',
                  items=[], summary={})
    metrics = {cap:{k:[] for k in ('all','crown')} for cap in args.budgets}
    for name in cases:
        for cap in args.budgets:
            t = time.perf_counter()
            src = root/'results-v10'/name if cap == 'unlimited' else root/'results-v11'/name/cap
            dst = root/'results-v12'/name/cap
            try:
                row, values = verify_pair(src,dst,name,cap,args.check_svg)
            except Exception as exc:
                raise ValueError(f'{name}/{cap}: {exc}') from exc
            output['items'].append(row)
            for k in values:
                metrics[cap][k].append(values[k])
            avg = row['all']
            print(name,cap,avg['before']['mean'],'->',avg['after']['mean'],f'{time.perf_counter()-t:.2f}s',flush=True)
    for cap, sections in metrics.items():
        summary = {}
        for k, pairs in sections.items():
            summary[k] = compare_dist(np.concatenate([a for a,b in pairs]), np.concatenate([b for a,b in pairs]))
        rows = [r for r in output['items'] if r['budget']==cap]
        summary['images'] = len(rows)
        summary['improved'] = sum(r['all']['reduction'] > 0 for r in rows)
        summary['crown_improved'] = sum(r['crown']['reduction'] > 0 for r in rows)
        summary['preview_count'] = sum(r['pixels'] is not None for r in rows)
        summary['visits_before'] = sum(r['before_visits'] for r in rows)
        summary['visits_after'] = sum(r['after_visits'] for r in rows)
        frames = [r['pixels'] for r in rows if r['pixels'] is not None]
        if frames:
            summary['mean_pixel_mae'] = round(float(np.mean([p['mae'] for p in frames])), 8)
            summary['max_pixel_diff'] = max(p['max'] for p in frames)
            summary['over8_pixels'] = sum(p['over8'] for p in frames)
        output['summary'][cap] = summary
    args.out.parent.mkdir(exist_ok=True,parents=True)
    args.out.write_text(json.dumps(output,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    print('Checked',len(output['items']),'drawings;',args.out)


if __name__ == '__main__':
    main()
