"""Leaf sprays. The same folded leaf meshes support the isolated and in-tree drawings."""
import json, math, random, sys, argparse
from pathlib import Path
from collections import defaultdict
import numpy as np
import cv2
from sketch_ink import contour

VIEWS=('front','right','back','left')
def colorize(groups,xyz):
    colors=['#ae4126','#19736b','#6554a4','#a86d15','#3372ab','#9b4268','#456c2c','#89543a','#404977','#007e94','#854582','#64732c']
    # Nearby large clusters should not be assigned similar colours.
    centers={}
    def rgb(s):return np.array([int(s[i:i+2],16) for i in (1,3,5)],float)
    palette=list(map(rgb,colors))
    for g in sorted(groups,key=lambda v:v['cluster']):
        x,y,z=xyz[g['cluster']]*100
        cost=np.zeros(len(colors))
        for u,v,w,k,parent in centers.values():
            # Penalise similar hues on one bough or in either orthographic plane.
            dx,dy,dz=x-u,y-v,z-w
            proximity=math.exp(-((dx/70)**2+(dz/34)**2))+math.exp(-((dy/70)**2+(dz/34)**2))
            proximity+=2.5*(parent==g['parent'])+.004
            delta=np.linalg.norm(np.asarray(palette)-palette[k],axis=1)
            cost+=proximity*(np.exp(-np.square(delta/89))+.83*(delta==0))
        ix=int(np.argmin(cost))
        centers[g['cluster']]=(x,y,z,ix,g['parent']);g['color']=colors[ix]
def twin(n):return 'Twigs.%03d'%n
def name(n):return 'Spray.%03d'%n
def sample_path(pts,step=1.):
    s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(pts[:,:2],axis=0),axis=1))]
    t=np.linspace(0,s[-1],max(3,round(s[-1]/step)+1))
    return np.array([np.interp(t,s,p) for p in pts.T]).T
def runs(keep):
    return np.flatnonzero(np.diff(np.r_[0,np.asarray(keep,int),0])).reshape(-1,2)
def eye(a):return list(map(float,np.round(a,5)))
def quant(q):return [round(float(z),3) for z in q]
def kernel(k):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*k+1,2*k+1))

class Projection:
    def __init__(self,geom,v7,view):
        self.view=view
        v=json.loads((v7/(view+'.json')).read_text(encoding='utf8'))
        self.events=v['events'][:v['structure']]
        self.base=len(self.events)
        # Put the scaffold in a lighter register than the foreground foliage.
        for e in self.events:
            factor=.42 if e['mesh'].startswith('Twigs') else .53 if e['brush'] in ('grain','bark') else .64
            e['a']=round(factor*e['a'],3)
        self.seq=[g for g in v['groups'] if g['cluster'] is not None]
        self.erases=defaultdict(list)
        for e in v['events']:
            if e['kind']=='erase':self.erases[e['cluster']].append(e)
        with np.load(v7/(view+'-layers.npz')) as p:
            self.oid=p['object_id']
            self.z=p['z_m']
            self.mat=p['camera']
            self.scale=660/float(p['span'])
        assert np.allclose(self.mat,v['camera']) and self.oid.shape==(1320,1200)
        self.inv=np.linalg.inv(self.mat)
        self.peg=geom['blades']
        self.blades=self.project(self.peg)
        self.ids=geom['ids']
        self.stalks=self.project(geom['stalks']);self.shoot=geom['shoot']
        self.paths=defaultdict(list)
        cuts=geom['cut']
        for a,b in zip(cuts,cuts[1:]):
            p=geom['twigs'][a:b]
            self.paths[int(p[0,3])-64].append(self.project(p[:,:3]))
        self.groups=[]
    def project(self,pts):
        return (pts@self.mat[:3,:3].T+self.mat[:3,3])*[self.scale,-self.scale,-1]+[300,330,0]
    def world(self,p):
        return eye((self.inv@[(p[0]-300)/self.scale,(330-p[1])/self.scale,-p[2],1.])[:3])
    def draw(self):
        for old in self.seq:
            s=Spray(self,old['cluster'])
            start=len(self.events)
            self.events+=self.erases[s.n]
            parts=s.paint(False)
            self.events.extend(parts)
            whole=s.paint(True)
            form=s.paint(True,form=True)
            self.groups.append(dict(cluster=s.n,mesh=name(s.n),parent=old['parent'],box=s.box,center=quant(s.center),
                              depth=round(s.z,4),leaves=len(s.q),area=len(s.samples),start=start,end=len(self.events),
                              erased=len(self.erases[s.n]),full=whole,form=form))
        means=[self.peg[a:b,5,:].mean(0) for a,b in zip(np.searchsorted(self.ids,range(500,637)),np.searchsorted(self.ids,range(501,638)))]
        colorize(self.groups,means)
        return dict(view=self.view,version=8,viewBox=[0,0,600,660],structure=self.base,clusters=len(self.groups),
                    draws=len(self.events)-sum(map(len,self.erases.values())),erases=sum(map(len,self.erases.values())),
                    events=self.events,groups=self.groups,camera=self.mat.tolist(),span=660/self.scale)

