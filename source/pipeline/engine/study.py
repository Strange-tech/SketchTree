"""SVG ribbons and targeted branch erasure masks for the four tree projections."""
from collections import defaultdict

VIEWS=('front','right','back','left')

def vector(path,doc,colors=False,isolated=None,form=False):
    fills={g['cluster']:g['color'] for g in doc['groups']}
    if isolated is not None:
        g=next(g for g in doc['groups'] if g['cluster']==isolated)
        frame=' '.join(map(str,g['box']))
        actions=g['form' if form else 'full']
    else:
        frame='0 0 600 660'
        actions=doc['events']
    wh=1320 if isolated is None else round(1200*g['box'][3]/g['box'][2])
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{frame}" width="1200" height="{wh}">',
            '<title>SketchTree 10 | Bark and branch junctions | '+doc['view']+'</title>']
    white='<rect x="0" y="0" width="600" height="660" fill="white"/>'
    masks=defaultdict(list)
    for j,e in enumerate(actions):
        for k in e.get('targets',[]):masks[k].append(j)
    keys={}
    parts.append('<defs>')
    for k,refs in masks.items():
        if tuple(refs) in keys:continue
        keys[tuple(refs)]=k
        parts.extend([f'<mask id="lift{k}" maskUnits="userSpaceOnUse" x="0" y="0" width="600" height="660" mask-type="luminance">',white])
        for i in refs:
            e=actions[i]
            parts.append(f'<path data-erase="{i}" data-mesh="{e["mesh"]}" d="{e["d"]}" fill="black"/>')
        parts.append('</mask>')
    parts.extend(['</defs>',white])
    for i,e in enumerate(actions):
        if e['kind']=='erase':continue
        attr=f' mask="url(#lift{keys[tuple(masks[i])]})"' if i in masks else ''
        if e['cluster'] is not None:attr+=f' data-cluster="{e["cluster"]}"'
        if e.get('phase')=='mass':attr+=f' data-phase="mass" data-value="{e["value"]}"'
        if 'occluder' in e:attr+=f' data-occluder="{e["occluder"]}" data-depth-step="{e["depthStep"]}"'
        if 'leaf' in e:attr+=f' data-leaf="{e["leaf"]}"'
        if 'shoot' in e:attr+=f' data-shoot="{e["shoot"]}"'
        xyz=' '.join(map(str,e['world']))
        color=fills.get(e['cluster'],'black') if colors else 'black'
        parts.append(f'<path id="e{i}" data-mesh="{e["mesh"]}" data-world="{xyz}" data-brush="{e["brush"]}"{attr} fill="{color}" opacity="{e["a"]}" d="{e["d"]}"/>')
    parts.append('</svg>')
    path.write_text('\n'.join(parts),encoding='utf8')
