"""SketchTree 11 | budgeted gesture studies of the unified V10 timber.

Each candidate is one physical pressure gesture. The control rails only supply
the direction of growth. First-hit owner strips tell the pen which parts of a
branch survive a crossing, including foreshortened and partly hidden forks.
"""
from pathlib import Path
import math
import numpy as np
import cv2
from sketch_ink import contour

ROOT = 'Root flare + central leader'

def mesh(k):
    return ROOT if k == 1 else f'Scaffold.{k-1:02d}'

def runs(valid):
    return np.flatnonzero(np.diff(np.r_[0, np.int8(valid), 0])).reshape(-1,2)

def unit(p):
    return p / np.maximum(1e-7, np.linalg.norm(p, axis=-1, keepdims=True))

def arc(p):
    return np.r_[0., np.cumsum(np.linalg.norm(np.diff(p[:,:2], axis=0), axis=1))]

def sample(p, step):
    t=arc(p)
    q=np.linspace(0,t[-1],max(3,1+round(t[-1]/step)))
    return np.column_stack([np.interp(q,t,x) for x in p.T])

def blur(x, n):
    a=np.arange(-n,n+1)
    g=np.exp(-2.*(a/n)**2)
    return np.convolve(np.pad(x,n,mode='edge'),g/g.sum(),mode='valid')

def ij(p):
    u=np.int32(p*2)
    return np.clip(u[...,1],0,1319),np.clip(u[...,0],0,1199)

def taper(n, onset=.10, end=.12):
    t=np.linspace(0,1,n)
    return .075+.925*np.minimum(1,np.minimum(t/onset,(1.-t)/end))**.69

