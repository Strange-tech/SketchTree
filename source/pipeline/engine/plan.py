"""Read Blender geometry and multi-pass visibility data for Tree Study 07."""
import sys,json,random,math,os
from math import pi,cos,sin,atan2,hypot
from pathlib import Path
from collections import Counter, defaultdict
import numpy as np
import cv2
import OpenEXR
from layers import Relief
from light import Light,InkBudget
from sketch_ink import contour,write_svg,rasterize
WORK=Path(os.environ.get("TREE07_WORK","work/tree7/passes"))
OUT=Path(os.environ.get("TREE07_OUT","outputs/Tree-07"))
W,H=600,660
VIEWS=('front','right','back','left')
def blur(x,s):
    return cv2.GaussianBlur(x.astype('f'),(0,0),s,borderType=cv2.BORDER_REPLICATE)
def small(m):
    return cv2.resize(np.float32(m),(W,H),interpolation=cv2.INTER_AREA)
def clip(m):
    return np.clip(m,0,1)
def val(m,p,default=0):
    x,y=round(float(p[0])),round(float(p[1]))
    return float(m[y,x]) if 0<=x<W and 0<=y<H else default
def mix(a,b,t):return a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])
def xy(p,phi,k):return p[0]+k*cos(phi),p[1]+k*sin(phi)
def sample(p,ds):
    arr=np.asarray(p,float)
    t=np.r_[0,np.cumsum(np.linalg.norm(np.diff(arr[:,:2],axis=0),axis=1))]
    s=np.linspace(0,t[-1],max(2,round(t[-1]/ds)+1))
    return np.column_stack([np.interp(s,t,a) for a in arr.T])
def curves(mask,n=30,ds=2.5):
    lines,_=cv2.findContours(np.uint8(mask),cv2.RETR_LIST,cv2.CHAIN_APPROX_NONE)
    for q in sorted(lines,key=lambda line:-len(line)):
        if len(q)<n:continue
        line=cv2.approxPolyDP(q,.71,True).reshape((-1,2))
        if len(line)>2:yield sample(np.vstack([line,line[0]]),ds).tolist()
class Plate:
    def __init__(self,tag,model,photo_prior=None):
        self.sun = None if photo_prior else json.loads((WORK/"sun.json").read_text(encoding="utf8"))
        self.tag=tag
        self.geom=model
        camera=np.load(WORK/(tag+'-camera.npz'))
        self.mat=camera['inv']
        self.scale=H/float(camera['span'])
        file=OpenEXR.File(str(WORK/(tag+'.exr')),separate_channels=True)
        raw={k.split('.',1)[1]:v.pixels for p in file.parts for k,v in p.channels.items()}
        self.oid=oid=raw['Object Index.X'].astype('i')
        self.z=raw['Depth.Z']
        self.alpha=small(raw['Combined.A'])
        self.wood=small((oid>0)&(oid<64))
        leaf=small(oid>=500)
        self.rim=blur(leaf,2.0)
        self.body=blur(leaf,4.7)
        # Region ownership by visible, nearby sprays. Dilate only inside each
        # cluster's small patch. Smooth the open spaces between individual leaves.
        self.id=np.zeros((H,W),np.int32)
        self.near=np.zeros((H,W),'f')
        best=np.zeros((H,W),'f')
        self.groups={}
        nz=small(raw['Normal.Z'])
        self.normal=blur(nz,2.5)
        camright=self.mat[0,:3]
        self.normalx=blur(small(sum(raw['Normal.'+c]*camright[k] for k,c in enumerate('XYZ'))),3.8)
        ys,xs=np.where(oid>=500)
        v=oid[ys,xs]
        order=np.argsort(v)
        groups=np.split(order,np.where(np.diff(v[order]))[0]+1)
        for g in groups:
            if len(g)<1:continue
            name=int(v[g[0]])
            xx=xs[g]//2;yy=ys[g]//2
            x0=max(0,int(xx.min())-14);y0=max(0,int(yy.min())-14)
            x1=min(W,int(xx.max())+15);y1=min(H,int(yy.max())+15)
            depth=float(np.median(self.z[ys[g],xs[g]]))
            near=float(clip((13.52-depth)/3.75))
            patch=np.zeros((y1-y0,x1-x0),dtype='f')
            np.add.at(patch,(yy-y0,xx-x0),.25)
            cover=blur(patch,3.4)
            score=cover*(.4+near**2*2.8)
            tile=np.s_[y0:y1,x0:x1]
            exposed=(score>best[tile])&(cover>.065)&(self.rim[tile]>.091)
            best[tile][exposed]=score[exposed]
            self.id[tile][exposed]=name
            self.near[tile][exposed]=near
            self.groups[name]=(x0,y0,x1,y1,depth)
        self.light=Light(self,raw,photo_prior)
        self.planes=self.light.value
        self.texture=self.light.fine
        self.margin=cv2.dilate(self.rim,np.ones((9,9),'f'))-cv2.erode(self.rim,np.ones((9,9),'f'))
    def project(self,xyz):
        q=xyz@self.mat[:3,:3].T+self.mat[:3,3]
        q=q*np.array([self.scale,-self.scale,-1])+np.array([W/2,H/2,0])
        return q
    def visible(self,pts,err=.014):
        i=np.clip((pts[...,0]*2).astype(int),0,W*2-1)
        j=np.clip((pts[...,1]*2).astype(int),0,H*2-1)
        return self.z[j,i]>=pts[...,2]-err
    def blades(self):
        leaf=self.project(self.geom['blades'])
        ids=self.geom['ids']
        # Midrib and both flanks must be visible at this depth before drawing detail.
        x=np.clip((leaf[...,0]*2).astype(int),0,W*2-1)
        y=np.clip((leaf[...,1]*2).astype(int),0,H*2-1)
        seen=(self.oid[y,x]==ids[:,None])&(np.abs(self.z[y,x]-leaf[:,:,2])<.032)
        ok=seen.sum(1)>=3
        return leaf[ok],ids[ok],seen[ok],np.flatnonzero(ok)

