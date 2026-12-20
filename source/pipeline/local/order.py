"""SketchTree 12. Local, camera-aware scheduling of existing pressure strokes."""
from __future__ import annotations
import sys,json,argparse,time
from pathlib import Path
from collections import defaultdict
if __name__=='__main__' and not sys.flags.no_user_site and 'anaconda' in sys.executable.lower():
    import subprocess
    if subprocess.run([sys.executable,'-s','-c','import importlib.util as i;assert i.find_spec("numba")']).returncode==0:
        sys.exit(subprocess.call([sys.executable,'-s','-B',str(Path(__file__).resolve()),*sys.argv[1:]]))
import numpy as np
from solver import walk,inside,jump,connections,schedule
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'engine'))
from study import vector

def encode(x):
    return json.dumps(x,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def read(f):return json.loads(f.read_bytes())

def endpoints(d):
    a,b=d[1:-1].split('L')
    def end(s):return list(map(float,s.rsplit('Q',1)[-1].split()[-2:]))
    ax,ay=map(float,a.split('Q',1)[0].split());bx,by=end(b)
    cx,cy=map(float,b.split('Q',1)[0].split());dx,dy=end(a)
    return [(ax+bx)*.5,(ay+by)*.5],[(cx+dx)*.5,(cy+dy)*.5]
def flip(d):
    a,b=d[1:-1].split('L')
    return 'M'+b+'L'+a+'Z'

def reversed_run(q):return (q[::-1]^1).copy()
def compact(v):return [round(float(t),3) for t in v]
def tips(ids):
    q=np.asarray(ids,dtype='i')
    return np.stack((2*q,2*q+1),axis=1).reshape(-1)
def opts(ports,ids,maximum=12):
    """Enumerate endpoint choices on small sprays, use directional candidates
    and local exchanges on dense ones. A transition never cuts a stroke."""
    n=len(ids)
    if not n:return []
    ids=np.asarray(ids,dtype='i')
    if n==1:return [np.array([2*ids[0]+k],dtype='i') for k in range(2)]
    paths={}
    def offer(route):
        route=route.astype('i',copy=False)
        pair=(int(route[0]),int(route[-1])^1)
        cost=inside(ports,route)
        if pair not in paths or cost<paths[pair][0]:
            paths[pair]=cost,route
            paths[pair[::-1]]=cost,reversed_run(route)
    ends=tips(ids)
    if n<=4:
        for a in ends:
            for b in ends:
                if b//2<=a//2:continue
                offer(walk(ports,ids,int(a),int(b)^1,5,n))
    else:
        points=ports[ends,:2]
        directions=8 if n<50 else 4 if n<115 else 2
        a=np.arange(directions)*2*np.pi/directions+.26
        lead=list(dict.fromkeys(ends[(points@np.stack([np.cos(a),np.sin(a)])).argmax(0)].tolist()))
        for first in lead:
            offer(walk(ports,ids,int(first),-1,5,min(n,44 if n>50 else 25)))
    # Keep both ends of the lowest-cost through paths.
    out=[]
    for (a,b),(score,q) in sorted(paths.items(),key=lambda x:x[1][0]):
        if a>b:continue
        out.extend([q,reversed_run(q)])
        if len(out)>=maximum:break
    return out

def branch_routes(ports,ids,events,anchor=None):
    """Start the scaffold at its base. Reserve different exit choices to
    meet a neighbouring projected spray as the canopy pass begins."""
    if not ids:return []
    ids=np.array(ids,dtype='i')
    n=len(ids);ends=tips(ids)
    xy=ports[ends,:2]
    if anchor is None:
        root=[u for u in ends if events[u//2]['mesh'].startswith('Root')]
        root=np.asarray(root if root else ends,dtype='i')
        near=root[np.argmax(ports[root,1])]
        if events[ids[0]]['mesh'].startswith('Root') and ports[ids[0]*2,1]>ports[near,1]-20:
            near=ids[0]*2
        first=int(near)
    else:
        first=int(ends[np.argmin(np.linalg.norm(xy-anchor,axis=1))])
    route=walk(ports,ids,first,-1,8,min(n,130))
    paths=[route]
    if n>2 and n<=300:
        vectors=np.arange(8)*np.pi/4
        for i in np.unique((xy@np.stack([np.cos(vectors),np.sin(vectors)])).argmax(0)):
            b=ends[i]
            if b//2!=first//2:
                paths.append(walk(ports,ids,first,int(b)^1,8,min(n,140)))
    if 3<=n<=50:
        # In the 100-stroke budget every isolated bough matters. Solve
        # orientation and order jointly for the whole wood block as well.
        movable=ids[ids!=first//2]
        entry=np.empty((n,2),dtype='i')
        entry[0]=[first,first]
        entry[1:,0]=2*movable
        entry[1:,1]=2*movable+1
        choices=np.full(n,2,dtype='i');choices[0]=1
        weights=np.zeros((n,2))
        links,guide=connections(ports,np.zeros((n,2)),entry,entry^1,choices,weights)
        targets=[-1]
        for u in np.unique((xy@np.stack([np.cos(vectors),np.sin(vectors)])).argmax(0)):
            v=int(ends[u])
            if v//2!=first//2 and ports[v,1]<ports[first,1]-65:
                targets.append(v)
        for j,final in enumerate(targets):
            link=links.copy()
            weight=weights.copy()
            if final>=0:
                last=1+int(np.where(movable==final//2)[0][0])
                link[last,:,:,:]+=30000.
                weight[last,final%2]=30000.
            order,orient=schedule(link,guide,weight,choices,8400,341+j)
            paths.append(entry[order,orient])
    return paths

def packet(ports,ids,events,max_states):
    lift=[i for i in ids if events[i]['kind']=='erase']
    if not lift:return opts(ports,ids,max_states)
    ink=[i for i in ids if events[i]['kind']!='erase']
    left=opts(ports,lift,6);right=opts(ports,ink,max_states)
    if not right:return left
    combinations=[]
    for a in left:
        for b in right:
            cost=inside(ports,a)+inside(ports,b)+jump(ports,int(a[-1])^1,int(b[0]))
            combinations.append((cost,np.r_[a,b]))
    return [c[1] for c in sorted(combinations,key=lambda e:e[0])[:max_states]]

def solve(ports,blocks,centers,limit):
    n=len(blocks)
    counts=np.array([len(b) for b in blocks],dtype='i')
    k=counts.max()
    entry=np.full((n,k),-1,dtype='i');exit=entry.copy()
    costs=np.zeros((n,k),'d')
    for i,variants in enumerate(blocks):
        for j,route in enumerate(variants):
            if len(route):
                entry[i,j]=route[0];exit[i,j]=route[-1]^1
                costs[i,j]=inside(ports,route)
        costs[i,:len(variants)]-=np.min(costs[i,:len(variants)])
    center=np.asarray(centers,'d')
    links,guide=connections(ports,center,entry,exit,counts,costs)
    attempts=27000 if limit and limit<=150 else 5100
    order,choice=schedule(links,guide,costs,counts,attempts,3716)
    return [blocks[block][ix] for block,ix in zip(order,choice)],order

def arrange(doc,base,source,camera_centers,limit):
    E=doc['events'];N=len(E)
    endpoints_list=np.array([endpoints(e['d']) for e in E])
    xy=np.array([e['xy'] for e in E])
    center=.60*xy+.40*endpoints_list.mean(1)
    ports=np.column_stack([endpoints_list.reshape(-1,2),np.repeat(center,2,axis=0)])
    # Include all the projected foliage, even clusters previously represented
    # only in the value pass. Centroids use the actual drawing camera, not Z.
    masks=defaultdict(list)
    wood=[];tone=[]
    for i,e in enumerate(E):
        if e['cluster'] is not None:masks[e['cluster']].append(i)
        elif i<doc['structure']:wood.append(i)
        else:tone.append(i)
    old={g['cluster']:g for g in doc['groups']}
    groups_original={g['cluster']:g for g in base['groups']}
    wood_paths=branch_routes(ports,wood,E)
    if tone:
        first=min(wood_paths,key=lambda q:inside(ports,q))
        nexts=branch_routes(ports,tone,E,ports[first[-1]^1,:2] if len(first) else None)
        wood_paths=[np.r_[first,u] for u in nexts]
    blocks=[wood_paths or [np.empty(0,'i')]]
    centers=[[300.,630.]]
    keys=[None]
    for k,ids in masks.items():
        # Local movement of the nib carries more weight than covered or
        # back-facing portions of a spray. Both are in the same camera frame.
        anchor=center[ids].mean(0)
        projected=camera_centers.get(k,groups_original[k]['center'])
        centers.append(.75*anchor+.25*np.array(projected))
        keys.append(k)
        blocks.append(packet(ports,ids,E,16 if limit and limit<=160 else 10))
    steps,order=solve(ports,blocks,centers,limit)
    path=np.concatenate(steps)
    assert len(path)==N and np.array_equal(np.sort(path//2),np.arange(N))
    mapping=np.empty(N,dtype='i');mapping[path//2]=np.arange(N)
    events=[]
    for z in path.tolist():
        i=z//2
        e=dict(E[i],sourceIndex=i,reversed=bool(z%2))
        if z%2:e['d']=flip(e['d'])
        if 'targets' in e:e['targets']=[int(mapping[j]) for j in e['targets']]
        events.append(e)
    start=len(steps[0]);groups=[]
    for block,ids in zip(order[1:],steps[1:]):
        k=keys[block];end=start+len(ids)
        src=old.get(k,groups_original[k])
        local=events[start:end]
        g={a:src[a] for a in ('cluster','color','center','depth','leaves','area','mesh','parent')}
        g.update(start=start,end=end,screen=compact(centers[block]),erased=sum(e['kind']=='erase' for e in local))
        bbox=np.array([e['bounds'] for e in local],dtype=int)
        a,b=bbox[:,:2].min(0)-4;x,y=bbox[:,2:].max(0)+4
        if not limit or doc['erases']:
            o,p,u,v=src['box']
            a=min(a,o);b=min(b,p);x=max(x,o+u);y=max(y,p+v)
            g.update(form=src['form'],full=src['full'])
        else:
            g['full']=[dict(d=e['d'],a=e['a']) for e in local]
            g['form']=[dict(d=e['d'],a=e['a']) for e in local if e['brush'] in ('fold line','crown edge')] or g['full']
        g['box']=[int(r) for r in (a,b,max(8,x-a),max(8,y-b))]
        groups.append(g);start=end
    assert start==len(events)
    plan=dict(doc,version=12,events=events,groups=groups,clusters=len(groups),mass=len(steps[0]),max_strokes=limit,
              routing=dict(space='front orthographic camera',source_version=doc['version'],
              cluster_order=[g['cluster'] for g in groups],reversed_strokes=int((path%2).sum()),
              wood_shade=len(tone),original_mass=doc['mass']))
    def rows(p):
        data=[]
        for z in p:
            e=E[z//2]
            if e['kind']=='erase':continue
            fields=compact(ports[z,:2])+compact(ports[z^1,:2])+[e['cluster'],int(z//2)]
            if limit and limit<=1000:fields.extend([flip(e['d']) if z%2 else e['d'],e['a']])
            data.append(fields)
        return data
    before=rows(range(0,N*2,2));after=rows(path.tolist())
    motion=dict(name=source,limit=str(limit) if limit else 'unlimited',structure=doc['structure'],
                crownStart=len(steps[0]),before=before,after=after)
    return plan,motion

def centers(folder):
    # Camera rays colliding with each 3D Spray object. Record visible
    # centroids in 600 x 660 units, not the centre of its 3D bounding box.
    with np.load(folder/'front-layers.npz') as z:
        obj=z['object_id']
    yy,xx=np.where(obj>=500);u=obj[yy,xx].astype(int)-500
    mass=np.bincount(u);X=np.bincount(u,weights=(xx+.5)*.5);Y=np.bincount(u,weights=(yy+.5)*.5)
    return {int(k):[X[k]/mass[k],Y[k]/mass[k]] for k in np.flatnonzero(mass)}

def process(base,previous,out,budgets):
    info=read(base/'front.json')
    projections=centers(base)
    for k in budgets:
        now=time.perf_counter()
        source=info if k=='unlimited' else read(previous/k/'front.json')
        plan,motion=arrange(source,info,out.name,projections,None if k=='unlimited' else int(k))
        dest=out/k;dest.mkdir(exist_ok=True,parents=True)
        (dest/'front.json').write_text(encode(plan),encoding='utf8')
        (dest/'motion.js').write_text('window.SketchTreeMotion('+encode(motion)+');',encoding='utf8')
        vector(dest/'front.svg',plan)
        p=dest/'front.svg'
        raw=p.read_bytes().replace(b'SketchTree 10 | Bark and branch junctions',b'SketchTree 12 | Screen-space order',1)
        p.write_bytes(raw)
        def metric(pts):
            q=np.array([a[:4] for a in pts])
            d=np.linalg.norm(q[:-1,2:]-q[1:,:2],axis=1)
            if not len(d):return '-'
            return [round(float(d.mean()),2),round(float(d.max()),2),int((d>100).sum())]
        print(out.name,k,'before',metric(motion['before']),'after',metric(motion['after']),plan['clusters'],'groups',round(time.perf_counter()-now,2),'sec',flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--base',type=Path,required=True,help='Original V10 scene')
    ap.add_argument('--previous',type=Path,required=True,help='Matching V11 budget folder')
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--budgets',nargs='+',default=['100','500','1000','unlimited'])
    a=ap.parse_args()
    if a.out.resolve() in [a.base.resolve(),a.previous.resolve()]:ap.error('Choose a new results directory')
    if any(x!='unlimited' and (not x.isdecimal() or int(x)<1) for x in a.budgets):ap.error('Invalid stroke cap')
    process(a.base,a.previous,a.out,a.budgets)
