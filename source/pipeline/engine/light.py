"""Light guides for foliage masses, turning planes and fine accents."""
import math
import random
import re
import cv2
import numpy as np
from layers import blur,clip,ease

def small(a):
    return cv2.resize(np.float32(a),(600,660),interpolation=cv2.INTER_AREA)

def weighted(values,mask,sigma):
    return blur(values*mask,sigma)/np.maximum(1e-5,blur(mask,sigma))

def diffuse(raw):
    """Remove material colour and compensate for partial coverage at leaf edges."""
    return sum(w*(raw['Diffuse Direct.'+k]+raw['Diffuse Indirect.'+k])
               for k,w in zip('RGB',(.2126,.7152,.0722)))

class Light:
    def __init__(self,f,raw,photo_prior=None):
        self.f=f
        if photo_prior is not None:
            from photo_light import apply
            apply(self,f,raw,photo_prior)
            return
        signal=diffuse(raw)
        coverage=np.clip(raw['Combined.A'],0.,1.)
        self.linear=small(signal)/np.maximum(.06,f.alpha)
        self.high=signal/np.maximum(.06,coverage)
        self.coverage=coverage
        self.leaf=m=small(f.oid>=500)
        # One value key for the entire silhouette, with partial exposure
        # compensation between the backlit and sun-facing cameras.
        wide=weighted(self.linear,m,29.)
        plane=weighted(self.linear,m,10.)
        self.envelope=.62*wide+.38*plane
        mask=m>.5
        a,b=np.percentile(self.envelope[mask],[4,95])
        a=.88*a+.12*.115
        b=.91*b+.09*.424
        self.limits=[float(a),float(b)]
        def shade(v):
            u=(b-v)/max(.10,b-a)
            return .6*clip(u)+.4*ease(u)
        self.global_dark=shade(self.envelope)
        # The fine signal refers to hits of the same visible spray only.
        # This avoids blurring foreground lights and rear occlusion together.
        local=weighted(self.linear,m,3.8)
        for k,(x,y,r,d,_) in f.groups.items():
            sl=np.s_[2*y:2*d,2*x:2*r]
            hit=(f.oid[sl]==k)
            def reduce(arr):
                return blur(cv2.resize(np.float32(arr),(r-x,d-y),interpolation=cv2.INTER_AREA),4.8)
            den=reduce(hit)
            lit=reduce(self.high[sl]*hit)/np.maximum(.001,den)
            valid=(f.id[y:d,x:r]==k)&(den>.035)
            local[y:d,x:r][valid]=lit[valid]
        self.local=shade(.76*local+.24*plane)
        self.fine=shade(.66*weighted(self.linear,m,1.55)+.34*local)
        # Keep large groups of lights and darks, with smaller turning planes.
        self.value=clip(.62*self.global_dark+.38*self.local)
        self.wood=weighted(self.linear,f.wood,.84)
        self.wood_dark=clip(.26+.62*shade(self.wood*.56))
        self.projected_sun=f.mat[:2,:3]@np.asarray(f.sun['toward_sun_xyz'])
        self.projected_sun[1]*=-1

    def plates(self,folder,name):
        f=self.f
        # The raw light plate is displayed with a fixed gamma for all cameras.
        gray=clip(self.high/1.28)**.5
        raw=clip(1.-self.coverage*(1.-gray))
        cv2.imwrite(str(folder/(name+'-light.png')),np.uint8(raw*255+.5))
        # Group values, not strokes. Preserve transparent openings between limbs.
        cover=clip((blur(self.leaf,1.32)-.09)/.32)
        lump=.74*self.global_dark+.26*self.local
        q=np.digitize(lump,[.16,.37,.60,.81])
        steps=np.asarray([.12,.28,.45,.63,.80])[q]
        dark=steps*cover*(1-f.wood)+f.wood*self.wood_dark
        cv2.imwrite(str(folder/(name+'-value.png')),np.uint8(255*clip(1.-dark)+.5))

    def mass(self,session):
        """Lay broken side-of-pencil strokes into broad connected planes.
        Split each pass at the owner boundary for accurate 3D picking.
        Never visit this phase again during a spray's detail pass.
        """
        f=self.f
        relief=session.relief
        rng=random.Random(1729)
        R=rng.uniform
        start=len(session.events)
        def deposit(points,alpha,key,value,kind):
            if len(points)<3 or alpha<.038:return
            mid=points[len(points)//2]
            p=session.hit(key,mid)
            if math.dist(p[:2],mid[:2])>6.8:return
            e=session.gesture(points,alpha,kind,mesh=f'Spray.{key-500:03}' if key>=500 else
                              ('Root flare + central leader' if key==1 else f'Scaffold.{key-1:02}'),
                              anchor=p,phase='mass',value=round(float(value),3))
            if e and key>=500:e['cluster']=key-500
        session.timber.shade()
        value=self.value
        broad=clip((.75*value+.25*self.global_dark-.04)/.96)
        mass=clip((broad**1.17)*(.92+.18*relief.cast)*(1.-.91*relief.paper))
        mass*=clip(f.rim*2.25)*(1.-f.wood)
        # The primary diagonal links adjacent shadow patches. A second, oblique
        # pass touches just the cores, lifting often enough to keep paper visible.
        for layer,(angle,pitch,step) in enumerate([(-.88,1.63,1.72),(-2.02,1.92,1.57)]):
            if layer:mass=ease((mass-.625)/.4)
            ca,sa=math.cos(angle),math.sin(angle)
            i=np.arange(-380.,385.,pitch)
            t=np.arange(-392.,395.,step)
            noise=np.random.default_rng(357+layer)
            s=i[:,None]+noise.uniform(-.36,.36,(len(i),1))
            base=t[None,:]
            s=s+4.8*np.sin(base/49.+s/28)+1.21*np.sin(base/16.+s/9.)
            s+=noise.uniform(-.155,.155,s.shape)
            x=300+ca*base-sa*s;y=205+sa*base+ca*s
            u=np.rint(x).astype(int).clip(0,599);v=np.rint(y).astype(int).clip(0,659)
            keys=f.id[v,u].copy();tones=mass[v,u]
            keys[(tones<.052)|(x<0)|(x>599)|(y<0)|(y>659)]=0
            traces=[]
            for row,ids in enumerate(keys):
                stops=np.r_[0,np.flatnonzero(np.diff(ids))+1,len(ids)]
                for lo,hi in zip(stops,stops[1:]):
                    g=int(ids[lo])
                    if not g or hi-lo<3:continue
                    while hi-lo>=3:
                        end=min(hi,lo+rng.randint(11,24))
                        shade=tones[row,lo:end]
                        val=float(shade.mean())
                        if rng.random()<.65+.42*val:
                            width=R(.97,1.87) if not layer else R(.69,1.25)
                            alpha=(.070+.292*val)*R(.70,1.19) if not layer else (.061+.167*val)*R(.7,1.2)
                            bend=R(-.81,.81)
                            pp=[]
                            for j in range(lo,end):
                                b=max(0.,math.sin(math.pi*(j-lo)/(end-lo-1)))
                                w=width*(.1+.96*b**.44)*R(.72,1.3)*(.34+.73*float(tones[row,j])/max(.26,val))
                                pp.append((x[row,j]-sa*bend*b,y[row,j]+ca*bend*b,w))
                            if row%2:pp.reverse()
                            # Draw neighbouring shadow bundles together, strongest first.
                            cx,cy=pp[len(pp)//2][:2]
                            traces.append(((int(cx/58),int(cy/48)),row,g,pp,alpha,val))
                        lo=end+rng.randint(0,2)
            blocks={}
            for cell,row,g,pp,alpha,val in traces:
                blocks.setdefault(cell,[]).append((row,g,pp,alpha,val))
            pt=(5,4)
            while blocks:
                def score(c):
                    area=blocks[c]
                    avg=sum(p[-1] for p in area)/len(area)
                    return .44*min(1.,len(area)/38)+avg-.17*math.dist(c,pt)
                pt=max(blocks,key=score)
                for _,g,pp,alpha,val in blocks.pop(pt):
                    deposit(pp,alpha,g,val,'mass tone')
        session.groups.append(dict(mesh=None,cluster=None,phase='mass',start=start,end=len(session.events)))
        session.mass_end=len(session.events)

class InkBudget:
    """Estimate coverage from accepted graphite ribbons, excluding the reversible
    structure layer. Reserve isolated leaf accents even in a deep shadow.
    """
    def __init__(self,session):
        self.coverage=np.zeros((660,600),np.float32)
        self.rejected=0;self.lightened=0
        self.target=clip(.136+.305*session.f.light.value+.118*session.relief.cast-.17*session.relief.paper)
        for e in session.events[session.boundary:]:
            self.deposit(e)
    def deposit(self,e):
        # 4x raster approximation of each Bezier control polygon.
        a,b,c,d=e['bounds']
        x=max(0,a-1);y=max(0,b-1);w=min(600,c+1)-x;h=min(660,d+1)-y
        if w<=0 or h<=0:return
        q=np.asarray(re.findall(r'-?[\d.]+',e['d']),dtype='f').reshape(-1,2)
        q=np.rint((q-[x,y])*4).astype('i')
        ink=np.zeros((4*h,4*w),'uint8')
        cv2.fillPoly(ink,[q],255)
        tile=self.coverage[y:y+h,x:x+w]
        tile+=(1-tile)*cv2.resize(ink,(w,h),interpolation=cv2.INTER_AREA)*(e['a']*.00315)
    def accept(self,e):
        if e['kind']=='erase':return True
        if e['brush'] in ('hatch','curl','model tone','contact','cast hatch'):
            a,b,c,d=e['bounds']
            x=max(5,min(594,(a+c)//2));y=max(5,min(654,(b+d)//2))
            zone=np.s_[y-5:y+6,x-5:x+6]
            measured=float(self.coverage[zone].mean())
            target=float(self.target[zone].mean())
            if e['brush']=='cast hatch':target+=.104
            if measured>target+.066:
                self.rejected+=1
                return False
            if measured>target-.095:
                self.lightened+=1
                amount=max(.25,1.-4.15*(measured-target+.095))
                e['a']=round(e['a']*amount,3)
        self.deposit(e)
        return True