LEADER='Root flare + central leader'
def branch_name(k):return LEADER if k==1 else f'Scaffold.{k-1:02d}'
def spray(n):return f'Spray.{n:03d}'
def twig(n):return f'Twigs.{n:03d}'
def nums(v,n=3):return [round(float(x),n) for x in v]
def sorted_walk(parts,start):
    """Prefer the closest next gesture within a surface, never a screen scan."""
    if len(parts)<2:return parts
    ids=list(range(len(parts)))
    piv=np.array([p['xy'] for p in parts],float)
    out=[]
    while ids:
        choice=int(np.argmin(np.square(piv[ids]-start).sum(axis=1)))
        j=ids.pop(choice)
        out.append(parts[j]);start=piv[j]
    return out
def close_runs(obs,span,threshold):
    obs=obs.astype(np.float32)
    return np.convolve(np.pad(obs,span//2,mode='edge'),np.ones(span)/span,mode='valid')>=threshold

class Session:
    def __init__(self,f,min_gap=.38):
        self.f=f
        self.rng=random.Random(2853)
        self.r=self.rng.uniform;self.n=self.rng.randint
        self.events=[];self.groups=[]
        self.sprays=defaultdict(list)
        self.camera_inv=np.linalg.inv(f.mat)
        self.first={}
        self.pixels={}
        self.spots={}
        self.tips=defaultdict(list)
        self.leader={}
        self.parent={}
        self.contacts=Counter()
        self.cluster=None
        self.relief=Relief(f,min_gap)
        f.tone=self.relief.intensity
        f.overlap=self.relief.cast
        # Surface samples are precise camera-ray hits. Keep coordinates on the source mesh.
        yy,xx=np.where(f.oid>0)
        ids=f.oid[yy,xx];order=np.argsort(ids)
        for inds in np.split(order,np.where(np.diff(ids[order]))[0]+1):
            k=int(ids[inds[0]])
            rows=yy[inds];cols=xx[inds]
            self.pixels[k]=np.column_stack([(cols+.5)/2,(rows+.5)/2,f.z[rows,cols]])
            if k>=500:
                self.spots[k-500]=np.median(self.pixels[k],axis=0)
        self.blades=defaultdict(list)
        p,groups,visible,orig=f.blades()
        for name,q,b,index in zip(groups,p,visible,orig):
            name=int(name)
            self.blades[name-500].append((q,b,int(index-np.searchsorted(f.geom['ids'],name))))
        for n in range(137):
            if n in self.spots:continue
            p=f.project(f.geom['blades'][f.geom['ids']==500+n,5])
            self.spots[n]=np.median(p,axis=0)
    def j(self):return self.rng.random()+self.rng.random()-1.
    def world(self,q):
        v=np.array([(q[0]-W*.5)/self.f.scale,(H*.5-q[1])/self.f.scale,-q[2],1.])
        return nums((self.camera_inv@v)[:3],5)
    def hit(self,k,pt):
        p=self.pixels[k]
        index=np.argmin((p[:,0]-pt[0])**2+(p[:,1]-pt[1])**2)
        return p[index]
    def gesture(self,pts,alpha,brush,mesh=None,anchor=None,**extras):
        if len(pts)<3 or alpha<.037:return None
        loc=pts[len(pts)//2]
        if mesh is None:mesh=spray(self.cluster)
        if anchor is None:
            anchor=self.hit(self.cluster+500,loc)
            if math.dist(anchor[:2],loc[:2])>7.6:return None
        if self.cluster is not None and not brush.startswith('cast'):
            pts,alpha=self.relief.pen(self.cluster,brush,pts,alpha)
            if alpha<.058:return None
        points=[(float(x),float(y),max(.025,float(w))) for x,y,w in pts]
        box=[math.floor(min(a[j]-a[2]*.55 for a in points)) for j in (0,1)]
        box+=[math.ceil(max(a[j]+a[2]*.55 for a in points)) for j in (0,1)]
        event=dict(kind='erase' if brush=='erase' else 'draw',mesh=mesh,cluster=self.cluster,
                   brush=brush,d=contour(points),a=round(min(1.,float(alpha)),3),
                   xy=nums(anchor[:2],2),world=self.world(anchor),bounds=box,**extras)
        if self.cluster is None:self.events.append(event)
        else:self.sprays[self.cluster].append(event)
        return event
    def line(self,p,w,opacity,kind,taper=False,**attrs):
        if len(p)<3:return
        n=len(p)-1
        pts=[(pt[0],pt[1],w*self.r(.69,1.28)*(.09+(.9*(1-k/n)**.68 if taper else max(0.,sin(pi*k/n))**.63))) for k,pt in enumerate(p)]
        return self.gesture(pts,opacity,kind,**attrs)
    def group(self,start,name,**more):
        assert len(self.events)>start
        self.groups.append({'mesh':name,'cluster':self.cluster,'start':start,'end':len(self.events),**more})
    def obstacles(self,axis,target,scale=1.):
        """Find intervals of wood covered by leaf surfaces in front of the wood.
        Defer each local erasure to the one owning spray. Never cut a wood path here.
        """
        f=self.f
        a=sample(axis,.48)
        x,y,z,rad=a.T
        if len(x)<6:return
        tangent=np.gradient(a[:,:2],axis=0)
        perp=np.column_stack([-tangent[:,1],tangent[:,0]])/np.maximum(.001,np.linalg.norm(tangent,axis=1)[:,None])
        owners=[];dep=[]
        for delta in (-.65,0.,.65):
            xi=np.clip(np.int32(2*(x+perp[:,0]*delta*rad)),0,W*2-1)
            yi=np.clip(np.int32(2*(y+perp[:,1]*delta*rad)),0,H*2-1)
            d=f.z[yi,xi]
            obj=f.oid[yi,xi]
            owners.append(np.where((d<z-rad/f.scale*.73-.002)&(obj>=500),obj,0))
            dep.append(d)
        votes=np.array(owners).T
        coverage=(votes!=0).mean(1)
        # Leave real gaps in the canopy while joining tiny gaps within a single stroke.
        hidden=close_runs(coverage,5,.395)
        labels=np.zeros(len(x),np.int32)
        for i in np.flatnonzero(hidden):
            win=votes[max(0,i-3):i+4].ravel()
            if np.any(win):labels[i]=np.bincount(win[win>0]).argmax()
        bounds=np.r_[0,1+np.flatnonzero(np.diff(labels)),len(x)]
        spans=[]
        for start,end in zip(bounds,bounds[1:]):
            owner=int(labels[start])
            if owner==0 or end-start<3:continue
            if spans and spans[-1][2]==owner and start-spans[-1][1]<4:
                spans[-1]=(spans[-1][0],end,owner)
            else:spans.append((int(start),int(end),owner))
        for start,end,owner in spans:
            if end-start<4:continue
            anchor=self.hit(owner,a[(start+end-1)//2])
            k=start+int(np.argmin(np.square(a[start:end,:2]-anchor[:2]).sum(axis=1)))
            if anchor[2]>=z[k]-.001:continue
            lo=max(0,start-1);hi=min(len(a)-1,end)
            ls=np.unique(np.rint(np.linspace(lo,hi,max(3,math.ceil((hi-lo)/3)+1))).astype(int))
            points=[(x[t],y[t],2.08*rad[t]+scale*1.77) for t in ls]
            self.cluster=owner-500
            self.gesture(points,1.,'erase',anchor=anchor,targets=list(target),
                         behind=self.events[target[0]]['mesh'],woodWorld=self.world(a[k]),gap=round(float(z[k]-anchor[2]),4))
            self.cluster=None
    def skeleton(self):
        f=self.f
        axes={k: f.geom['axis'+str(k)] for k in range(1,49)}
        # Branch topology, independent of the camera. Attach every branch to an earlier member.
        for k,a in axes.items():
            if k==1:self.parent[k]=None;continue
            self.parent[k]=min(range(1,k),key=lambda c:np.linalg.norm(axes[c][:,:3]-a[0,:3],axis=1).min())
        from woodpen import Timber
        self.timber=Timber(self,WORK/'wood.exr',axes)
        def traverse(k):
            key=branch_name(k)
            start=len(self.events)
            a=axes[k]
            rail=np.column_stack([f.project(a[:,:3]),a[:,3]*f.scale])
            self.timber.branch(k,rail,key)
            if len(self.events)>start:
                self.group(start,key,parent=branch_name(self.parent[k]) if k!=1 else None)
            for child in self.parent:
                if self.parent[child]==k:traverse(child)
        traverse(1)
        v=f.geom['twigs']
        cuts=f.geom['cut']
        for ix,(start,end) in enumerate(zip(cuts[:-1],cuts[1:])):
            n=int(v[start,3])-64
            p=f.project(v[start:end,:3])
            if not self.tips[n]:
                parent=min(axes,key=lambda c:np.linalg.norm(axes[c][:,:3]-v[start,:3],axis=1).min())
                self.leader[n]=parent
            self.tips[n].append(p)
        for n in sorted(self.tips,key=lambda n:(self.leader[n],n)):
            start=len(self.events);p=self.tips[n][0]
            rail=np.column_stack((p,np.linspace(.62,.135,len(p))))
            self.timber.shoot(rail,twig(n))
            if len(self.events)>start:
                self.group(start,twig(n),parent=branch_name(self.leader[n]))
        self.boundary=len(self.events)

    def detail_branch(self,n):
        # Only finer lateral shoots belong to the local detail pass.
        f=self.f
        for i,q in enumerate(self.tips[n][1:],1):
            if np.linalg.norm(q[-1,:2]-q[0,:2])<6:continue
            p=sample(q,1.31)
            ok=f.visible(p,.009)
            if ok.sum()<6:continue
            runs=np.flatnonzero(np.diff(np.r_[0,ok.astype('i'),0])).reshape(-1,2)
            for first,last in runs:
                if last-first<5:continue
                a=p[(first+last)//2]
                depth=float(clip((13.45-a[2])/3.83))
                self.line(p[first:last],self.r(.43,.86),self.r(.41,.76)*(.58+.48*depth),'twig',
                          True,mesh=twig(n),anchor=a,shoot=i)
    def boundary_pen(self,n):
        f=self.f;g=n+500
        if g not in f.groups:return
        x0,y0,x1,y1,_=f.groups[g]
        own=f.id[y0:y1,x0:x1]==g
        if own.sum()<38:return
        for points in curves(own,21,2.4):
            points=[(x0+x,y0+y) for x,y in points]
            # Move around one silhouette. Skip outlines owned by a nearer mass.
            i=0
            while i<len(points)-3:
                l=self.n(3,10);p=points[min(i+l//2,len(points)-2)]
                depth=val(f.near,p)
                shade=val(f.tone,p)
                outer=val(f.margin,p)
                if self.rng.random()>.44+.51*shade+.36*outer:
                    i+=self.n(1,5);continue
                alpha=(.58+.48*depth)*(.56+.65*shade+.31*outer)
                path=[]
                for k in range(i,min(i+l,len(points)-1)):
                    p,u=points[k:k+2]
                    a=atan2(u[1]-p[1],u[0]-p[0])+pi/2
                    if val(f.id,xy(p,a,2.5))==g:a+=pi
                    other=xy(p,a,3.5)
                    if val(f.id,other)!=g and val(f.near,other)>depth+.065:
                        self.gesture(path,alpha,'rim');path=[];continue
                    path.append((p[0]+self.j()*.84,p[1]+self.j()*.59,self.r(.27,.91)))
                    if self.rng.random()<.80:
                        t=xy(p,a+self.j()*.85,self.r(1.32,5.22))
                        if val(f.near,t)>depth+.14:continue
                        path.extend([(*xy(mix(p,t,.48),a+.5*pi,self.j()*1.49),self.r(.32,1.16)),
                                     (*t,self.r(.04,.23)),(*mix(t,u,self.r(.14,.62)),self.r(.42,1.42))])
                self.gesture(path,alpha,'rim')
                i+=l+self.n(0,2)
    def shadows(self,n):
        # All starts are sampled from this spray's visible area. No page scan.
        f=self.f;g=n+500;r=self.r;j=self.j
        if g not in f.groups:return
        x0,y0,x1,y1,_=f.groups[g]
        rows,cols=np.where(f.id[y0:y1,x0:x1]==g)
        if len(rows)<14:return
        rows+=y0;cols+=x0
        # Slightly favour the underside and the contact with the next layer.
        for kind,density in [('hatch',125),('curl',82),('contact',45)]:
            count=round(len(rows)/density)
            for index in self.rng.sample(range(len(rows)),count):
                x,y=cols[index]+j()*.4,rows[index]+j()*.4
                p=x,y;t=val(f.tone,p);near=val(f.near,p)
                if kind=='hatch':
                    if r(.12,.98)>t:continue
                    a=2.34+val(f.normalx,p)*.65+val(f.normal,p)*.28+j()*.24
                    span=r(1.3,2.09);size=r(9.,22.);arch=r(-1.37,1.16);h=self.n(4,10)
                    amp=r(.33,.71)*(.62+.53*near)
                    for k in range(h):
                        v=k-h/2
                        c=xy(xy(p,a+pi/2,span*v+j()*.33),a,j()*2.4)
                        if val(f.tone,c)<.19:continue
                        length=size*r(.8,1.2)*(1-.53*(2*v/h)**2)
                        seg=[]
                        for z in (-.5,-.33,-.17,0.,.17,.33,.5):
                            q=xy(xy(c,a,z*length),a+pi/2,arch*(1.-4*z*z)+j()*.21)
                            if val(f.id,q)==g and val(f.tone,q)>.16:seg.append(q)
                            else:
                                self.line(seg,r(.46,.91),amp,kind);seg=[]
                        self.line(seg,r(.45,.99),amp,kind)
                elif kind=='curl':
                    if r(.13,1.12)>t:continue
                    a=r(-.46,.46)
                    amp=r(.47,.79)*(.68+.45*near)
                    m=self.n(3,7);width=r(.58,1.12);lean=r(-.81,.7)
                    seq=[]
                    for k in range(m):
                        c=xy(p,a,(k-.5*m)*2.37)
                        h=r(1.42,3.72)
                        for ang in (0,.7,1.47,2.26,3.10,3.87,4.81,5.55):
                            dv=h*sin(ang*2)+j()*.89
                            u=c[0]+r(1.15,2.81)*cos(ang)+lean*dv+j()*.72,c[1]+dv+j()
                            if val(f.id,u)==g and val(f.tone,u)>.157:
                                seq.append((*u,width*r(.25,1.57)))
                            else:
                                self.gesture(seq,amp,kind);seq=[]
                    self.gesture(seq,amp,kind)
                else:
                    if r(.56,1.12)>t+.18*val(f.overlap,p) or near<.22:continue
                    path=[];m=self.n(4,9);a=r(-.36,.41);lean=r(-.8,.7)
                    for k in range(m):
                        u=xy(p,a,(k-m*.5)*1.72)
                        h=r(1.21,3.51)
                        top=xy(u,a+pi/2+lean,-h*.67)
                        end=xy(u,a+pi/2+lean,h)
                        if val(f.id,top)!=g or val(f.id,end)!=g or val(f.tone,u)<.37:continue
                        path.extend([(*top,r(.11,.42)),(*u,r(.48,1.91)),(*end,r(.3,1.22))])
                    self.gesture(path,r(.62,.99)*(.65+.49*near),kind)
    def detail_leaves(self,n):
        f=self.f;leafgroup=n+500;r=self.r;j=self.j
        candidates=self.blades[n]
        for q,b,index in candidates:
            depth=float(clip((13.45-q[5,2])/3.8))
            t=val(f.tone,q[5]);edge=val(f.margin,q[5])
            if self.rng.random()>.077+.188*t+.24*edge+.112*depth:continue
            if val(f.near,q[5])>depth+.24 and b.sum()<7:continue
            if np.linalg.norm(q[10,:2]-q[0,:2])<2.15:continue
            x=1 if self.n(0,1) else -1
            w=r(.64,1.24)*(.76+.53*depth)
            a=r(.62,1.)*(.49+.53*t+.33*edge)*(.69+.47*depth)
            if self.rng.random()<.52:
                kind='leaf point';width=w*r(1.14,2.73);side=[0,2,5,8,10]
            else:
                kind='leaf contour';width=w;side=[0,2+x,5+x,8+x,10]
                if b[side].sum()<3:
                    x*=-1;side=[0,2+x,5+x,8+x,10]
                if self.rng.random()<.64:side.extend([8-x,5-x,2-x,0])
            run=[]
            def finish():
                if len(run)<3:return
                pts=[]
                for k in run:
                    amp=(.06 if k in (0,10) else (.53 if k in (2,8) else 1.)) if kind=='leaf point' else (.09 if k in (0,10) else r(.41,1.19))
                    pts.append((q[k,0]+j()*.42,q[k,1]+j()*.46,width*amp))
                self.gesture(pts,a,kind,anchor=q[run[len(run)//2]],leaf=index)
            for u in side:
                if b[u] or val(f.id,q[u])==leafgroup:run.append(u)
                else:finish();run=[]
            finish()
    def plan(self):
        self.skeleton()
        self.f.light.mass(self)
        self.budget=InkBudget(self)
        # Traverse actual branch groups. Select a substantial foreground junction
        # first, then follow shared parentage, 3D proximity, and remaining visible area.
        # A spray with no first hits in this view cannot support a mark.
        # Its primary shoot is already included in the structural drawing.
        remaining={n for n in self.spots if n+500 in self.pixels}
        last=None
        centers={n:self.f.geom['blades'][self.f.geom['ids']==n+500,5].mean(0) for n in remaining}
        base={n:len(self.pixels.get(n+500,[])) for n in remaining}
        while remaining:
            def merit(n):
                p=self.spots[n]; area=math.sqrt(base[n]/max(base.values()))
                if last is None:
                    overlap=sum(1 for e in self.sprays[n] if e['kind']=='erase' and not e['behind'].startswith('Twigs'))
                    return area*1.32+.26*min(7,overlap)+.61*clip((13.3-p[2])/3.7)-.0021*math.dist(p[:2],(300,305))
                same=self.leader[n]==self.leader[last]
                kin=self.parent[self.leader[n]]==self.leader[last] or self.parent[self.leader[last]]==self.leader[n]
                return .99*same+.34*kin+.55*area-.52*math.dist(centers[n],centers[last])-.0046*math.dist(p[:2],self.spots[last][:2])
            n=max(remaining,key=lambda j:(merit(j),-j))
            remaining.remove(n)
            self.cluster=n
            # Each spray has its own reproducible stream. All local work is done now,
            # including cuts in old wood, before a new spray is selected.
            self.rng.seed(3711+79*n)
            self.boundary_pen(n)
            self.detail_branch(n)
            self.shadows(n)
            self.detail_leaves(n)
            self.relief.bands(n,self)
            self.relief.half_tones(n,self)
            block=self.sprays[n]
            if not any(e['mesh']==spray(n) and e['kind']=='draw' for e in block) and base[n]>=15:
                # A small amount of this spray can still be visible in a gap.
                pos=self.spots[n]
                q=self.hit(500+n,pos)
                a=self.r(.48,2.32)
                self.line([xy(q,a,-1.05),xy(q,a+1.,.36),xy(q,a,1.42)],.78,.45,'tip',anchor=q)
            if not block:continue
            start=len(self.events);origin=self.spots[n][:2]
            # One contiguous block per cluster. No second page-wide detail pass.
            for kinds in [('erase',),('twig',),('rim',),('model tone',),('hatch','curl'),('leaf contour','leaf point','tip'),('contact',),('cast hatch','cast edge')]:
                subset=[e for e in block if e['brush'] in kinds]
                if not subset:continue
                ordered=sorted_walk(subset,origin)
                paid=[e for e in ordered if self.budget.accept(e)]
                if paid:
                    self.events.extend(paid)
                    origin=paid[-1]['xy']
            if not any(e['mesh']==spray(n) and e['kind']=='draw' for e in self.events[start:]):
                # If no further hatching is affordable, place only a small tip at
                # an actual exposed hit. Preserve the one-visit detail invariant.
                q=self.hit(500+n,self.spots[n])
                tip=self.line([xy(q,1.,-.92),xy(q,1.8,.23),xy(q,1.,1.31)],.67,.31,'tip',anchor=q)
                self.events.append(tip)
                self.budget.deposit(tip)
            self.group(start,spray(n),parent=branch_name(self.leader[n]),center=nums(self.spots[n][:2]),
                       depth=round(float(self.spots[n][2]),3),area=base[n],erased=sum(e['kind']=='erase' for e in block))
            last=n
        return self

def vector(path,events,title):
    refs=defaultdict(list)
    for k,e in enumerate(events):
        for t in e.get('targets',[]):refs[t].append(k)
    paper='<rect x="0" y="0" width="600" height="660" fill="white"/>'
    out=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 660" width="1200" height="1320">',
         '<title>'+title+'</title>','<defs>']
    unique={}
    for k,v in refs.items():
        if tuple(v) in unique:continue
        unique[tuple(v)]=k
        out.extend([f'<mask id="lift{k}" maskUnits="userSpaceOnUse" x="0" y="0" width="600" height="660" mask-type="luminance">',paper])
        for i in v:
            e=events[i]
            out.append(f'<path data-erase="{i}" data-mesh="{e["mesh"]}" d="{e["d"]}" fill="black"/>')
        out.append('</mask>')
    out.extend(['</defs>',paper])
    for i,e in enumerate(events):
        if e['kind']!='draw':continue
        attr=f' mask="url(#lift{unique[tuple(refs[i])]})"' if i in refs else ''
        if e['cluster'] is not None:attr+=f' data-cluster="{e["cluster"]}"'
        if e.get('phase')=='mass':attr+=f' data-phase="mass" data-value="{e["value"]}"'
        if 'leaf' in e:attr+=f' data-leaf="{e["leaf"]}"'
        xyz=' '.join(map(str,e['world']))
        if 'occluder' in e:attr+=f' data-occluder="{e["occluder"]}" data-depth-step="{e["depthStep"]}"'
        out.append(f'<path id="e{i}" data-mesh="{e["mesh"]}" data-world="{xyz}" data-brush="{e["brush"]}"{attr} opacity="{e["a"]}" d="{e["d"]}"/>')
    out.append('</svg>')
    path.write_text('\n'.join(out),encoding='utf8',newline='\n')
def build(tag,model,folder=OUT,min_gap=.38,photo_prior=None):
    folder.mkdir(exist_ok=True,parents=True)
    f=Plate(tag,model,photo_prior)
    s=Session(f,min_gap).plan()
    clusters=[g for g in s.groups if g['cluster'] is not None]
    count=Counter(e['kind'] for e in s.events)
    report=dict(view=tag,viewBox=[0,0,W,H],version=7,structure=s.boundary,mass=s.mass_end,clusters=len(clusters),
                draws=count['draw'],erases=count['erase'],
                parts=len(set(e['mesh'] for e in s.events)),camera=f.mat.tolist(),span=H/f.scale)
    report['depth']=s.relief.stats
    report['budget']=dict(skipped=s.budget.rejected,lightened=s.budget.lightened)
    report['lighting']=dict(**f.sun,display_limits=f.light.limits,global_strokes=s.mass_end-s.boundary)
    s.timber.audit(folder)
    f.light.plates(folder,tag)
    s.relief.diagrams(folder,tag)
    print(tag,count,report['clusters'],report['parts'],Counter(e['brush'] for e in s.events),flush=True)
    report.update(groups=s.groups,events=s.events)
    (folder/(tag+'.json')).write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf8')
    vector(folder/(tag+'.svg'),s.events,'Branch and leaf studies | '+tag)
    vector(folder/(tag+'-mass.svg'),s.events[:s.mass_end],'Whole tree values | '+tag)
    vector(folder/(tag+'-structure.svg'),s.events[:s.boundary],'Continuous branchwork | '+tag)
    return report
def main(tags):
    model=dict(np.load(WORK/'structure.npz'))
    for name in tags:build(name,model)
if __name__=='__main__':main(sys.argv[1:] or VIEWS)