class Wood:
    def __init__(self, base, doc):
        self.base=Path(base)
        self.doc=doc
        with np.load(self.base/'front-layers.npz') as pre:
            self.oid=pre['object_id']
            self.z=pre['z_m']
        self.camera=np.asarray(doc['camera'])
        self.inv=np.linalg.inv(self.camera)
        self.scale=660./doc['span']
        self.U=np.random.default_rng(9021815).uniform
        self.queue=[]
        self.axes={}
        with np.load(self.base/'passes/structure.npz') as guides:
            for k in range(1,49):
                v=guides[f'axis{k}']
                p=(v[:,:3]@self.camera[:3,:3].T+self.camera[:3,3])*[self.scale,-self.scale,-1]+[300,330,0]
                self.axes[k]=np.c_[p,v[:,3]*self.scale]
        self.wood=(self.oid>0)&(self.oid<=48)
        self.near=cv2.GaussianBlur(np.float32(self.oid>=500),(0,0),5.)
        self.root=self.axes[1][0]
        self.areas=np.bincount(self.oid.ravel(),minlength=49)[:49]/4
        self.neck={}
        for k in range(2,49):
            a=self.axes[k][0,:3]
            delta=lambda j:np.linalg.norm((self.axes[j][:,:3]-a)*[1.,1.,self.scale],axis=1)
            parent=min(range(1,k),key=lambda j:delta(j).min())
            neck=self.axes[parent][delta(parent).argmin(),3]
            self.neck[k]=(parent,max(neck,self.axes[k][0,3]))
        # Cast the sun direction into the two-dimensional sketch frame.
        sun=doc.get('lighting',{}).get('toward_sun_xyz',[-.79,-.31,.53])
        self.dark=unit((self.camera[:2,:3] @ sun)*[-1.,1.])

    def emit(self,k,p,w,a,brush,score,phase):
        if len(p)<3 or a<.10 or score<=0:return
        width=np.maximum(.045,np.broadcast_to(w,len(p)))
        hits=ij(p)
        ok=np.flatnonzero(self.oid[hits]==k)
        if not len(ok):return
        s=ok[np.argmin(np.abs(ok-(len(p)-1)/2))]
        j,i=hits[0][s],hits[1][s]
        x,y=(i+.5)/2,(j+.5)/2
        world=self.inv@[(x-300)/self.scale,(330-y)/self.scale,-self.z[j,i],1.]
        lo=np.floor(np.min(p-.54*width[:,None],axis=0)).astype(int)
        hi=np.ceil(np.max(p+.54*width[:,None],axis=0)).astype(int)
        ev=dict(kind='draw',mesh=mesh(k),cluster=None,brush=brush,d=contour(np.c_[p,width]),
                a=round(float(min(1.,a)),3),xy=[x,y],world=np.round(world[:3],6).tolist(),
                bounds=np.r_[lo,hi].tolist())
        self.queue.append((score,phase,k,ev))

    def axes_study(self,k):
        if self.areas[k]<3:return
        U=self.U
        q=sample(self.axes[k],.84)
        T=unit(np.gradient(q[:,:2],axis=0))
        N=np.c_[-T[:,1],T[:,0]]
        # Use a single normal orientation along each growth axis.
        if np.median(N@self.dark)<0:N=-N
        grid=np.linspace(-1.14,1.14,21)
        xy=q[:,None,:2]+N[:,None,:]*(grid[None,:,None]*q[:,None,3:4])
        keygrid=self.oid[ij(xy)]
        owned=keygrid==k
        # The child's value stroke starts just inside the fused collar.
        # Never extend its external contour beyond the actual sky line.
        if k>1:
            parent,neck=self.neck[k]
            along=np.linalg.norm((q[:,:3]-q[0,:3])*[1.,1.,self.scale],axis=1)
            beginning=along<3.1*neck
            hull=keygrid==parent
            # Only blend into a parent whose front really is at this depth.
            shared=(np.abs(self.z[ij(xy)]-q[:,2:3])*self.scale<neck*1.42)
            owned|=hull&shared&beginning[:,None]
        cover=owned.mean(axis=1)
        lo=(owned.argmax(axis=1));hi=(len(grid)-1-owned[:,::-1].argmax(axis=1))
        # Only bridge pinholes smaller than a pen tip. A nearer branch always
        # splits a stroke, even when that stroke would be very high priority.
        forbidden=np.mean((self.wood[ij(xy)]&~owned)[:,6:15],axis=1)>.77
        visible=(blur(cover,3)>.105)&(~forbidden)
        start,end=grid[lo],grid[hi]
        span=np.maximum(.15,(end-start)*.5)
        center=(end+start)*.5
        for a,b in runs(visible):
            if b-a<5:continue
            n=b-a
            seg=q[a:b]
            mid=blur(center[a:b],4)
            radius=seg[:,3]*np.minimum(1.1,blur(span[a:b],3)+.09)
            origin=seg[:,:2]+N[a:b]*(mid*seg[:,3])[:,None]
            r=float(radius.mean());length=arc(origin)[-1]
            if length<3 or r<.27:continue
            richness=np.sqrt(r)*(length**.73)
            clear=float(np.mean(cover[a:b]))
            weight=richness*(.88+.35*clear)*(1.20 if k==1 else 1.)
            near=float(self.near[ij(origin)].mean())
            shade=np.clip(.92-.26*near,.63,1.)
            shoulder=False
            if k>1 and a<1+7.5*neck:
                # The collar is one continuous surface. If a young limb is
                # hidden by its own parent for a few cm, end the gesture on
                # the shoulder, instead of leaving two detached taper tips.
                foot=unit(q[a,:2]-q[0,:2]) if a>0 else T[0]
                origin_point=q[0,:2]-foot*min(1.45,.25*neck)
                line=np.linspace(origin_point,origin[0],12)
                test=self.oid[ij(line)]
                shoulder=bool(np.all((test==parent)|(test==k)))
            def flick(off,width,pressure,alpha,rank,phase,kind):
                step=max(1,int(np.clip(1.7+r*.15,1.6,3.8)))
                ii=np.unique(np.r_[np.arange(0,n,step),n-1])
                if len(ii)<3:return
                rr=radius[ii]
                m=len(ii)
                v=np.linspace(0,1,m)
                drift=off+U(-.057,.057,m)+U(-.135,.135)*np.sin(math.pi*v*2.)
                if m>=10:
                    drift+=np.interp(v,np.linspace(0,1,max(4,m//7)),U(-.078,.078,max(4,m//7)))
                path=origin[ii]+N[a:b][ii]*(drift*rr)[:,None]
                path+=U(-.13,.13,path.shape)
                w=np.maximum(.24,np.minimum(width*rr,pressure))*U(.69,1.23,m)
                lift=taper(m,min(.27,3./max(length,1)),min(.34,5.3/max(length,1)))
                if shoulder and phase==0:
                    L=np.linalg.norm(path[0]-origin_point)
                    if L>1.5:
                        count=max(2,round(L/2.))
                        neckpath=np.linspace(origin_point,path[0],count,endpoint=False)
                        path=np.vstack((neckpath,path))
                        w=np.r_[np.linspace(.50*width*rr[:min(len(rr),6)].mean(),max(.54*width*rr[:min(len(rr),6)].mean(),w[0]),count,endpoint=False),w]
                        w[count:count+2]=np.maximum(w[count:count+2],.88*w[count-1])
                        lift=np.r_[np.full(count,.9),np.maximum(lift,.15)]
                        lift[:count+2]=.9
                    else:
                        lift[:2]=.81
                w*=lift
                self.emit(k,path,w,alpha*shade,kind,rank,phase)
            # A wide side-of-pencil value, then a narrower, more directional
            # dragged edge. The exposed side always keeps a strip of paper.
            flick(.11,1.21,16.,min(.87,.39+.62/(1.+r)),weight,0,'wood shade')
            if r>1.16:
                flick(.48,.46,3.36,.79,min(78.,weight*.55),1,'bark ridge')
            if r>2.6 and length>9:
                flick(-.45,.29,1.87,.51,min(39.,weight*.24),2,'bark ridge')
                if k==1 and length>65 and a<8:
                    flick(.06,.21,1.68,.71,42.,2,'bark split')
            if r>3.5 and length>13:
                # Angular, interrupted pressure grooves instead of parallel rails.
                for _ in range(max(1,int(length/8))):
                    m=int(U(9,39));i=int(U(0,max(1,n-m)))
                    j=min(n,i+m)
                    idx=np.unique(np.round(np.linspace(i,j-1,max(6,round(m*.57)))).astype(int))
                    off=U(-.66,.68)
                    shift=U(-.25,.25,len(idx))+np.linspace(-.55,.55,len(idx))*U(-2.,2.)
                    path=origin[idx]+N[a:b][idx]*(off*radius[idx]+shift)[:,None]
                    w=U(.42,1.45,len(idx))*taper(len(idx),.2,.26)
                    self.emit(k,path,w,U(.53,.94),'bark split',U(1.,9.)+.95*min(r,12)+.12*len(idx),3)

    def edge_study(self):
        U=self.U
        sky=self.oid==0
        # The actual outside edge of the connected mesh, not the boundary
        # between two labels on a fork. The root remains an open, flat foot.
        mask=np.uint8(self.wood)
        silhouette=cv2.dilate(np.uint8(sky),np.ones((3,3),np.uint8))>0
        contours,_=cv2.findContours(mask,cv2.RETR_LIST,cv2.CHAIN_APPROX_NONE)
        for line in contours:
            if len(line)<14:continue
            p=line[:,0,:]
            clear=silhouette[p[:,1],p[:,0]]
            for first,last in runs(clear):
                if last-first<11:continue
                xy=(p[first:last]+.5)/2
                t=arc(xy)
                if t[-1]<5.:continue
                q=sample(xy,1.32)
                tang=unit(np.gradient(q,axis=0))
                # Stop at acute bends and split long sides at pressure changes.
                bends=np.flatnonzero((tang[2:]*tang[:-2]).sum(1)<.45)+1
                div=np.r_[0,bends,len(q)-1]
                for left,right in zip(div,div[1:]):
                    while right-left>=4:
                        b=min(right,left+int(U(96,136)))
                        piece=q[left:b+1].copy()
                        piece[1:-1]=.18*(piece[2:]+piece[:-2])+.64*piece[1:-1]
                        lengths=arc(piece)
                        if lengths[-1]<4:break
                        owned=self.oid[ij(piece)]
                        owned=owned[(owned>0)&(owned<=48)]
                        if not len(owned):break
                        k=int(np.bincount(owned).argmax())
                        N=np.c_[-tang[left:b+1,1],tang[left:b+1,0]]
                        # OpenCV exterior contours turn with the empty side on
                        # their left in image coordinates.
                        lit=np.mean(N@self.dark)
                        n=len(piece)
                        path=piece+N*U(-.24,.24,(n,1))
                        width=U(.57,1.52,n)*(1.+.27*lit)*taper(n,.09,.14)
                        score=lengths[-1]**.74*(1.36 if k==1 else .94)
                        root=np.mean(path[:,1])>self.root[1]-9.
                        if root:score+=27
                        elif np.max(path[:,1])>self.root[1]-10:score+=12
                        self.emit(k,path,width,.74+.17*lit,'broken edge',score,1)
                        left=b

    def details(self):
        # Reuse the V10 grain only where the anchor and most of the local
        # footprint remain on exposed timber after omitting eraser events.
        U=self.U
        transverse=[]
        weights={'bark split':1.05,'bark chip':.84,'bark ridge':.78,'bark scale':1.,'collar':1.61,'root':1.92}
        for e in self.doc['events'][:self.doc['structure']]:
            if e['brush'] not in weights:continue
            xl,yt,xr,yb=e['bounds']
            p=np.array(e['xy'])
            k=1 if e['mesh']==ROOT else int(e['mesh'].split('.')[-1])+1
            if self.oid[ij(p)]!=k:continue
            view=self.wood[max(0,yt*2):yb*2,max(0,xl*2):xr*2]
            val=float(view.mean()) if view.size else 0.
            if val<.45:continue
            length=math.hypot(yb-yt,xr-xl)
            score=(1.4+length**.68)*weights[e['brush']]*(.47+e['a'])*(.75+.25*val)*U(.78,1.13)
            if k==1 and e['brush'] in ('bark split','bark chip','bark ridge','bark scale'):
                score*=1.69
            if e['brush']=='root':score+=4.
            if k==1 and e['brush'] in ('bark scale','bark chip') and self.root[1]-p[1]<223:
                transverse.append((score,4,k,e))
                continue
            self.queue.append((score,4,k,dict(e)))
        # Preserve widely spaced runs of the original transverse bark accents.
        # Their short lengths make them easy to lose to long grain ranked by
        # area alone. Adjacent accents convey local turns of the stem.
        marked=[]
        for score,phase,k,e in sorted(transverse,key=lambda a:-a[0]):
            y=e['xy'][1]
            gap=min([abs(y-h) for h in marked] or [100.])
            if gap>21.:
                score=max(score,22.4-1.16*len(marked))
                marked.append(y)
            elif gap<3.5:score*=1.52
            self.queue.append((score,phase,k,dict(e)))

    def pick(self,count):
        for k in range(1,49):self.axes_study(k)
        self.edge_study()
        self.details()
        best=sorted(self.queue,key=lambda p:-p[0])[:count]
        best.sort(key=lambda p:(p[1],p[2]))
        return [e[-1] for e in best]

def build(base:Path,doc:dict,count:int)->list[dict]:
    if count<=0:return []
    return Wood(base,doc).pick(int(count))
