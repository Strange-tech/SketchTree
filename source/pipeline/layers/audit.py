"""Check that the 12.5 experiment changes the schedule, not the ink.

python pipeline/layers/audit.py --root . --out results-v12.5/audit.json --check-svg

The timing comparison uses equal *draw* counts. Erasure motion is measured
in the all-action series but excluded from draw-only comparisons. The crown
envelope comes from the original Blender camera, independent of brush labels.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Reuse the geometry, SVG-mask and luminance readers from the V12 audit.
# No imports from either route planner, renderer or playback code.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local.audit import (PRESETS, compare_dist, dist, expect, pixel_test, read,
                         reversed_shape, ribbon, stats, verify_svg)

LAYERS = ('outline', 'tone', 'detail')
RADIUS = 8  # in the original 600 x 660 drawing frame


def model_outline(scene_file):
    """Unique outermost foliage pixels seen from left, right, top or bottom."""
    with np.load(scene_file) as scene:
        foliage = scene['object_id'] >= 500
        cam, span = scene['camera'], float(scene['span'].item())
    expect(foliage.shape == (1320, 1200) and foliage.any(), 'Missing camera-space foliage')
    height, width = foliage.shape
    y = np.flatnonzero(foliage.any(axis=1))
    x = np.flatnonzero(foliage.any(axis=0))
    edge = np.zeros_like(foliage)
    edge[y, foliage.argmax(axis=1)[y]] = True
    edge[y, width - 1 - foliage[:, ::-1].argmax(axis=1)[y]] = True
    edge[foliage.argmax(axis=0)[x], x] = True
    edge[height - 1 - foliage[::-1, :].argmax(axis=0)[x], x] = True
    return np.where(edge), cam, span


def footprint(edge, drawn):
    """Approximate filled pressure ribbons at the Blender raster resolution.

    Sample both ends and the midpoint of each quadratic segment. Ignore ink
    tone and exclude wood. Erasers in this renderer can only target wood.
    """
    canvas = Image.new('L', (1200, 1320))
    ink = ImageDraw.Draw(canvas)
    clusters = set()
    edge_strokes = 0
    for e in drawn:
        if e['cluster'] is None or e['a'] <= 0:
            continue
        clusters.add(e['cluster'])
        edge_strokes += e['brush'] == 'crown edge'
        points = []
        for side in e['d'][1:-1].split('L'):
            v = np.fromstring(side.replace('Q', ' '), sep=' ').reshape(-1, 2)
            v[1::2] = .25 * (v[:-1:2] + v[2::2]) + .5 * v[1::2]
            points.extend((v * 2).astype(int).ravel().tolist())
        ink.polygon(points, fill=1)
    # Each sampled silhouette pixel has one vote even at the image margin.
    r = 2 * RADIUS
    y, x = edge
    dy, dx = np.where(np.sum(np.mgrid[-r:r+1, -r:r+1] ** 2, axis=0) <= r*r)
    nearby = np.pad(np.asarray(canvas), r)[y[:, None] + dy, x[:, None] + dx]
    hits = int(nearby.any(axis=1).sum())
    return dict(clusters=len(clusters), crown_edge_strokes=edge_strokes,
                covered_pixels=hits, coverage=round(hits / len(y), 8))


def check_layers(new, original_groups):
    events, wood = new['events'], new['mass']
    expect(0 <= new['structure'] <= wood <= len(events), 'Invalid wood boundaries')
    expect(all(e['cluster'] is None and e['kind'] == 'draw' for e in events[:wood]),
           'Foliage in initial wood block')
    expect([p['id'] for p in new['layers']] == list(LAYERS), 'Unexpected layers or order')
    start = draws = 0
    for stage in new['layers']:
        layer, end = stage['id'], stage['end']
        expect(stage['label'] and stage['start'] == start <= end <= len(events),
               f'Gap or overlap at {layer}')
        expect(stage['drawStart'] == draws, f'Bad draw offset at {layer}')
        expect(stage['visits'] == sum(g['layer'] == layer for g in new['groups']),
               f'Wrong visit count in {layer}')
        for e in events[start:end]:
            expect(e['layer'] == layer, f'Wrong event layer in {layer}')
            if e['cluster'] is not None and e['kind'] == 'draw':
                if e['brush'] == 'crown edge':
                    expected = 'outline'
                elif e['brush'] in ('broad shade', 'mass tone', 'turn hatch'):
                    expected = 'tone'
                else:
                    expected = 'detail'
                expect(layer == expected, f"Wrong layer for {e['brush']}")
            draws += e['kind'] == 'draw'
        expect(stage['drawEnd'] == draws, f'Bad draw count at {layer}')
        start = end
    expect(start == len(events) and draws == new['draws'], 'Incomplete layer timeline')
    expect(wood <= new['layers'][0]['end'], 'Wood not contained in initial pass')

    seen, visits = set(), set()
    start = wood
    for g in new['groups']:
        layer, k, end = g['layer'], g['cluster'], g['end']
        expect(k in original_groups and (layer, k) not in visits, f'Invalid revisit {layer}/{k}')
        expect(g['start'] == start < end <= len(events), f'Gap in visits at {layer}/{k}')
        for key in ('mesh', 'parent', 'center', 'depth', 'leaves', 'area'):
            expect(g[key] == original_groups[k][key], f'Changed 3D mapping for {k}: {key}')
        block = events[start:end]
        expect(all(e['cluster'] == k and e['layer'] == layer for e in block), 'Mixed visit')
        erased = sum(e['kind'] == 'erase' for e in block)
        expect(g['erased'] == erased and all(e['kind'] == 'erase' for e in block[:erased]),
               f'Erasure follows ink in {layer}/{k}')
        expect(not erased or k not in seen, f'Erasure after previous visit for {k}')
        expect(len(g['full']) == len(block) - erased and
               all(p['d'] == e['d'] and p['a'] == e['a'] for p, e in zip(g['full'], block[erased:])),
               f'Isolated study differs from visit at {layer}/{k}')
        visits.add((layer, k))
        seen.add(k)
        start = end
    expect(start == len(events) and seen == set(original_groups), 'Incomplete crown timeline')
    expect(new['clusters'] == len(seen), 'Expected a unique cluster count')
    expect(new['visits'] == len(visits), 'Incorrect visit total')


def check_events(old, new, cap):
    src, dst = old['events'], new['events']
    n = len(src)
    expect(old['version'] == 12 and new['version'] == 12.5, 'Unexpected version')
    for key in ('camera', 'view', 'span', 'viewBox', 'focus', 'lighting', 'structure', 'mass',
                'clusters', 'draws', 'erases', 'max_strokes'):
        expect(old[key] == new[key], 'Changed ' + key)
    expect(n == len(dst) == new['draws'] + new['erases'], 'Action totals differ')
    if cap != 'unlimited':
        expect(new['draws'] <= int(cap) and not new['erases'], 'Budget error')
    order = [e['sourceIndex'] for e in dst]
    expect(all(type(i) is int for i in order) and sorted(order) == list(range(n)),
           'Invalid event permutation')
    expect(order[:new['mass']] == list(range(new['mass'])), 'Changed wood prefix order')
    a = np.empty((n, 2, 2), float)
    b = np.empty_like(a)
    for j, (e, i) in enumerate(zip(dst, order)):
        orig = src[i]
        for key, value in orig.items():
            if key not in ('sourceIndex', 'reversed', 'd', 'targets') and e[key] != value:
                raise ValueError(f'Changed {key} in source action {i}')
        expect(type(e['reversed']) is bool, f'Missing direction for action {j}')
        d = reversed_shape(orig['d']) if e['reversed'] else orig['d']
        expect(e['d'] == d, f'Changed geometry or direction at action {j}')
        a[i] = ribbon(orig['d'])
        b[j] = a[i, ::-1] if e['reversed'] else a[i]
        if e['kind'] == 'erase':
            targets = e['targets']
            expect(targets and all(0 <= t < new['structure'] <= j and dst[t]['kind'] == 'draw'
                                   and dst[t]['mesh'] == e['behind'] for t in targets),
                   f'Invalid erasure order or branch at {j}')
            expect(sorted(order[t] for t in targets) == sorted(orig['targets']),
                   f'Changed targets at {j}')
        else:
            expect(e['kind'] == 'draw' and not e.get('targets'), 'Unexpected action')
    expect(np.isfinite(b).all(), 'Invalid endpoint')
    cam = np.asarray(new['camera'])
    points = np.asarray([e['world'] for e in dst], dtype=float)
    uv = np.asarray([e['xy'] for e in dst], dtype=float)
    xy = (points @ cam[:2, :3].T + cam[:2, 3]) * [1, -1] * (660 / new['span']) + [300, 330]
    error = float(np.linalg.norm(xy - uv, axis=1).max())
    expect(error < .011, f'3D anchor projection error {error}')
    return a, b, round(error, 8)


def evaluate(root, name, cap, model, args):
    src = root / 'results-v12' / name / cap
    dst = root / 'results-v12.5' / name / cap
    edge, camera, span = model
    old = read(src / 'front.json')
    expect(np.allclose(old['camera'], camera) and abs(span - old['span']) < 1e-5,
           'The contour reference uses a different camera')
    original = {g['cluster']: g for g in old.pop('groups')}
    for g in original.values():
        g.pop('form', None)
        g.pop('full', None)
    new = read(dst / 'front.json')
    check_layers(new, original)
    a, b, error = check_events(old, new, cap)
    wood = new['mass']
    row = dict(id=name, budget=cap, draws=new['draws'], erases=new['erases'],
               clusters=new['clusters'], visits=len(new['groups']), max_anchor_error=error,
               reversed=sum(e['reversed'] for e in new['events']))
    if args.check_svg:
        row['svg'] = verify_svg(dst / 'front.svg', new['events'])
    if not args.skip_pixels:
        pix = pixel_test(src, dst)
        expect(pix is not None, 'Missing preview PNG')
        expect(pix['mae'] <= .25 and pix['over16_fraction'] <= .001,
               f'Final raster differs materially: {pix}')
        row['pixels'] = pix
    prev = [e for e in old['events'] if e['kind'] == 'draw']
    curr = [e for e in new['events'] if e['kind'] == 'draw']
    cutoff = new['layers'][0]['drawEnd']
    row['outline'] = dict(draws=cutoff, samples=len(edge[0]),
                          before=footprint(edge, prev[:cutoff]), after=footprint(edge, curr[:cutoff]))
    x = a[[e['kind'] == 'draw' for e in old['events']]]
    y = b[[e['kind'] == 'draw' for e in new['events']]]
    distances = dict(all=(dist(a), dist(b)), crown=(dist(a[wood:]), dist(b[wood:])),
                     crown_draw_only=(dist(x[wood:]), dist(y[wood:])))
    for section, pair in distances.items():
        row[section] = compare_dist(*pair)
    row['layers'] = {}
    action_lifts = dist(b)
    for stage in new['layers']:
        layer = stage['id']
        start, end = max(wood, stage['drawStart']), stage['drawEnd']
        distances[layer] = dist(x[start:end]), dist(y[start:end])
        boundaries = action_lifts[max(0, wood-1, stage['start']-1):max(0, stage['end']-1)]
        row['layers'][layer] = dict(draws=end - start, draw_end=end,
            visits=sum(g['layer'] == layer for g in new['groups']),
            equal_draw_interval=compare_dist(*distances[layer]),
            actions_with_entry=stats(boundaries))
    return row, distances


def summarize(rows, pairs):
    summary = dict(images=len(rows),
                   max_anchor_error=max(r['max_anchor_error'] for r in rows),
                   visits_before=sum(r['clusters'] for r in rows),
                   visits_after=sum(r['visits'] for r in rows),
                   outline_coverage={s: round(float(np.mean([r['outline'][s]['coverage']
                                      for r in rows])), 8) for s in ('before', 'after')})
    for key in pairs[0]:
        summary[key] = compare_dist(*(np.concatenate([v[key][i] for v in pairs]) for i in (0, 1)))
    if 'pixels' in rows[0]:
        summary.update(mean_pixel_mae=round(float(np.mean([r['pixels']['mae'] for r in rows])), 8),
                       max_pixel_mae=max(r['pixels']['mae'] for r in rows),
                       max_pixel_diff=max(r['pixels']['max'] for r in rows),
                       over16_pixels=sum(r['pixels']['over16'] for r in rows))
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', type=Path, default=Path.cwd())
    ap.add_argument('--out', type=Path, default=Path('results-v12.5/audit.json'))
    ap.add_argument('--only', nargs='+')
    ap.add_argument('--budgets', nargs='+', default=PRESETS)
    ap.add_argument('--check-svg', action='store_true')
    ap.add_argument('--skip-pixels', action='store_true', help='Use before generating previews')
    args = ap.parse_args()
    root = args.root.resolve()
    names = args.only or sorted(p.name for p in (root / 'results-v12').glob('tree*') if p.is_dir())
    if not names:
        ap.error('No V12 samples found')
    report = dict(ok=True, before=12, after=12.5, check_svg=args.check_svg,
                  check_pixels=not args.skip_pixels, items=[], summary={},
                  distances='End cap to next start cap in 600 x 660 SVG units. over100 counts lifts > 100 units.',
                  crown='Includes erasers. crown_draw_only skips erasers. Neither includes the wood-to-crown lift.',
                  layers='V12.5 crown draw intervals vs the same draw intervals in V12. Entry lifts excluded unless named.',
                  outline='Fraction of unique visible Blender foliage extrema per row and column within 8 SVG units of early leaf ink, at equal draws. Approximate ribbon geometry, independent of opacity. Summary averages images equally.',
                  pixels='Absolute differences in 8-bit luminance over white. Require MAE <= 0.25 and <= 0.1% differing by >16.')
    pairs = {cap: [] for cap in args.budgets}
    for name in names:
        model = model_outline(root / 'results-v10' / name / 'front-layers.npz')
        for cap in args.budgets:
            try:
                row, values = evaluate(root, name, cap, model, args)
            except Exception as exc:
                raise ValueError(f'{name}/{cap}: {exc}') from exc
            report['items'].append(row)
            pairs[cap].append(values)
        print('Checked', name, flush=True)
    for cap, values in pairs.items():
        rows = [r for r in report['items'] if r['budget'] == cap]
        agg = report['summary'][cap] = summarize(rows, values)
        coverage, motion = agg['outline_coverage'], agg['crown_draw_only']
        print(f"{cap}: outline {coverage['before']:.1%} -> {coverage['after']:.1%}, "
              f"mean lift {motion['before']['mean']:.2f} -> {motion['after']['mean']:.2f}, "
              f"over 100 {motion['before']['over100']} -> {motion['after']['over100']}")
    out = root / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    print('Verified', len(report['items']), 'pairs', out)


if __name__ == '__main__':
    main()
