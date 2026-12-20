"""SketchTree 11. Generate real capped pressure drawings on a shared V10 scene."""
from pathlib import Path
from collections import Counter,defaultdict
import argparse,json,sys,hashlib,shutil
import numpy as np
import cv2

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'engine'))
sys.path.insert(0,str(HERE))
from canopy import Crown,blur
import branches

def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf-8')

def svg(path,doc):
    lines=['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1320" viewBox="0 0 600 660">',
           f'<title>SketchTree 11 · {doc["draws"]} strokes</title>',
           '<rect width="600" height="660" fill="white"/>','<g fill="black">']
    for i,e in enumerate(doc['events']):
        mesh=e['mesh']
        group=f' data-cluster="{e["cluster"]}"' if e['cluster'] is not None else ''
        xyz=' '.join(map(str,e['world']))
        phase='wood' if i<doc['structure'] else 'mass' if i<doc['mass'] else 'detail'
        lines.append(f'<path id="e{i}" data-mesh="{mesh}" data-world="{xyz}" data-brush="{e["brush"]}" data-phase="{phase}"{group} opacity="{e["a"]}" d="{e["d"]}"/>')
    lines+=['</g>','</svg>']
    path.write_text('\n'.join(lines),encoding='utf-8',newline='\n')

def rating(c,limit):
    """Lower is better. Model only pen coverage at two viewing distances.
    Avoid penalising the intentional extra white paper of an economical sketch.
    This heuristic compares trials at the same cap, never across budgets.
    """
    target=c.needed
    keep=c.used
    cost=0.
    for sigma,weight in [(3.8,.46),(12.,.54)]:
        a,b=blur(target,sigma),blur(keep,sigma)
        # Calibrate the global graphite level, retain differences in local contrast.
        beta=np.clip(float((a*b).sum()/((b*b).sum()+1e-6)),.68,1.75)
        cost+=weight*float(((a-beta*b)**2).sum()/max(1.,(a*a).sum()))
    spill=float((keep*np.clip(1.-c.cover*4,0,1)).sum()/max(1.,keep.sum()))
    rim=blur(c.leaf,4.4)
    edges=(rim>.10)&(rim<.32)
    lost=float(np.mean(blur(keep,4.6)[edges]<.023)) if edges.any() else 0.
    return round(cost+.27*spill+.095*lost,7)

def ordered(doc,wood,foliage,maximum,search):
    structure=len(wood)
    mass=[e for e in foliage if e.get('phase')=='mass']
    details=defaultdict(list)
    allmarks=defaultdict(list)
    for e in foliage:
        n=e['cluster']
        allmarks[n].append(e)
        if e.get('phase')!='mass':details[n].append(e)
    events=wood+mass
    boundary=len(events)
    groups=[]
    for old in doc['groups']:
        n=old['cluster']
        if not details[n]: continue
        start=len(events)
        events+=details[n]
        active=allmarks[n]
        group={k:old[k] for k in ('cluster','color','center','depth','leaves','area','mesh','parent')}
        # A long contour can extend beyond the original spray. Frame the
        # complete stroke rather than cutting its tips off in the solo player.
        ext=np.asarray([e['bounds'] for e in active])
        x,y=ext[:,:2].min(0)-4
        u,v=ext[:,2:].max(0)+4
        group.update(start=start,end=len(events),erased=0,box=[int(z) for z in (x,y,max(8,u-x),max(8,v-y))])
        group['full']=[{'d':e['d'],'a':e['a']} for e in active]
        group['form']=[{'d':e['d'],'a':e['a']} for e in active if e['brush'] in ('fold line','crown edge')] or group['full']
        groups.append(group)
    assert 0<len(events)<=maximum and len(events)==structure+len(foliage)
    assert all(e['kind']=='draw' and e['d'].count('M')==e['d'].count('L')==e['d'].count('Z')==1 for e in events)
    assert len({e['d'] for e in events})==len(events)
    return dict(version=11,view='front',viewBox=doc['viewBox'],camera=doc['camera'],span=doc['span'],
                focus=doc['focus'],lighting=doc['lighting'],events=events,groups=groups,
                draws=len(events),erases=0,clusters=len(groups),structure=structure,mass=boundary,
                max_strokes=maximum,budget=dict(max_strokes=maximum,allocation=dict(wood=structure,
                mass=len(mass),detail=len(events)-boundary),source='SketchTree 10',selection=search,
                touched_clusters=len(allmarks),brushes=dict(Counter(e['brush'] for e in events))))

def sketch(crown,cap,trials):
    if cap<1: raise ValueError('max_strokes must be positive')
    doc=crown.doc
    # Default budgets reserve 25, 68 and 130 strokes. Medium values interpolate.
    # Higher limits reinvest remaining strokes in individual V10 marks.
    ruling=min(cap,1000)
    nwood=round(np.interp(ruling,[1,4,12,30,100,500,1000],[0,1,4,9,25,68,130]))
    wood=branches.build(crown.base,doc,nwood)
    seed=crown.seed
    runs=[]
    for i in range(trials):
        crown.seed=seed+104729*i
        marks=crown.build(ruling,ruling-len(wood))
        score=rating(crown,ruling)
        runs.append((score,i,marks))
    crown.seed=seed
    score,chosen,marks=min(runs,key=lambda r:r[0])
    if cap>ruling:
        # At large caps use actual visible V10 pressure marks for refinements
        # only, excluding the old skeleton, which requires later erasures.
        room=cap-len(wood)-len(marks)
        pool=[e for e in doc['events'][doc['structure']:] if e['kind']=='draw' and e.get('cluster') is not None]
        def value(e):
            x,y,u,v=e['bounds']
            return e['a']*((u-x)**2+(v-y)**2)**.31
        pool.sort(key=value,reverse=True)
        seen={e['d'] for e in marks+wood}
        for e in pool:
            if room<=0:break
            if e['d'] not in seen:
                marks.append(e)
                seen.add(e['d']);room-=1
    return ordered(doc,wood,marks,cap,dict(chosen=chosen,cost=score,costs=[r[0] for r in runs],
                          seed=seed+ruling+104729*chosen))

def build(base,out,caps=(100,500,1000),trials=3):
    if trials<1:raise ValueError('Choose at least one trial.')
    cv2.setNumThreads(1)
    doc=json.loads((base/'front.json').read_bytes())
    if doc.get('version')!=10:raise ValueError('Expected a SketchTree 10 result')
    c=Crown(base,doc)
    for cap in caps:
        if cap<=0:raise ValueError('Budget must be positive')
        dst=out/str(cap)
        dst.mkdir(exist_ok=True,parents=True)
        if cap>=doc['draws']:
            # A non-binding cap means exactly the original drawing.
            data=dict(doc,version=11,max_strokes=cap)
            shutil.copyfile(base/'front.svg',dst/'front.svg')
        else:
            data=sketch(c,cap,trials)
            svg(dst/'front.svg',data)
        save(dst/'front.json',data)
        print(base.name,cap,data['draws'],data['clusters'],data.get('budget',{}).get('selection',{}),flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--base',type=Path,required=True,help='V10 scene directory')
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--max-strokes',nargs='+',type=int,default=[100,500,1000])
    ap.add_argument('--trials',type=int,default=3)
    a=ap.parse_args()
    if a.base.resolve()==a.out.resolve():ap.error('Keep the source and output separate.')
    build(a.base.resolve(),a.out.resolve(),a.max_strokes,a.trials)