class Spray:
    def __init__(self,f,n):
        self.f=f;self.n=n;self.mesh=name(n);self.twigs=f.paths[n]
        assert len(self.twigs)==36
        start,end=np.searchsorted(f.ids,[500+n,501+n])
        self.q=q=f.blades[start:end];self.z=float(np.median(q[:,5,2]))
        self.center=np.mean(q[:,5,:2],axis=0)
        xy=np.vstack([q[:,:,:2].reshape(-1,2)]+[t[:,:2] for t in self.twigs])
        mn=np.floor(xy.min(0)).astype(int)-3;mx=np.ceil(xy.max(0)).astype(int)+3
        self.box=list(map(int,(*mn,*(mx-mn))))
        self.k=4
        a,b=np.maximum(0,mn-6);r,d=np.minimum([600,660],mx+6)
        self.org=np.array([a,b])
        self.shape=(int((d-b)*self.k),int((r-a)*self.k))
        self.roi=np.s_[2*b:2*d,2*a:2*r]
        self.oid=f.oid[self.roi]
        self.depth=f.z[self.roi]
        self.visible=vis=np.uint8(self.oid==500+n)
        self.support=cv2.dilate(vis,kernel(3))
        y,x=np.nonzero(vis)
        self.samples=np.column_stack((a+(x+.5)/2,b+(y+.5)/2,self.depth[y,x]))
        # Each cluster has eight secondary branches with three leaf shoots each,
        # and three apical shoots. Match each petiole to its actual shoot.
        self.shoot=f.shoot[start:end]
        self.stalks=f.stalks[start:end]
        # Rasterize the two folded halves. A tip can protrude from the silhouette
        # even if its centre or stalk is hidden by another shoot.
        outline=[0,1,4,7,10,9,6,3]
        poly=np.rint((q[:,outline,:2]-self.org)*self.k).astype('i')
        self.raster=lay=np.zeros(self.shape,'i')
        for j in np.argsort(-q[:,5,2]):
            cv2.fillPoly(lay,[np.ascontiguousarray(poly[j])],int(j)+1)
        self.solid=np.uint8(lay>0)
        self.middepth=np.r_[16.,self.q[:,5,2]]
        self.drawn=np.zeros(self.shape,'uint8')
        # Detect depth interruptions away from individual tiny leaf holes.
        self.other_near=cv2.GaussianBlur(np.float32((self.depth<self.z-.28)&(self.oid>=500)&(self.oid!=500+n)),(0,0),3.7)
    def uv(self,pt):
        u,v=np.rint((pt[:2]-self.org)*self.k).astype('i')
        return min(self.shape[0]-1,max(0,int(v))),min(self.shape[1]-1,max(0,int(u)))
    def xy(self,pts):
        a=np.int32((np.asarray(pts)[...,:2]-self.org)*2)
        return a[...,1].clip(0,self.oid.shape[0]-1),a[...,0].clip(0,self.oid.shape[1]-1)
    def contact(self,pt):
        samples=self.samples
        return samples[np.argmin((samples[:,0]-pt[0])**2+(samples[:,1]-pt[1])**2)]
    def pen(self,pts,a,brush,anchor,mesh=None,**kw):
        if len(pts)<3 or a<.054:return
        box=[math.floor(min(p[i]-p[2]*.58 for p in pts)) for i in (0,1)]
        box+=[math.ceil(max(p[i]+p[2]*.58 for p in pts)) for i in (0,1)]
        event=dict(kind='draw',mesh=mesh or self.mesh,cluster=self.n,brush=brush,d=contour(pts),
                   a=round(min(1.,float(a)),3),world=self.f.world(anchor),xy=quant(anchor[:2]),bounds=box,**kw)
        self.strokes.append(event)
    def paint(self,whole,form=False):
        self.whole=whole
        self.form=form
        self.rng=random.Random(83017+self.n*37)
        self.R=self.rng.uniform
        self.strokes=[]
        self.drawn.fill(0)
        self.near=min(1,max(0,(13.6-self.z)/3.55))
        self.weight=.96 if whole else .256+.88*self.near
        if not whole and not len(self.samples):return []
        self.forks()
        if whole and not form:
            self.whole_leaves()
        else:
            self.edge()
            self.blades()
        if not any(e['mesh']==self.mesh for e in self.strokes):
            p=self.contact(self.center)
            self.pen([(p[0]-.79,p[1]-.3,.04),(p[0],p[1],.6),(p[0]+.67,p[1]+.88,.05)],.39,'bud',p)
        return self.strokes
    def forks(self):
        for i,branch in enumerate(self.twigs):
            first=i==0
            second=i<33 and (i-1)%4==0
            if first and not self.whole:continue
            if not (first or second) and self.rng.random()>(1. if self.whole else .176):continue
            p=sample_path(branch,.86)
            y,x=self.xy(p)
            if self.whole:
                uu=np.rint((p[:,:2]-self.org)*self.k).astype(int)
                ok=self.middepth[self.raster[uu[:,1],uu[:,0]]]>p[:,2]-(.12 if self.form else .043)
                ok[1:-1]|=ok[:-2]&ok[2:]
            else:
                ok=((self.other_near[y,x]<.36)&((self.depth[y,x]==0)|(self.depth[y,x]>=p[:,2]-.085)|(self.oid[y,x]==500+self.n)))
            for a,b in runs(ok):
                if b-a<(2 if self.whole else 5):continue
                if b-a==2:
                    pt=(p[a]+p[a+1])/2
                    self.pen([(*p[a,:2],.09),(*pt[:2],.33),(*p[a+1,:2],.06)],.59,'fork',pt,mesh=twin(self.n),shoot=i)
                    continue
                pts=[]
                for j,t in enumerate(p[a:b]):
                    w=(1.19 if first else .75 if second else .41)*self.R(.71,1.28)
                    w*=.19+.85*(1.-j/(b-a))**.64
                    pts.append((t[0]+self.R(-.14,.14),t[1]+self.R(-.18,.18),w))
                self.pen(pts,(.85 if first else .61 if second else .46)*self.weight,
                       'stem' if first else 'fork',p[(a+b)//2],mesh=twin(self.n),shoot=i)
    def whole_leaves(self):
        """Trace exposed portions of the actual projected blade halves, including
        terminal points and inner ridges. Avoid tracing a continuous envelope."""
        q=self.q
        rng=self.rng;R=self.R
        order=sorted(range(len(q)),key=lambda j:(int(self.shoot[j]),j))
        actual=np.bincount(self.raster.reshape(-1),minlength=len(q)+1)[1:]
        t=np.linspace(0,4,13);left=np.minimum(t.astype(int),3)
        rim=cv2.distanceTransform(self.solid,cv2.DIST_L2,5)
        for j in order:
            if actual[j]<9:continue
            row=q[j]
            rad=np.linalg.norm(row[10,:2]-row[0,:2])
            if rad<1.23:continue
            sides=np.array([[0,1,4,7,10],[0,3,6,9,10],[0,2,5,8,10]])
            edge=row[sides]
            chains=edge[:,left,:]*(1.-(t-left))[None,:,None]+edge[:,left+1,:]*(t-left)[None,:,None]
            xx=np.rint((chains[:,:,:2]-self.org)*self.k).astype('i')
            I=self.raster[xx[:,:,1],xx[:,:,0]]
            good=(I==j+1)|(self.middepth[I]>=chains[:,:,2]-.017)
            outline=rim[xx[:,:,1],xx[:,:,0]]
            open_edge=outline[:2].min()<1.7
            if not open_edge and actual[j]<35 and R(0,1)>.68:continue
            lower=int(edge[0,2,1]<edge[1,2,1])
            shade=np.clip(.52+(row[5,1]-self.center[1])*.021,.05,1.)
            opacity=R(.57,.96)*(.74+.24*shade+.14*open_edge)
            heavy=R(0,1)<.06+.18*shade
            if good[2,0]:
                u,v=self.stalks[j]
                mid=(u+v)/2
                self.pen([(*u[:2],.22),(*mid[:2],.18),(*v[:2],.1)],.56,'stalk',mid,
                         mesh=twin(self.n),leaf=int(j),shoot=int(self.shoot[j]))
            for i,chain in enumerate(chains):
                if i==2 and (actual[j]<54 or R(0,1)>.26):continue
                if i!=lower and i!=2 and not open_edge and R(0,1)<.27:continue
                if i==2:width=R(.12,.21)
                elif i==lower:width=R(.31,.52)*(1.67 if heavy else 1.)
                else:width=R(.18,.36)
                if open_edge:width*=1.12
                keep=good[i].copy()
                keep[1:-1]|=keep[2:]&keep[:-2]
                for lo,hi in runs(keep):
                    if hi-lo<4:continue
                    if i==2:hi=min(hi,10)
                    if hi-lo<3:continue
                    p=[]
                    for a in range(lo,hi,2):
                        pt=chain[a]
                        press=(.085+max(.0,math.sin(math.pi*(a-lo)/(hi-lo-1)))**.72)*R(.71,1.32)
                        p.append((pt[0]+R(-.088,.088),pt[1]+R(-.096,.096),width*press))
                    if (hi-lo)%2==0:p.append((*chain[hi-1,:2],.025))
                    if len(p)<3:continue
                    anchor=row[sides[i,min(4,round((lo+hi-1)/6.))]]
                    self.pen(p,opacity if i!=2 else opacity*.67,'blade' if i!=2 else 'ridge',anchor,
                             leaf=int(j),shoot=int(self.shoot[j]))
    def edge(self):
        # Close only narrow cracks between the individual leaf blades. Keep the
        # contour of each lobe and the open interstices, not a fitted envelope.
        mask=cv2.morphologyEx(self.solid,cv2.MORPH_CLOSE,kernel(3))
        curves,_=cv2.findContours(mask,cv2.RETR_LIST,cv2.CHAIN_APPROX_NONE)
        self.rim=cv2.distanceTransform(mask,cv2.DIST_L2,5)/self.k
        for curve in sorted(curves,key=lambda c:-abs(cv2.contourArea(c))):
            if cv2.arcLength(curve,True)<22*self.k or cv2.contourArea(curve)<6*self.k**2:continue
            path=cv2.approxPolyDP(curve,1.15,True)[:,0,:]/self.k+self.org
            if len(path)<5:continue
            m=self.rng.randrange(len(path));path=np.roll(path,m,axis=0)
            path=sample_path(np.vstack((path,path[:1])),.72)
            y,x=self.xy(path)
            keep=np.ones(len(path),bool) if self.whole else (self.support[y,x]>0)&(self.other_near[y,x]<.325)
            j=0
            while j<len(path)-3:
                if not keep[j]:j+=1;continue
                length=self.rng.randint(12,36)
                lo=j
                while j<len(path) and keep[j] and j-lo<length:j+=1
                seg=path[lo:j]
                if len(seg)<4:continue
                mid=seg[len(seg)//2]
                bottom=max(0,min(1,.48+(mid[1]-self.center[1])/30.))
                idx=np.argmin(np.sum((self.q[:,:,:2]-mid)**2,axis=2))
                if self.whole:anchor=self.q[idx//11,idx%11]
                else:anchor=self.contact(mid)
                pts=[]
                w=self.R(.46,.86)*(.78+.77*bottom)*(.79 if self.form else 1.)
                for i,q in enumerate(seg):
                    power=.093+max(0.,math.sin(math.pi*i/(len(seg)-1)))**.54
                    pts.append((q[0]+self.R(-.093,.093),q[1]+self.R(-.101,.101),w*power*self.R(.55,1.37)))
                self.pen(pts,self.R(.66,1.)*self.weight*(.86+.24*bottom),'crown edge',anchor)
                j+=self.rng.randint(0,4)
    def blades(self):
        q=self.q
        y,x=self.xy(q)
        d=self.depth[y,x]
        c=self.oid[y,x]
        seen=(c==500+self.n)&(np.abs(d-q[:,:,2])<.032)
        screen=np.rint((q[:,:,:2]-self.org)*self.k).astype(int)
        owner=self.raster[screen[:,:,1],screen[:,:,0]]
        ours=owner==np.arange(1,len(q)+1)[:,None]
        rim=self.rim[screen[:,:,1],screen[:,:,0]]
        ids=np.arange(len(q))
        # Prefer a small number of leaves on each short shoot. Give particular
        # attention to outward tips and to groups of interlocking adjacent blades.
        order=sorted(ids,key=lambda j:(self.shoot[j],j))
        for j in order:
            row=q[j];length=np.linalg.norm(row[10,:2]-row[0,:2])
            if length<2.25:continue
            if self.whole:
                if ours[j].sum()<3:continue
            elif seen[j].sum()<2:continue
            boundary=rim[j].min()<1.3
            underside=max(0,min(1,.48+(row[5,1]-self.center[1])/25))
            prob=(.039+.28*boundary+.12*underside) if not self.form else (.13+.33*boundary+.087*underside)
            if self.rng.random()>prob:continue
            side=self.rng.choice((-1,1))
            a=[0,2+side,5+side,8+side,10]
            b=[0,2-side,5-side,8-side,10]
            if not self.whole and seen[j,a].sum()<seen[j,b].sum():a,b=b,a
            uv=self.uv(row[5])
            if self.drawn[uv] or (not self.whole and self.other_near[self.xy(row[5])]>.36):continue
            close=self.rng.random()<(.66 if self.form else .49)
            accent=self.rng.random()<.13+.38*underside
            if accent:a=[0,2,5,8,10];close=False
            if close:a=a+b[-2::-1]
            pts=[]
            w=self.R(.43,.84)*(2.5 if accent else 1.)*(.86 if self.form else 1.)
            for k in a:
                z=row[k]
                t= .065 if k in (0,10) else (.83 if k in (4,5,6) else .59)
                pts.append((z[0]+self.R(-.14,.14),z[1]+self.R(-.16,.16),w*t*self.R(.69,1.42)))
            if self.form and ours[j,0]:
                u,v=self.stalks[j]
                mid=(u+v)/2
                self.pen([(*u[:2],.23),(*mid[:2],.18),(*v[:2],.1)],.58,'stalk',mid,
                         mesh=twin(self.n),leaf=int(j),shoot=int(self.shoot[j]))
            which=int(np.flatnonzero(seen[j])[len(np.flatnonzero(seen[j]))//2]) if not self.whole else 5
            self.pen(pts,self.weight*self.R(.61,.95)*(.9+.2*underside),
                     'edge leaf' if boundary else 'blade',row[which],leaf=int(j),shoot=int(self.shoot[j]))
            cv2.circle(self.drawn,uv[::-1],int((2.3 if self.whole else 3.3)*self.k),1,-1)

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
            '<title>Branch and leaf spray study | '+doc['view']+'</title>']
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
        if 'leaf' in e:attr+=f' data-leaf="{e["leaf"]}"'
        if 'shoot' in e:attr+=f' data-shoot="{e["shoot"]}"'
        xyz=' '.join(map(str,e['world']))
        color=fills.get(e['cluster'],'black') if colors else 'black'
        parts.append(f'<path id="e{i}" data-mesh="{e["mesh"]}" data-world="{xyz}" data-brush="{e["brush"]}"{attr} fill="{color}" opacity="{e["a"]}" d="{e["d"]}"/>')
    parts.append('</svg>')
    path.write_text('\n'.join(parts),encoding='utf8')
def build(view,out,old,geom):
    projection=Projection(geom,old,view)
    data=projection.draw()
    out.mkdir(exist_ok=True,parents=True)
    (out/(view+'.json')).write_text(json.dumps(data,separators=(',',':'),allow_nan=False),encoding='utf8')
    # A diagnostic pass from exact Blender first-hit IDs, never used as a
    # background for the black SVG. The same object keeps its colour in all views.
    palette=np.zeros((637,4),dtype=np.uint8)
    for g in data['groups']:
        palette[500+g['cluster']]=[*bytes.fromhex(g['color'][1:])[::-1],255]
    cv2.imwrite(str(out/(view+'-ids.png')),palette[projection.oid])
    vector(out/(view+'.svg'),data)
    print(view,data['draws'],data['erases'],sum(len(g['full']) for g in data['groups']),flush=True)
    return data
if __name__=='__main__':
    root=Path('outputs')
    m=dict(np.load('work/tree7/passes/structure.npz'))
    m.update(dict(np.load('work/tree8/stalks.npz')))
    for v in sys.argv[1:] or VIEWS:
        build(v,root/'Tree-08',root/'Tree-07',m)
