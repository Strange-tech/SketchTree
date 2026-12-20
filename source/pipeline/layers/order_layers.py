"""SketchTree 12.5: three screen-space passes over the same V12 strokes."""
from __future__ import annotations
import argparse
import sys
import time
from collections import defaultdict
from pathlib import Path

if __name__ == '__main__' and not sys.flags.no_user_site and 'anaconda' in sys.executable.lower():
    import subprocess
    if subprocess.run([sys.executable, '-s', '-c', 'import importlib.util as i;assert i.find_spec("numba")']).returncode == 0:
        sys.exit(subprocess.call([sys.executable, '-s', '-B', str(Path(__file__).resolve()), *sys.argv[1:]]))

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'local'))
import numpy as np
from order import centers, compact, encode, endpoints, flip, packet, read, solve, vector

LAYERS = (('outline', 'Outline'), ('tone', 'Shading'), ('detail', 'Details'))
PRESETS = ('100', '500', '1000', 'unlimited')


def layer_index(e):
    if e['cluster'] is None or e['brush'] == 'crown edge':
        return 0
    if e['brush'] in ('broad shade', 'mass tone', 'turn hatch'):
        return 1
    return 2


def passes(events):
    """The first visit to a spray also cuts away any occluded wood."""
    buckets = [defaultdict(list) for _ in LAYERS]
    first = {}
    for i, e in enumerate(events):
        k = e['cluster']
        if k is None or e['kind'] == 'erase':
            continue
        l = layer_index(e)
        first[k] = min(l, first.get(k, l))
        buckets[l][k].append(i)
    for i, e in enumerate(events):
        if e['kind'] == 'erase':
            k = e['cluster']
            buckets[first.get(k, 1)][k].append(i)
    return buckets


def visit(src, events, start, layer, center):
    g = {key: src[key] for key in ('cluster','color','center','depth','leaves','area','mesh','parent')}
    g.update(start=start, end=start+len(events), screen=compact(center), layer=layer,
             erased=sum(e['kind'] == 'erase' for e in events))
    box = np.array([e['bounds'] for e in events])
    x, y = box[:, :2].min(0) - 4
    u, v = box[:, 2:].max(0) + 4
    g['box'] = [int(z) for z in (x,y,max(8,u-x),max(8,v-y))]
    # The isolated study must only show ink belonging to this visit.
    g['full'] = [dict(d=e['d'], a=e['a']) for e in events if e['kind'] == 'draw']
    g['form'] = [dict(d=e['d'], a=e['a']) for e in events if e['brush'] in ('crown edge','fold line')] or g['full']
    return g


def joint_route(ports,blocks,projected,layer_no):
    """Sparse budgets: choose all switches between layers along with the route.

    Allow a forward step only after the previous pass is exhausted. The seed
    route uses a lexicographic preference; a backward edge costs infinity
    during local optimization. No annealing step can shuffle the three phases.
    """
    from solver import connections, inside, schedule
    n = len(blocks)
    counts = np.array([len(b) for b in blocks],dtype='i')
    width = counts.max()
    entries = np.full((n,width),-1,dtype='i')
    exits = entries.copy()
    costs = np.zeros((n,width),'d')
    for i,variants in enumerate(blocks):
        for j,route in enumerate(variants):
            entries[i,j] = route[0]
            exits[i,j] = route[-1]^1
            costs[i,j] = inside(ports,route)
        costs[i,:len(variants)] -= costs[i,:len(variants)].min()
    links, guide = connections(ports,np.asarray(projected,'d'),entries,exits,counts,costs)
    levels = np.array(layer_no)
    for i in range(n):
        # Boost the penalty for isolated long moves in a sparse drawing.
        gap = np.linalg.norm(ports[exits[i],:2][None,:,None,:] -
                             ports[entries,:2][:,None,:,:],axis=3)
        links[i] += 2.5*np.maximum(0,gap-78)**2
        links[i, levels<levels[i]] = 1e24
        guide[i] = np.min(links[i],axis=(1,2)) + 1e9*np.maximum(0,levels-levels[i])
    best = float('inf')
    for seed in (3716, 873, 4191):
        indices, choice = schedule(links,guide,costs,counts,28000,seed)
        score = costs[indices,choice].sum()+links[indices[:-1],indices[1:],choice[:-1],choice[1:]].sum()
        if score < best:
            best = score
            sequence = [(ix,blocks[ix][c]) for ix,c in zip(indices,choice)]
    assert sequence[0][0]==0 and best<1e23
    return sequence[1:]


