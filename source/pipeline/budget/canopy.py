"""Budget-aware foliage. Optimise connected pressure gestures on a V10 projection."""
from collections import defaultdict
import math
from pathlib import Path
import cv2
import numpy as np
from sketch_ink import contour

H,W=660,600
def blur(m,s):
    return cv2.GaussianBlur(m.astype('f'),(0,0),s)

def bound(x):return np.clip(x,0.,1.)
def unit(v):return v/np.maximum(.0001,np.linalg.norm(v,axis=-1,keepdims=True))
def arclen(p):return np.r_[0,np.cumsum(np.linalg.norm(np.diff(p,axis=0),axis=1))]
def along(p,t,s):return np.column_stack([np.interp(s,t,q) for q in p.T])
def loc(p):
    return np.int32(p[...,1]).clip(0,H-1),np.int32(p[...,0]).clip(0,W-1)
def sample(a,p):return a[loc(p)]
def left(t):return np.stack([-t[...,1],t[...,0]],axis=-1)
def curves(m,sigma,level):
    c,_=cv2.findContours(np.uint8(blur(m,sigma)>level),cv2.RETR_LIST,cv2.CHAIN_APPROX_NONE)
    for p in sorted(c,key=lambda p:-len(p)):
        if len(p)<15:break
        q=cv2.approxPolyDP(p,max(.58,sigma*.32),True).reshape(-1,2)
        if len(q)>3:yield np.vstack([q,q[:1]]).astype(float)

