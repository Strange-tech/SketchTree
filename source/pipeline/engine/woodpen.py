"""SketchTree 10. Draw connected timber from first-hit wood surfaces, then shade.

The silhouette comes from the union, never from the two edges of an axis.
Continuous wood is drawn without leaves; the later spray pass still lifts it.
All distances in this module are in orthographic SVG units unless noted.
"""
import json, math
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
import cv2
import OpenEXR

def arc(p):
    return np.r_[0.,np.cumsum(np.linalg.norm(np.diff(p[:,:2],axis=0),axis=1))]

def interp(q,t,x):
    return np.column_stack([np.interp(x,t,a) for a in q.T])

def runs(yes):
    return np.flatnonzero(np.diff(np.r_[0,np.int8(yes),0])).reshape(-1,2)

def unit(q):
    return q/np.maximum(1e-6,np.linalg.norm(q,axis=-1,keepdims=True))

def smooth(q,s):
    return cv2.GaussianBlur(q.astype('f'),(0,0),s,borderType=cv2.BORDER_REPLICATE)

def pressure(num):
    return .055+.98*np.sin(np.linspace(0,math.pi,num))**.62

def frame(path):
    t=unit(np.gradient(path[:,:2],axis=0))
    return t,np.column_stack((-t[:,1],t[:,0]))