def schedule_layers(doc, name, cap, projections):
    E = doc['events']
    n, wood = len(E), doc['mass']
    assert all((e['cluster'] is None) == (i < wood) for i, e in enumerate(E))
    old = {g['cluster']:g for g in doc['groups']}
    tip = np.array([endpoints(e['d']) for e in E])
    anchor = .60*np.array([e['xy'] for e in E]) + .40*tip.mean(1)
    ports = np.column_stack([tip.reshape(-1,2),np.repeat(anchor,2,axis=0)])
    layers, visits = [], []
    # Keep the shared wood construction and its mask targets intact.
    path = list(range(0, wood*2, 2))
    count = 0
    limit = None if cap == 'unlimited' else int(cap)
    buckets = passes(E)
    joint = limit == 100
    if joint:
        # Solve all passes as one constrained tour when there are few
        # neighbours and a poor endpoint could strand the next pass.
        blocks = [[np.array([path[-1]],dtype='i')]]
        projected, keys, levels = [ports[path[-1]^1,:2]], [None], [0]
        for l, sprays in enumerate(buckets):
            for k, ids in sprays.items():
                projected.append(.75*anchor[ids].mean(0)+.25*np.array(projections.get(k, old[k]['center'])))
                keys.append(k)
                levels.append(l)
                blocks.append(packet(ports,ids,E,16))
        tour = joint_route(ports,blocks,projected,levels)
    for l, ((layer,label), sprays) in enumerate(zip(LAYERS,buckets)):
        start = layers[-1]['end'] if layers else 0
        # The immutable anchor is the previous layer's actual exit nib.
        if joint:
            sequence = [(i,p) for i,p in tour if levels[i]==l]
        else:
            # Very small custom caps can contain just foliage.
            blocks = [[np.array(path[-1:], dtype='i')]]
            projected = [ports[path[-1]^1, :2] if path else np.array([300.,630.])]
            keys = [None]
            for k, ids in sprays.items():
                center = projections.get(k, old[k]['center'])
                projected.append(.75*anchor[ids].mean(0) + .25*np.array(center))
                keys.append(k)
                blocks.append(packet(ports,ids,E,10))
            steps, order = solve(ports,blocks,projected,limit)
            assert order[0] == 0
            sequence = zip(order[1:],steps[1:])
        for b, route in sequence:
            visits.append((keys[b],len(path),len(path)+len(route),layer,projected[b]))
            path.extend(route.tolist())
        end_count = count + sum(E[z//2]['kind']=='draw' for z in path[start:])
        layers.append(dict(id=layer,label=label,start=start,end=len(path),
                           drawStart=count,drawEnd=end_count,visits=len(sprays)))
        count = end_count
    assert count == doc['draws'] and sorted(z//2 for z in path)==list(range(n))
    dest = {p//2:j for j,p in enumerate(path)}
    events, groups = [], []
    for layer in layers:
        for z in path[layer['start']:layer['end']]:
            i, reverse = divmod(z,2)
            e = dict(E[i], sourceIndex=i, reversed=bool(reverse), layer=layer['id'])
            if reverse:
                e['d'] = flip(e['d'])
            if 'targets' in e:
                e['targets'] = [dest[t] for t in e['targets']]
                assert all(t<len(events) for t in e['targets'])
            events.append(e)
    for k, start, end, layer, center in visits:
        groups.append(visit(old[k],events[start:end],start,layer,center))
    doc_out = dict(doc,version=12.5,events=events,groups=groups,layers=layers,visits=len(groups),
                   routing=dict(space='front orthographic camera',source_version=12,
                                wood_prefix=wood,cluster_order=[g['cluster'] for g in groups],
                                reversed_strokes=sum(p%2 for p in path)))
    # The split view uses draw counts (erasures are timestamped separately).
    # Only store one copy of the ink. Pressure ribbons have identical visible
    # geometry when the pair of outer edges is traversed in the opposite order.
    before, after, erasures = [], [], []
    draw_index, at = {}, {}
    def row(p):
        e = E[p//2]
        return compact(ports[p,:2])+compact(ports[p^1,:2])+[e['cluster'],draw_index[p//2]]
    for i, e in enumerate(E):
        if e['kind'] == 'draw':
            draw_index[i] = len(before)
            before.append(row(2*i))
        else:
            at[i] = len(before)
    for z, e in zip(path, events):
        if e['kind'] == 'draw':
            after.append(row(z)+[e['d'],e['a']])
        else:
            erasures.append(dict(d=e['d'],a=e['a'],before=at[z//2],after=len(after),
                                  targets=[draw_index[i] for i in E[z//2]['targets']]))
    motion = dict(name=name,limit=cap,structure=doc['structure'],crownStart=wood,
                  layers=layers,before=before,after=after,erasures=erasures)
    return doc_out,motion


def process(root, name, caps):
    base = root/'results-v10'/name
    prior = root/'results-v12'/name
    out = root/'results-v12.5'/name
    projections = centers(base)
    for cap in caps:
        t = time.perf_counter()
        source = prior/cap/'front.json'
        if not source.is_file() and cap not in PRESETS:
            source = out/'source'/'v12'/cap/'front.json'
        doc, motion = schedule_layers(read(source),name,cap,projections)
        folder = out/cap
        folder.mkdir(exist_ok=True,parents=True)
        (folder/'front.json').write_text(encode(doc),encoding='utf8')
        (folder/'motion.js').write_text('window.SketchTreeMotion('+encode(motion)+');', encoding='utf8')
        svg = folder/'front.svg'
        vector(svg,doc)
        svg.write_bytes(svg.read_bytes().replace(b'SketchTree 10 | Bark and branch junctions',
                                                  b'SketchTree 12.5 | Layered cluster order',1))
        print(name,cap,[l['drawEnd'] for l in doc['layers']],doc['visits'],'visits',
              round(time.perf_counter()-t,2),'s',flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2])
    ap.add_argument('--only',nargs='+',required=True)
    ap.add_argument('--budgets',nargs='+',default=PRESETS)
    args = ap.parse_args()
    for cap in args.budgets:
        if cap != 'unlimited' and not (cap.isascii() and cap.isdecimal() and not cap.startswith('0')):
            ap.error('Use positive integer caps or unlimited')
    valid = {r['id'] for r in read(args.root/'results-v12/manifest.json')['items']}
    for name in args.only:
        if name not in valid:
            ap.error('Unknown scene '+name)
        process(args.root,name,args.budgets)