class Crown:
    def __init__(self,base,doc):
        self.base=Path(base)
        self.doc=doc
        self.cam=np.linalg.inv(np.array(doc['camera']))
        self.scale=H/doc['span']
        with np.load(self.base/'front-layers.npz') as a:
            self.oid=a['object_id']
            self.z=a['z_m']
            self.cast=a['shadow'].astype('f')
            self.paper=a['paper'].astype('f')
            self.value=a['value'].astype('f')
            self.depth=a['local_z_m']
            self.shelter=np.float32(a['rear_band'])
            self.tip=np.float32(a['near_band'])
        self.leaf=cv2.resize(np.float32(self.oid>=500),(W,H),interpolation=cv2.INTER_AREA)
        self.wood=cv2.resize(np.float32((self.oid>0)&(self.oid<49)),(W,H),interpolation=cv2.INTER_AREA)
        img=cv2.imread(str(self.base/'preview.png'),cv2.IMREAD_GRAYSCALE)
        self.ink=1.-cv2.resize(np.float32(img),(W,H),interpolation=cv2.INTER_AREA)/255.
        self.cover=blur(self.leaf,2.6)
        self.area=int((self.cover>.19).sum())
        self.fine=blur(self.ink*(1-self.wood),1.6)
        self.q=blur(self.ink*(1-self.wood),3.6)
        self.keys={g['cluster']:g for g in doc['groups']}
        self.rank={g['cluster']:i for i,g in enumerate(doc['groups'])}
        selfseed=int(next(iter(self.base.name.encode()))+np.sum(self.leaf))
        self.seed=selfseed+7711
        self.cx=np.nonzero(self.cover>.2)[1].mean()

    def start(self,limit):
        self.rng=np.random.default_rng(self.seed+limit)
        self.U=self.rng.uniform
        self.limit=limit
        self.factor=f=float(np.clip((self.area/125000)**.44*(100./limit)**.345,.27,1.35))
        self.sigma=2.3+4.5*f
        self.needed=bound((.71*self.q+.29*self.fine)*.98+.038*self.cover+
                          .035*self.cast-.042*self.paper)*bound(self.cover*3.5)
        self.needed*=bound(1.-self.wood*1.1)
        self.needed=bound(self.needed+.085*blur(self.shelter,2.35)-.078*blur(self.tip,2.35))
        self.target=blur(self.needed,self.sigma*.78)
        self.shade=blur(.88*self.needed+.12*self.value*self.cover,1.4)
        self.used=np.zeros((H,W),dtype='f')
        self.taken=np.zeros((H,W),dtype='f')
        self.gy,self.gx=np.gradient(blur(self.needed,3+4*f))
        self.strokes=[]
        self.active=[]
        self.skipped=0
        self.remaining=[]

    def anchor(self,p):
        # Bind the gesture to an actual first-hit leaf near its centre, never
        # just the centre of the bounding rectangle, which can be open sky.
        order=np.argsort(np.abs(np.arange(len(p))-(len(p)-1)*.5))
        q=p[order]
        j,i=loc(q)
        uv=np.int32(2*q)
        y,x=uv[:,1].clip(0,1319),uv[:,0].clip(0,1199)
        hit=self.oid[y,x]>=500
        if hit.any():
            ix=hit.argmax()
            v,u=int(y[ix]),int(x[ix])
        else:
            for k in range(0,len(q),max(1,len(q)//4)):
                a,b=max(0,x[k]-10),max(0,y[k]-10)
                sy,sx=np.nonzero(self.oid[b:y[k]+11,a:x[k]+11]>=500)
                if len(sy):
                    m=np.argmin((sx+a-x[k])**2+(sy+b-y[k])**2)
                    v,u=int(sy[m]+b),int(sx[m]+a)
                    break
            else:return None
        n=int(self.oid[v,u])-500
        if n not in self.keys:return None
        a,b=(u+.5)*.5,(v+.5)*.5
        w=(self.cam@[(a-W*.5)/self.scale,(H*.5-b)/self.scale,-self.z[v,u],1])[:3]
        return n,[a,b],np.round(w,5).tolist()

    def deposit(self,p,w,a):
        # Approximate graphite in the occupied strip only. A stroke is one
        # continuous two-sided ribbon. No image pixels enter the output SVG.
        x,y=np.maximum(0,np.int32(np.min(p,axis=0)-w.max()-2))
        r,b=np.minimum([W,H],np.int32(np.max(p,axis=0)+w.max()+3))
        z=p-[x,y]
        N=left(unit(np.gradient(z,axis=0)))
        side=N*w[:,None]*.5
        outline=np.rint(np.r_[z+side,(z-side)[::-1]]*4).astype('i')
        pen=np.zeros(((b-y)*4,(r-x)*4),'uint8')
        cv2.fillPoly(pen,[outline],255)
        pen=cv2.resize(pen,(r-x,b-y),interpolation=cv2.INTER_AREA)
        local=self.used[y:b,x:r]
        local+=(1.-local)*(a/255.)*pen
        # A soft footprint prevents investing the next stroke on the same
        # dark patch while leaving the neighbouring volume untouched.
        m0,n0=max(0,x-15),max(0,y-15)
        m1,n1=min(W,r+15),min(H,b+15)
        self.taken[n0:n1,m0:m1]=blur(self.used[n0:n1,m0:m1],self.sigma*.66)

    def pen(self,p,w,a,brush,phase=False):
        if len(p)<3 or a<.04:return False
        p=np.clip(p,[1,1],[W-1,H-1])
        v=self.anchor(p)
        if v is None:return False
        n,xy,world=v
        a=float(np.clip(a,.04,.97))
        w=np.maximum(.055,np.broadcast_to(w,len(p))*(.14+.86*np.sin(np.linspace(0,np.pi,len(p)))**.45))
        w[[0,-1]]=.07
        pts=np.c_[p,w]
        box=[*np.floor(np.min(p-w[:,None]*.56,0)).astype(int).tolist(),
             *np.ceil(np.max(p+w[:,None]*.56,0)).astype(int).tolist()]
        e=dict(kind='draw',mesh='Spray.%03d'%n,cluster=n,brush=brush,xy=xy,
               a=round(a,3),d=contour(pts),bounds=box,world=world)
        if phase:e.update(phase='mass',value=round(float(sample(self.target,p).mean()),3))
        self.deposit(p,w,a)
        self.strokes.append(e)
        return True

    def rim(self,q,outer=True):
        # One broken calligraphic contour. Variable pitch and an occasional
        # return of the nib give pointed tips without drawing a smooth halo.
        f=self.factor;U=self.U
        t=arclen(q);L=t[-1]
        step=1.04+1.95*f
        n=min(60,max(6,int(L/step)))
        s=np.linspace(0,L,n+1)
        s[1:-1]+=U(-.36,.36,n-1)*L/n
        p=along(q,t,s)
        d=min(5,.15*L)
        T=unit(along(q,t,s+d)-along(q,t,s-d))
        N=left(T)
        lo=sample(self.cover,p+N*2.8)
        hi=sample(self.cover,p-N*2.8)
        sign=(-1 if np.mean(lo)>np.mean(hi) else 1) if outer else self.rng.choice([-1.,1.])
        N*=sign
        leaf=(.78+1.68*f)*U(.71,1.39)
        p+=N*(leaf*U(-1.28,.94,len(p)))[:,None]
        shade=sample(self.shade,p-N*(3.3 if outer else 1))
        stretch=U(.2,1.9,len(p))
        tips=(U(0,1,len(p))<.48)
        if not outer:tips&=U(0,1,len(p))<.72
        q=p+N*(leaf*stretch*tips)[:,None]+T*(U(-.32,.21,len(p))*leaf)[:,None]
        # Triangular silhouette flicks are traced in the same movement.
        z=np.empty((len(q)*2,2),'f')
        z[::2]=q
        z[1::2]=q+T*((.04+U(.21,.79,len(q)))*L/n)[:,None]-N*((.77+stretch)*leaf*tips)[:,None]
        tone=np.clip(shade*2.35,.06,1.)
        weight=(.66+1.4*f)*U(.84,1.19)
        w=np.repeat(weight*(.59+1.14*tone),2)*U(.55,1.31,len(z))
        w[::2]*=np.where(tips,.25,.82)
        if outer:
            # Lose parts of a boundary in direct sunlight, then pick up the
            # shadowed tips. Keep pressure positive throughout the gesture.
            w*=np.repeat(.18+1.47*bound(.49+.54*np.sin(s/U(2.3,5.4)+U(0,6.28))),2)
        strength=(.42+.44*float(tone.mean()))*U(.82,1.12)
        z[1::2]+=N*(leaf*U(-1.27,1.34,len(q)))[:,None]+T*(leaf*U(-.3,1.44,len(q)))[:,None]
        if not outer:
            w*=U(.74,1.38)
        else:
            w*=1.22 if self.limit>250 else 1.64
        if (outer and self.limit<=170) or (not outer and U()<.68):
            # Draw spurs as a turn in the edge itself. Spacing comes from
            # the geometry, with the longest strokes around the roughest tips.
            a=z[:-1:2]
            b=z[1::2]
            apex=len(a)
            d=b-a
            temp=np.empty((apex*3,2),'f')
            temp[::3]=a
            temp[1::3]=a+.4*d+left(d)*U(-.38,.54,(apex,1))
            temp[2::3]=b
            ww=np.empty(apex*3,'f')
            ww[::3]=w[::2]
            ww[1::3]=w[1::2]*U(.6,1.62,apex)
            ww[2::3]=w[1::2]*.36
            z,w=temp,ww
        return self.pen(z[:-1],w[:-1],strength,'crown edge' if outer else 'fold line')

    def outline(self,count):
        f=self.factor;U=self.U
        paths=list(curves(self.leaf,1.35+2.45*f,.2))
        if not paths:return
        length=np.array([arclen(p)[-1] for p in paths])
        # Keep longer negative spaces even in a sparse sketch.
        use=np.where(length>max(16.,.45*length.sum()/count))[0][:count]
        if not len(use):use=[0]
        quota=count*length[use]/length[use].sum()
        parts=np.maximum(1,np.floor(quota).astype(int))
        while parts.sum()<count:parts[(quota-parts).argmax()]+=1
        while parts.sum()>count:parts[np.argmax(parts-quota-100*(parts<2))]-=1
        for j,n in zip(use,parts):
            p=paths[j]
            t=arclen(p)
            L=t[-1]
            x=np.linspace(0,L,n+1)
            x[1:-1]+=U(-.22,.22,n-1)*L/n
            for a,b in zip(x,x[1:]):
                q=along(p,t,np.linspace(a,b,max(5,int((b-a)/1.3))))
                self.rim(q)

    def scumble(self,x,y,mass):
        # Tapered sweeps of the pencil on its side. Each candidate stays on
        # one local ledge; foreground gaps split the stroke instead of linking
        # two patches with a stray line.
        f=self.factor;U=self.U;pos=np.array([x,y])
        v=self.shade[y,x]
        gradient=math.atan2(self.gy[y,x],self.gx[y,x])
        angle=(gradient+math.pi/2+math.pi/2)%math.pi-math.pi/2
        angle=.47*angle+U(-.41,.41)
        if U()<.48:angle=U(-.38,.35)
        normal=angle+U(1.68,2.48)
        if U()<.27:normal=angle+U(.79,1.35)
        T=np.array([math.cos(angle),math.sin(angle)])
        N=np.array([math.cos(normal),math.sin(normal)])
        extent=(11+54*f)*U(.73,1.32)*(1 if mass else .71)
        height=(3+16*f)*U(.64,1.21)*(1 if mass else .61)
        extent*=1.56 if mass else 1.27
        if self.limit<=250:height*=.83
        n=int(self.rng.integers(21,31) if mass else self.rng.integers(7,15))
        # Draw uneven clusters of turns like pencil side-scumbles. At each
        # short return the nib follows a local arc, never a repeated sawtooth.
        t=np.cumsum(U(.1,1.96,n))
        t=(t-t[0])/(t[-1]-t[0])-.5
        bias=U(-1.1,1.1)
        pts=pos+T*(t*extent)[:,None]+N*((t*t-.09)*height*U(-2.14,2.14))[:,None]
        sign=np.where(np.arange(n)%2,1.,-1.)*self.rng.choice([-1.,1.])
        sign[U(0,1,n)<.19]*=-1
        probes=pts[:,None]+N[None,None,:]*(sign[:,None]*np.linspace(0,height,10))[:,:,None]
        valid=(sample(self.cover,probes)>.073)&(sample(self.wood,probes)<.56)
        source=sample(self.shade,probes)
        stop=(source<max(.027,v*.24))|~valid
        depth=sample(self.depth,probes)
        stop|=(depth>0)&(depth[:,0:1]>0)&(depth[:,0:1]-depth>1.1)
        count=(~np.maximum.accumulate(stop,axis=1)).sum(1)
        active=count>0
        active[1:-1]|=active[2:]&active[:-2]
        if not active[n//2] or active.sum()<4:return False
        splits=np.where(np.diff(np.r_[0,active.astype('i'),0]))[0].reshape(-1,2)
        lo,hi=next((a,b) for a,b in splits if a<=n//2<b)
        if hi-lo<4:return False
        amp=height*(.04+.96*count/10.)*U(.10,1.19,n)
        # Bend a run towards the local high-value ridge. Retain an uneven
        # leading edge instead of drawing parallel waves over a silhouette.
        scan=pts[:,None,:]+N[None,None,:]*np.linspace(-height,height,11)[None,:,None]
        sample_tone=(sample(self.shade,scan)-.48*sample(self.taken,scan)).clip(.016,1.)**1.8
        mean=(sample_tone@np.linspace(-height,height,11))/sample_tone.sum(1)
        pts+=N*(.76*mean+height*.13*np.sin(t*8+U(0,6.28)))[:,None]
        env=.26+.74*np.cos(np.pi*t)
        along=U(-.33,.33,n)+sign*U(-.33,.33)+.53*bias*t*sign
        q=pts+(N*sign[:,None]+T*along[:,None])*(amp*env)[:,None]
        q=q[lo:hi]
        thin_ink=self.limit<=250
        if thin_ink:
            # Allow the sides of a clump to lead the sweep. Nib turns are
            # shorter at the far edge of the crown than at its dark core.
            q+=T*(U(-.24,.24,len(q))*height)[:,None]
            o=U(0,1)
            if o<.48:
                q=pts[lo:hi]+.24*(q-pts[lo:hi])
                q+=N*(height*(.51*np.sin(t[lo:hi]*U(8.,19.)+U(0,6.28))+.18*np.sin(t[lo:hi]*U(21.,36.))))[:,None]
                q+=N*(U(-.31,.32,len(q))*height)[:,None]+T*(U(-.22,.23,len(q))*height)[:,None]
            elif o<.78:
                q+=N*(height*(.46*np.cos(t[lo:hi]*U(10.,17.))))[:,None]
        if mass and U()<.46:
            # Slash and return using a low, asymmetric shadow edge.
            side=sign[lo:hi]
            q+=T*(height*.34*side)[:,None]+N*(U(-.08,.06,len(q))*height)[:,None]
        # Travel in leaf-shaped curves: a thick belly, a sharp change in
        # pressure at the point, and a fine line leaving on a different arc.
        a,b=q[:-1],q[1:]
        d=b-a
        l=len(a)
        off=left(d)*U(-.39,.31,(l,1))
        p=np.empty((l*4+1,2),'f')
        p[:-1:4]=a
        p[1::4]=a+.085*d+off*.36
        p[2::4]=a+.47*d+off
        p[3::4]=a+.90*d+off*.34
        p[-1]=q[-1]
        p+=U(-.74,.74,p.shape)*max(.62,f)
        if U()<.82:
            # Rapid small changes of direction at a curled leaf tip.
            noise=U(-1.,1.,(len(p),2))*(.43+.94*f)
            noise[::4]*=2.2
            p+=noise
        strength=float(np.mean(sample(self.shade,pts[lo:hi])))
        if mass:
            width=(.54+2.58*f**1.50)*U(.68,1.31)
            alpha=U(.40,.66)*(.28+1.48*strength)
        else:
            width=(.31+1.79*f**1.18)*U(.68,1.38)
            alpha=U(.64,.91)*(.34+1.38*strength)
        w=width*U(.37,1.74,len(p))
        # Strong pressure on the underside, low pressure at a sunlit tip.
        w*=.46+1.22*bound(sample(self.shade,p)*2.48)
        w[::4]*=U(.045,.31,l+1)
        w[1::4]*=U(.14,.88,l)
        w[2::4]*=U(.56,1.57,l)
        w[3::4]*=U(.14,1.,l)
        if thin_ink:
            # Vary the tilt during the movement, leaving a narrow dry seam.
            w*=.74
            alpha=min(1.,alpha*1.2)
            for i in range(1,len(p)-2,4):
                p[i]+=U(-1.85,1.85,2)
                p[i+1]+=U(-2.75,2.75,2)
        return self.pen(p,w,alpha,'broad shade' if mass else 'leaf hatch',mass)

    def shadows(self,count,mass):
        # Iteratively choose an underdrawn region by residual, at the scale of
        # the affordable brush. Avoid tracing the densest area repeatedly.
        step=max(3,int(self.factor*9))
        sl=np.s_[step//2::step,step//2::step]
        X,Y=np.meshgrid(np.arange(step//2,W,step),np.arange(step//2,H,step))
        target=self.target[sl]
        valid=(self.cover[sl]>.20)&(self.wood[sl]<.38)
        priority=(.77+.19*bound(self.cast[sl])+.12*bound(self.value[sl]))
        start=len(self.strokes)
        ban=np.zeros(target.shape,'f')
        scale=(1.04+.12*self.factor) if mass else 1.04
        for i in range(count*3+4):
            if len(self.strokes)-start>=count:break
            error=(target*scale-self.taken[sl])*valid
            score=((.76*error+.13*valid)*priority-ban)*self.U(.79,1.21,error.shape)
            j,k=np.unravel_index(score.argmax(),score.shape)
            x,y=int(X[j,k]),int(Y[j,k])
            if i%10==0:self.remaining.append(round(float(score[j,k]),4))
            if self.scumble(x,y,mass):
                m0,m1=max(0,j-4),j+5
                n0,n1=max(0,k-4),k+5
                d=(X[m0:m1,n0:n1]-x)**2+(Y[m0:m1,n0:n1]-y)**2
                ban[m0:m1,n0:n1]+=(.29 if mass else .042)*np.exp(-d/(11*step*step))
            else:ban[j,k]+=1.
        return len(self.strokes)-start

    def accents(self,count):
        if count<=0:return
        U=self.U;f=self.factor
        # Contours of projected changes in illumination and occlusion identify
        # ledges *within* the crown. Greedy selection favours negative spaces
        # and shadow boundaries that are still missing from the drawing.
        choices=[]
        size=11+67*f
        for level in (.10,.18,.27,.37,.485):
            for path in curves(self.needed,1.+1.74*f,level):
                t=arclen(path)
                n=max(1,round(t[-1]/(size*U(.67,1.17))))
                for a,b in zip(np.linspace(0,t[-1],n+1)[:-1],np.linspace(0,t[-1],n+1)[1:]):
                    if b-a<max(7.,size*.45) or n==1:continue
                    q=along(path,t,np.linspace(a,b,10))
                    if sample(self.cover,q).mean()<.24:continue
                    choices.append(q)
        if not choices:return
        pts=np.stack(choices)
        ji=loc(pts)
        objective=self.needed[ji]
        contrast=(np.hypot(self.gx[ji],self.gy[ji]).mean(1)*16+.31)
        factor=(.74+.56*contrast)*U(.79,1.22,len(pts))
        selected=np.zeros(len(pts),bool)
        for _ in range(min(len(pts),count)):
            score=((.56*objective-1.12*self.taken[ji]).mean(1)+.225)*factor
            score[selected]=-1e3
            i=int(score.argmax());selected[i]=True
            self.rim(choices[i],False)

    def build(self,limit,remaining):
        self.start(limit)
        f=self.factor
        nr=int(remaining*min(.29,.048+.22*f))
        mass=int(remaining*min(.58,.20+.28*f))
        self.outline(max(1,nr))
        self.shadows(mass,True)
        self.accents(int(max(0,remaining-len(self.strokes))*(.56 if limit<301 else .53)))
        self.shadows(remaining-len(self.strokes),False)
        # Fine finishing notes at actual blade tips, for a sparse projecting
        # canopy where a broad shading gesture cannot fit the open spaces.
        if len(self.strokes)<remaining:
            prior=[e for e in self.doc['events'][self.doc['mass']:] if e['kind']=='draw' and e['brush']=='edge leaf']
            order=sorted(prior,key=lambda e:(-e['a'],e['xy'][0]))
            self.strokes.extend(order[:remaining-len(self.strokes)])
        return self.strokes