class Timber:
    def __init__(self,session,source,axes):
        self.s=session
        self.f=f=session.f
        self.rng=np.random.default_rng(281020)
        self.U=self.rng.uniform
        self.A=defaultdict(list)
        self.joints=defaultdict(list)
        self.n=Counter()
        self.tone=[]
        self.axes=axes
        file=OpenEXR.File(str(source),separate_channels=True)
        data={k.split('.',1)[1]:v.pixels for part in file.parts for k,v in part.channels.items()}
        self.own=oid=data['Object Index.X'].astype('uint8')
        self.depth=data['Depth.Z']
        self.H,self.W=oid.shape
        assert self.H==2640 and self.W==2400 and 0<oid.max()<=48
        self.dx=4.
        # Dominant light in camera space. Blend the light-only surface orientation
        # with the real foliage shadow signal, preserving the reflected light edge.
        nor=sum(float(a)*data['Normal.'+c] for a,c in zip(f.sun['toward_sun_xyz'],'XYZ'))
        wood=np.uint8(oid>0)
        self.mask=wood
        self.dark=np.clip(.92-.87*smooth(nor,1.25),0,1)
        self.dist=cv2.distanceTransform(wood,cv2.DIST_L2,5)/self.dx
        self._outline()
        for k,v in axes.items():
            if k==1:continue
            parent=session.parent[k]
            p=axes[parent]
            j=np.argmin(np.linalg.norm(p[:,:3]-v[0,:3],axis=1))
            self.joints[parent].append((j,k))
        self.stats={'silhouette_runs':sum(map(len,self.A.values())),'structural_marks':{},'forks':47,'wood_view':[self.W,self.H]}

    def cell(self,xy):
        i=np.int32(xy*self.dx)
        return i[...,1].clip(0,self.H-1),i[...,0].clip(0,self.W-1)

    def _outline(self):
        # Connected outer edges and sky windows. An internal owner transition
        # never creates a contour; only a real depth discontinuity can do that.
        C,_=cv2.findContours(self.mask,cv2.RETR_LIST,cv2.CHAIN_APPROX_NONE)
        for raw in C:
            if len(raw)<12:continue
            pts=raw[:,0]
            keys=self.own[pts[:,1],pts[:,0]]
            cuts=np.r_[0,np.flatnonzero(keys[1:]!=keys[:-1])+1,len(pts)]
            for a,b in zip(cuts,cuts[1:]):
                if b-a<5:continue
                p=(pts[a:b]+.5)/self.dx
                self.A[int(keys[a])].append(p)
        # A crossing in projection is a T (the nearer member stays intact).
        # Avoid generating an interior seam at two labels of the same fork.
        e=np.zeros_like(self.mask)
        for axis in (0,1):
            for offset in (1,-1):
                other=np.roll(self.own,offset,axis)
                dep=np.roll(self.depth,offset,axis)
                e|=np.uint8((self.own>0)&(other>0)&(self.own!=other)&(dep-self.depth>.085))
        self.front=defaultdict(list)
        ct,_=cv2.findContours(e,cv2.RETR_LIST,cv2.CHAIN_APPROX_NONE)
        for c in ct:
            if len(c)<13:continue
            p=c[:,0]
            k=int(np.bincount(self.own[p[:,1],p[:,0]]).argmax())
            if not k:continue
            uv=(p.astype('f')+.5)/self.dx
            # First principal direction allows a single, tapered occlusion accent.
            center=uv.mean(0)
            w=(uv-center)@np.linalg.svd(uv-center,full_matrices=False)[2][0]
            keep=np.argsort(w)
            self.front[k].append(uv[keep[::2]])

    def anchor(self,k,p):
        j,i=self.cell(p)
        if self.own[j,i]!=k:
            y0,x0=max(0,j-4),max(0,i-4)
            ys,xs=np.where(self.own[y0:j+5,x0:i+5]==k)
            if not len(xs):return None
            h=np.argmin((ys+y0-j)**2+(xs+x0-i)**2)
            j,i=ys[h]+y0,xs[h]+x0
        return ((i+.5)/self.dx,(j+.5)/self.dx,float(self.depth[j,i]))

    def put(self,p,w,a,brush,*,clip=True,tone=False):
        # Reject hidden strokes *before* interpolating the two pen edges.
        # The same mesh owns both the sampled path and its precise 3D anchor.
        if len(p)<3:return
        p=np.asarray(p,dtype=float)
        w=np.broadcast_to(w,len(p))
        ji=self.cell(p)
        if clip:
            allowed=(self.own[ji]==self.k)
            if tone:
                u=np.int32(2*p)
                allowed&=self.f.oid[u[:,1].clip(0,1319),u[:,0].clip(0,1199)]==self.k
            pieces=runs(allowed)
            if not np.all(allowed):self.n['owner_clips']+=1
        else:pieces=[(0,len(p))]
        for b,e in pieces:
            if e-b<3:continue
            m=(b+e)//2
            pos=self.anchor(self.k,p[m])
            if pos is None:continue
            width=w[b:e]*pressure(e-b)
            if tone:
                # Keep pigment on the near side of a branch, including the flare.
                width=np.minimum(width,1.58*self.dist[ji][b:e]+.09)
            pts=np.column_stack((p[b:e],width))
            if tone:self.tone.append((pts,a,self.key,pos))
            else:self.s.gesture(pts,a,brush,mesh=self.key,anchor=pos)
            self.n[brush]+=1

    def edges(self,k):
        U=self.U
        for path in self.A[k]:
            t=arc(path);L=t[-1]
            if L<1.45:continue
            x=0.
            while x<L-1.12:
                lead=U(5.3,21.5) if k==1 else U(4.4,16.)
                end=min(L,x+lead)
                s=np.linspace(x,end,max(4,1+int((end-x)/.86)))
                q=interp(path,t,s)
                q[1:-1]=.18*(q[2:]+q[:-2])+.64*q[1:-1]
                T,N=frame(q)
                ji=self.cell(q)
                v=self.dark[ji]
                dark=float(v.mean())
                wiggle=U(-.143,.143,len(s))
                lift=U(.02,.2)
                q+=N*(wiggle+lift*np.sin(s*.69+U(0,6.28)))[:,None]
                width=(.37+.57*v)*U(.77,1.31,len(s))*U(.73,1.25)
                alpha=(.5+.46*dark)*U(.79,1.15)
                self.put(q,width,alpha,'broken edge',clip=False)
                if len(q)>7 and U()<.39:
                    mid=int(len(s)*U(.4,.79))
                    p=q[:mid]+N[:mid]*U(.19,.55)
                    self.put(p,U(.26,.55),alpha*.54,'dry edge')
                x=end+U(-.86,.74) if end<L else L
        for q in self.front[k]:
            t=arc(q)
            if t[-1]>1.5:
                p=interp(q,t,np.linspace(0,t[-1],max(4,round(t[-1]/.68))))
                self.put(p,U(.41,.76),U(.45,.75),'near edge')

    def fork(self,rail,k):
        """Bark separates around a fork. Do not trace the cut end of a tube."""
        U=self.U
        for j,child in self.joints[k]:
            q=rail[j]
            v=self.axes[child]
            branch=self.f.project(v[:,:3])
            r=q[3];cr=v[0,3]*self.f.scale
            if cr<1. or r<1.55:continue
            T=unit(rail[min(j+2,len(rail)-1),:2]-rail[max(0,j-2),:2])
            N=np.array([-T[1],T[0]])
            d=unit(branch[min(6,len(v)-1),:2]-q[:2])
            side=1 if N@d>0 else -1
            for h in range(3):
                f=np.linspace(0,1,10)
                a=U(.16,.47)+.16*h
                across=side*r*(a+(1.03-a)*f**1.62)
                along=-(1-f)*r*U(.75,2.45)+f*(T@d)*r*.52
                p=q[:2]+across[:,None]*N+along[:,None]*T+U(-.14,.14,(len(f),2))
                self.put(p,U(.53,1.04),U(.38,.83),'collar')
            # The parent grain opens up above the crook, like a short V.
            f=np.linspace(0,1,10)
            p=q[:2]+(side*r*(.91-.53*f**.75))[:,None]*N+(r*(.55+1.16*f))[:,None]*T+U(-.12,.12,(len(f),2))
            self.put(p,.65,.59,'collar')

    def bark(self,rail,k):
        U=self.U
        t=arc(rail)
        if t[-1]<1.:return
        L=t[-1]
        s=np.linspace(0,L,max(5,int(L/.56)+1))
        q=interp(rail,t,s)
        T,N=frame(q)
        R=q[:,3]
        pts=q[:,:2]
        # Single leading sweep. The outline and the grain are deliberately
        # independent: there is no dark construction line through the core.
        w=.35*np.minimum(1,R)*U(.63,1.18,len(s))
        self.put(pts+N*(R*(.17+.13*np.sin(.1*s)))[:,None],w,.155,'axis')
        # Direct broken strokes along the local growth field. The dark side is
        # built with overlapping, broad flats; highlights retain unmarked paper.
        for j in range(int(max(3,math.ceil(np.percentile(R,85)*1.35)))):
            i=int(U(0,5))
            while i<len(s)-3:
                length=U(6.5,25.)
                e=min(len(s),i+int(length/.56))
                count=e-i
                u=np.linspace(0,1,count)
                amt=U(-.92,.93)
                offset=amt*R[i:e]+U(-.09,.09)*np.sin(u*3.14)*R[i:e]
                p=pts[i:e]+N[i:e]*offset[:,None]+U(-.14,.14,(count,2))
                ji=self.cell(p);v=self.dark[ji]
                z=self.f.light.wood_dark[np.int32(p[:,1]).clip(0,659),np.int32(p[:,0]).clip(0,599)]
                dark=float((.61*v+.39*z).mean())
                width=np.minimum(2.42,np.maximum(.57,1.55*R[i:e]))*U(.72,1.18,count)
                self.put(p,width,U(.23,.42)*(.21+.86*dark),'wood shade',tone=True)
                i=e+int(U(-2,5))
        if R.max()<1.17:
            self.put(pts,.72*np.minimum(1,R*1.2),.45,'bark ridge')
            return
        # Short interlocking facets, jagged fissures and offshoot cracks. Gaps
        # and gouges follow the grain instead of repeating a fixed hatch angle.
        density=np.cumsum(.56*np.maximum(.05,R-.8))
        for _ in range(int(density[-1]/6.3)):
            i=int(np.searchsorted(density,U(0,density[-1])))
            rad=R[i]
            if rad<.94:continue
            u=U(-.95,.96)
            off=rad*u
            pos=pts[i]+N[i]*off
            ji=self.cell(pos)
            if self.own[ji]!=k:continue
            dark=float(self.dark[ji])
            if U()<.09+.30*(1-dark):continue
            a=U(.47,.91)*(.57+.53*dark)
            length=min(26.,U(.65,2.4)*rad+U(1,4.7))
            if U()<.19:length*=.44
            width=U(.24,.85)*min(1.19,.59+rad/10)
            drift=U(-.12,.12)
            j=int(max(4,min(18,round(length/1.18))))
            f=np.linspace(-.5,.5,j)
            idx=np.rint(i+f*length/.56).astype(int).clip(0,len(s)-1)
            noise=U(-.28,.28,j)
            bend=U(-1,1)*min(1.72,rad*.19)
            spread=noise+f*drift*length+bend*(1-4*f*f)
            v=(u*R[idx]+spread)
            p=pts[idx]+N[idx]*v[:,None]
            self.put(p,width*U(.47,1.46,j),a,'bark ridge')
            if j>=5 and U()<.54:
                side=(-1 if U()<.48 else 1)
                b=j//3
                seg=p[b:]+N[idx[b:]]*(side*U(.39,1.54)*np.sin(np.linspace(0,math.pi*.91,j-b)))[:,None]
                self.put(seg,width*U(.48,.95),a*U(.56,.94),'bark split')
            if j>=5 and U()<.21:
                pos=p[j//2]
                b=U(.62,1.85)*(-1 if U()<.53 else 1)
                tip=pos+N[i]*b+T[i]*U(-2,2)
                self.put([pos,(pos*.46+tip*.54)+T[i]*U(-.32,.4),tip],U(.35,.8),a,'bark chip')
        # Groups of broken side hatching, tilted round local cross-sections.
        for _ in range(int(density[-1]/41)):
            i=int(np.searchsorted(density,U(0,density[-1])))
            if R[i]<2.8:continue
            start=U(-.75,.44)
            span=U(.24,.85)
            slope=U(-.97,.13)
            for j in range(int(U(2,6))):
                z=np.linspace(0,1,6)
                along=R[i]*(slope*z+.12*(z-.5)**2)+j*U(.56,1.1)
                across=R[i]*(start+span*z*U(.81,1.15))+.18*j
                p=pts[i]+T[i]*along[:,None]+N[i]*across[:,None]+U(-.145,.145,(6,2))
                self.put(p,U(.26,.65),U(.27,.51),'bark scale')

    def branch(self,k,rail,key):
        self.k,self.key=k,key
        start=len(self.s.events)
        self.edges(k)
        self.bark(rail,k)
        self.fork(rail,k)
        if k==1:
            for j in range(7):
                root=self.f.geom['root'+str(j)]
                p=self.f.project(root[:,:3]);r=root[:,3]*self.f.scale
                t,n=frame(p)
                for off in (-.21,.46):
                    path=p[:,:2]+n*(off*r)[:,None]
                    # Do not let rear root guides cross the trunk's front face.
                    visible=self.depth[self.cell(path)]>=p[:,2]-(r+.29)/self.f.scale
                    for a,b in runs(visible):
                        self.put(path[a:b]+self.U(-.11,.11,(b-a,2)),self.U(.52,1.04),.68,'root')
        ix=range(start,len(self.s.events))
        self.stats['structural_marks'][key]=len(ix)
        if len(ix):
            self.s.obstacles(rail,ix,1.)

    def shoot(self,rail,key):
        t=arc(rail);L=t[-1]
        if L<.42:return
        s=np.linspace(0,L,max(3,int(L/.43)))
        v=interp(rail,t,s)
        idx=self.cell(v[:,:2])
        # A shoot begins *inside* wood. Start the pencil when it emerges.
        ok=(self.own[idx]==0)|(v[:,2]-.002<self.depth[idx])
        start=len(self.s.events)
        for b,e in runs(ok):
            if e-b<3:continue
            mid=(b+e)//2
            widths=(.78-.55*s[b:e]/L)*self.U(.69,1.16,e-b)*pressure(e-b)
            p=v[b:e,:2]+self.U(-.088,.088,(e-b,2))
            self.s.gesture(np.c_[p,widths],.58,'shoot',mesh=key,anchor=v[mid])
        if len(self.s.events)>start:self.s.obstacles(rail,range(start,len(self.s.events)),.76)

    def facet_shade(self):
        # Lay a soft side-of-pencil value over the *continuous* visible surface.
        # Cross face partitions freely, but stop at a true depth step or a leaf.
        rng=np.random.default_rng(39117)
        U=rng.uniform
        h,w=self.own.shape
        incline=.39
        rows=np.arange(0.,660.,.455)
        for col in np.arange(-258.,600.,1.04):
            u=col+rows*incline+.37*np.sin(rows*.22+col*.38)
            ij=np.int32(rows*4),np.int32(u*4).clip(0,w-1)
            d=self.depth[ij]
            ij2=np.int32(rows*2),np.int32(u*2).clip(0,w//2-1)
            owner=self.f.oid[ij2]
            ok=(u>0)&(u<600)&(self.own[ij]>0)&(owner>0)&(owner<49)
            ok[1:]&=np.abs(np.diff(d))<.055
            for a,b in runs(ok):
                if b-a<4:continue
                while a<b-3:
                    e=min(b,a+int(U(18,38)))
                    m=(a+e)//2
                    xy=np.c_[u[a:e],rows[a:e]]
                    cell=self.cell(xy)
                    k=int(self.own[cell][m-a])
                    pos=self.anchor(k,xy[m-a])
                    name='Root flare + central leader' if k==1 else f'Scaffold.{k-1:02d}'
                    shade=.58*self.dark[cell]+.42*self.f.light.wood_dark[np.int32(rows[a:e]),np.int32(u[a:e])]
                    depth=float(np.mean(shade))
                    ww=np.minimum(self.dist[cell]*1.65+.1,U(1.56,2.29,e-a))
                    ww*=.43+.57*pressure(e-a)
                    xy+=U(-.101,.101,xy.shape)
                    opacity=(.055+.211*depth)*U(.76,1.16)
                    self.tone.append((np.c_[xy,ww],opacity,name,pos))
                    self.n['plane_strokes']+=1
                    a=e-1
    def shade(self):
        self.facet_shade()
        for pts,a,key,pos in self.tone:
            self.s.gesture(pts,a,'wood shade',mesh=key,anchor=pos,phase='mass',value=round(float(a),3))

    def audit(self,folder):
        self.stats['strokes']=dict(self.n)
        (Path(folder)/'wood-ink.json').write_text(json.dumps(self.stats,indent=2))
