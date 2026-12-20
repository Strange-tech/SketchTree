"""SketchTree 10. Read the original Tree 08 linework and Tree 07 Cycles measurements.
All added ink is explicit variable-width black vector strokes.
"""
from collections import defaultdict, Counter
from pathlib import Path
import random, math, shutil, json, sys, re
import numpy as np
import cv2
from study import VIEWS,vector
from sketch_ink import contour

def clip(x):
    return np.clip(x,0.,1.)
def blur(a,s):
    return cv2.GaussianBlur(np.asarray(a,'f'),(0,0),s)
def up(a):
    return cv2.resize(np.asarray(a,'f'),(1200,1320),interpolation=cv2.INTER_LINEAR)
def name(n):
    return 'Spray.%03d'%n
def read(folder,tag):
    return json.loads((folder/(tag+'.json')).read_text(encoding='utf8'))
def hits(mask):
    return np.flatnonzero(np.diff(np.r_[0,np.int8(mask),0])).reshape(-1,2)
def rnd(v):
    return [round(float(x),5) for x in v]

class Surface:
    def __init__(self,view,plates,light_limits,sun,model,shoots):
        self.view=view
        self.mat=plates['camera'].astype(float)
        self.inv=np.linalg.inv(self.mat)
        self.scale=660/float(plates['span'])
        self.oid=oid=plates['object_id']
        self.z=z=plates['z_m']
        self.foliage=leaf=oid>=500
        self.q=(model['blades']@self.mat[:3,:3].T+self.mat[:3,3])*[self.scale,-self.scale,-1]+[300,330,0]
        self.ids=model['ids'];self.shoots=shoots
        self.broad=global_dark=up(plates['large_value'])
        light=up(plates['light'])
        lo,hi=light_limits
        # Estimate illumination only within the same visible object. Keep the
        # 2x resolution leaf/sky and front/back ownership all the way to the pen.
        self.lit=local=np.zeros_like(light)
        self.patch=patch=np.zeros_like(light)
        self.turn=turn=np.zeros_like(light)
        sx,sy=(self.mat[:2,:3]@np.array(sun)) * [1,-1]
        for k in range(137):
            q=self.q[self.ids==k+500]
            l,t=np.floor(q[:,:,:2].min((0,1))*2-9).astype(int)
            r,b=np.ceil(q[:,:,:2].max((0,1))*2+9).astype(int)
            sl=np.s_[max(t,0):b,max(l,0):r]
            mask=oid[sl]==k+500
            if not np.any(mask):continue
            for target,sigma in ((patch,7.8),(local,1.85)):
                w=blur(mask,sigma)
                v=blur(mask*light[sl],sigma)/np.maximum(.001,w)
                u=clip((hi-v)/(hi-lo))
                target[sl][mask]=(.62*u+.38*u*u*(3.-2.*u))[mask]
                if sigma>5:
                    # Direction of the group surface, evaluated on actual leaf hits.
                    gy,gx=np.gradient(w)
                    turn[sl][mask]=np.clip((gx*sx+gy*sy)*34.,-1,1)[mask]
        # Only rear hits may receive extra dark notes. A set of local depth
        # tests picks up serrations, isolated tips and interior openings. No
        # dilated contour, whitened strip or foreground distance falloff.
        contact=np.zeros_like(light); weight=0.
        front=np.zeros_like(oid);closest=np.zeros_like(oid,dtype='int32')
        strongest=np.zeros_like(light)
        grid=np.arange(z.size,dtype='int32').reshape(z.shape)
        for r in (2,5,10):
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,-1),(-1,1),(1,-1)):
                other=np.roll(grid,(dy*r,dx*r),(0,1))
                a=oid.flat[other]
                diff=z-z.flat[other]
                w=(.94-.36*(sx*dx+sy*dy))*(1.-r*.039)
                behind=(a!=oid)&leaf&(a>=500)&(diff>.38)
                v=behind*clip(.36+(diff-.38)*.68)*w
                contact+=v;weight+=w
                better=v>strongest
                strongest[better]=v[better]
                front[better]=a[better]
                closest[better]=other[better]
        # At the scale of a shoot, compare the actual sample to the surrounding
        # crown. A sheltered blade may be dark even when it faces the camera.
        far=np.zeros_like(light);nearby=np.zeros_like(light)
        for dy,dx in ((-17,3),(-26,-13),(-12,15),(-4,-18),(11,-12),(14,8),(0,25),(5,-36)):
            q=np.roll(z,(dy,dx),(0,1))
            k=np.roll(oid,(dy,dx),(0,1))
            overlap=(k>=500)&(k!=oid)&leaf
            far+=overlap*clip((z-q-.17)/.77)
            nearby+=overlap*clip((q-z-.17)/.77)
        self.recess=recess=clip(far/4.6)
        self.proud=proud=clip(nearby/4.6)
        self.front=front;self.opposite=closest
        self.contact=contact=clip(contact*3.3/weight)*(.27+.73*local)
        # Blend at the scale of interleaved sprigs, not a contour around
        # each mass. Tip pixels from the front and dark notes behind alternate.
        self.shelter=clip(.73*recess+.89*contact)
        self.near=near=clip((13.55-z)/3.7)
        # Follow the light over the whole tree. A normal exposure change can
        # lift a front face, but there is no instruction to clear its edge.
        self.base=clip(.82*global_dark+.40*patch+.25*turn-.168+.24*recess-.26*proud)*leaf
        self.target=clip(.39*global_dark+.43*patch+.37*local+.28*turn+.34*contact+.36*recess-.41*proud-.235)*leaf
        assert np.isfinite(self.target).all()
        self.visibility=cv2.distanceTransform(np.uint8(leaf),cv2.DIST_L2,5)
        self.density=blur(leaf,4.2)
        self.counts=Counter()

    def world(self,y,x):
        return rnd((self.inv@[((x+.5)/2-300)/self.scale,(330-(y+.5)/2)/self.scale,-self.z[y,x],1])[:3])

    def mark(self,coords,a,brush,pos,**fields):
        y,x=pos
        n=int(self.oid[y,x])-500
        assert n>=0
        if len(coords)<3 or a<.035:return None
        box=[math.floor(min(p[i]-p[2]*.56 for p in coords)) for i in (0,1)]
        box.extend(math.ceil(max(p[i]+p[2]*.56 for p in coords)) for i in (0,1))
        e=dict(kind='draw',brush=brush,cluster=n,mesh=name(n),xy=[(x+.5)*.5,(y+.5)*.5],
               world=self.world(y,x),bounds=box,a=round(min(1.,float(a)),3),d=contour(coords),**fields)
        if self.front[y,x]>0 and (self.contact[y,x]>.14 or brush=='under tip') and 'phase' not in fields:
            v,u=divmod(int(self.opposite[y,x]),1200)
            e.update(occluder=name(int(self.front[y,x])-500),frontWorld=self.world(v,u),
                     depthStep=round(float(self.z[y,x]-self.z[v,u]),4))
        self.counts[brush]+=1
        return e

    def diagonal(self,layer):
        """Project sweeps on the actual inkable surfaces. Each run has one mesh.
        Split at a change of ownership or the first visible sky sample."""
        rng=random.Random(31353+layer)
        R=rng.uniform
        noise=np.random.default_rng(415+layer*19)
        angle,pitch,step=[(-.88,1.08,.46),(-2.04,1.24,.46)][layer]
        ca,sa=math.cos(angle),math.sin(angle)
        rows=np.arange(-382.,385.,pitch)
        t=np.arange(-392.,395.,step)[None,:]
        h=rows[:,None]+noise.uniform(-.26,.26,(len(rows),1))
        h=h+6.8*np.sin(t/58.+h/31)+1.3*np.sin(t/16.+h/8.1)
        h+=.11*np.sin(t/2.+h/2.8)
        u=300.+ca*t-sa*h;v=203.+sa*t+ca*h
        x=np.int32(2*u).clip(0,1199);y=np.int32(2*v).clip(0,1319)
        keys=self.oid[y,x].copy()
        use=(keys>=500)&(u>0)&(u<600)&(v>0)&(v<660)
        if layer:use&=self.target[y,x]>.44
        keys[~use]=0
        blocks=defaultdict(list)
        for i,seq in enumerate(keys):
            bounds=np.r_[0,1+np.flatnonzero(seq[:-1]!=seq[1:]),len(seq)]
            for lo,hi in zip(bounds,bounds[1:]):
                k=int(seq[lo])
                if not k or hi-lo<5:continue
                while hi-lo>=5:
                    end=min(hi,lo+rng.randint(36,79))
                    m=(lo+end-1)//2
                    centre=(int(y[i,m]),int(x[i,m]))
                    val=float(self.base[centre] if not layer else self.target[centre])
                    density=float(self.density[centre])
                    if layer:val=max(.0,(val-.375)/.625)
                    if val>.047 and rng.random()<(.81 if not layer else .49)+.5*val:
                        a=R(.79,1.18)*(.05+.416*val**1.12 if not layer else .057+.342*val)
                        width=R(1.19,2.14) if not layer else R(.80,1.56)
                        a*=.79+.22*density
                        knots=list(range(lo,end-1,3))
                        if len(knots)<2:knots.append(m)
                        knots.append(end-1)
                        pts=[]
                        for j in knots:
                            s=(j-lo)/(end-1-lo)
                            pressure=.038+.97*max(0.,math.sin(math.pi*s))**.54
                            py,px=int(y[i,j]),int(x[i,j])
                            w=min(width*pressure*R(.74,1.29)*(.67+.65*float(self.base[py,px])),
                                  .91*float(self.visibility[py,px]))
                            pts.append((u[i,j]+R(-.09,.09),v[i,j]+R(-.09,.09),w))
                        if i%2:pts.reverse()
                        e=self.mark(pts,a,'mass tone' if not layer else 'turn hatch',centre,
                              **(dict(phase='mass',value=round(val,3)) if not layer else {}))
                        if e:
                            if not layer:blocks[(centre[1]//110,centre[0]//94)].append(e)
                            else:blocks[k-500].append(e)
                    lo=end+2
        if layer:return blocks
        result=[];last=(5,5)
        while blocks:
            def score(k):
                return sum(e['value'] for e in blocks[k])**.44-1.23*math.dist(k,last)
            last=max(blocks,key=score)
            result.extend(blocks.pop(last))
        return result

    def cuts(self):
        """Broken calligraphic accents just behind protruding, overlapping
        leaves. Follow the raw rear boundary for a few pixels, then lift.
        Sky and wood cannot accept an accent. No mark is painted on front tips.
        """
        rng=random.Random(1825)
        R=rng.uniform
        cells=defaultdict(list)
        rear=np.zeros_like(self.oid)
        h,w=self.z.shape
        grid=np.arange(h*w).reshape(h,w)
        for dy,dx in ((0,1),(1,0),(-1,0),(0,-1)):
            p=np.roll(grid,(dy,dx),axis=(0,1))
            gap=self.z-self.z.flat[p]
            use=(gap>.38)&self.foliage&self.foliage.flat[p]&(self.oid!=self.oid.flat[p])
            self.opposite[use]=p[use]
            self.front[use]=self.oid.flat[p[use]]
            rear[use]=self.oid[use]
        used=np.zeros_like(rear,dtype='uint8')
        for n in range(137):
            k=500+n
            blade=self.q[self.ids==k]
            left,top=np.maximum(0,(blade[:,:,:2].min((0,1))*2).astype(int)-3)
            right,bottom=np.minimum([w,h],(blade[:,:,:2].max((0,1))*2).astype(int)+3)
            contours,_=cv2.findContours(np.uint8(self.oid[top:bottom,left:right]==k),cv2.RETR_LIST,cv2.CHAIN_APPROX_NONE)
            for contour0 in contours:
                if len(contour0)<4:continue
                pp=contour0[:,0,:]+[left,top]
                cy,cx=pp[:,1],pp[:,0]
                use=rear[cy,cx]>0
                if use.sum()<2:continue
                for lo,hi in hits(use):
                    if hi-lo<2:continue
                    while hi-lo>=2:
                        end=min(lo+rng.randint(5,14),hi)
                        j=(lo+end-1)//2
                        y,x=int(cy[j]),int(cx[j])
                        val=float(self.target[y,x])
                        if val>.17 and used[y,x]==0 and rng.random()<.29+.50*val:
                            cv2.circle(used,(x,y),rng.randint(2,5),1,-1)
                            coords=[]
                            width=R(.48,1.14)
                            for m in range(lo,end):
                                yy,xx=int(cy[m]),int(cx[m])
                                s=(m-lo)/(end-lo-1)
                                amp=.14+.85*max(0.,math.sin(math.pi*s))**.63
                                coords.append(((xx+.5)*.5,(yy+.5)*.5,amp*width*R(.71,1.24)))
                            if len(coords)==2:
                                a,b=coords
                                coords.insert(1,((a[0]+b[0])*.5,(a[1]+b[1])*.5,width*.82))
                            e=self.mark(coords,R(.52,.95)*(.37+.69*val),'under tip',(y,x))
                            if e:cells[n].append(e)
                        lo=end+1
        return cells

    def pockets(self):
        """Choose shaded rear leaves with an exposed foreground neighbour.
        Hatch in short bundles, stopping at the first change of Z or mesh."""
        rng=random.Random(271828)
        R=rng.uniform
        yy,xx=np.nonzero((self.shelter>.53)&(self.contact>.14)&(self.target>.29)&(self.density>.46))
        seeds=list(range(len(yy)))
        rng.shuffle(seeds)
        occupied=np.zeros(self.z.shape,'uint8')
        groups=defaultdict(list)
        for j in seeds:
            x,y=int(xx[j]),int(yy[j])
            if occupied[y,x] or rng.random()>.45:continue
            val=float(self.target[y,x])
            cv2.circle(occupied,(x,y),rng.randint(5,10),1,-1)
            theta=R(-1.23,-.53)+.29*math.sin(x*.035+y*.017)
            ca,sa=math.cos(theta),math.sin(theta)
            count=rng.randint(3,7)
            k=int(self.oid[y,x])
            for a in range(count):
                lateral=2.1*(a-(count-1)/2)+R(-.45,.45)
                length=rng.randint(12,27)
                path=[];where=[]
                bend=R(-1.2,1.2)
                offset=R(-2.3,2.3)
                for i in range(length):
                    t=i/length
                    side=lateral+4*t*(1-t)*bend+.13*R(-1.,1.)
                    u=x+.5+ca*(i-length/2+offset)-sa*side
                    v=y+.5+sa*(i-length/2+offset)+ca*side
                    p,q=int(u),int(v)
                    if not (0<=q<self.oid.shape[0] and 0<=p<self.oid.shape[1]) or self.oid[q,p]!=k or abs(self.z[q,p]-self.z[y,x])>.29 or self.target[q,p]<.22:
                        if len(path)>=5:break
                        path=[];where=[];continue
                    path.append((u/2,v/2));where.append((q,p))
                if len(path)<5:continue
                # Place the 3D reference at a true rear sample, never at the
                # centre of the gap between the two leaves.
                centre=max(where,key=lambda qp:float(self.contact[qp]))
                if self.contact[centre]<.15:continue
                pts=[]
                width=R(.68,1.43)
                for i in list(range(0,len(path)-1,2))+[len(path)-1]:
                    s=i/(len(path)-1)
                    w=width*R(.67,1.32)*(.063+.95*max(0,math.sin(math.pi*s))**.53)
                    pts.append((*path[i],min(float(self.visibility[where[i]])*.95,w)))
                alpha=R(.4,.85)*(.32+.77*val)
                e=self.mark(pts,alpha,'sheltered leaf',centre)
                if e:groups[k-500].append(e)
        return groups

    def faces(self,n):
        """Draw along a blade, using the fold as the direction of the pen.
        Work in leaf order within the actual side shoots. Test 17 samples in
        projection along each flank against the Cycles object and Z channels."""
        rng=random.Random(69449+n*169)
        R=rng.uniform
        lo,hi=np.searchsorted(self.ids,[500+n,501+n])
        q=self.q[lo:hi]
        count=len(q)
        # Lower side in projection carries a broader nib. The second side
        # receives a lighter flick on selected shaded leaves.
        idx=np.where(q[:,4,1]>q[:,6,1],-1,1)
        rib=q[:,[0,2,5,8,10]]
        marks=[]
        s=np.linspace(0.,4.,17)
        i=np.minimum(3,np.int32(s));t=(s-i)[None,:,None]
        def along(p):
            return (1.-t)*p[:,i,:]+t*p[:,i+1,:]
        lower=rib.copy()
        lower[:,1:4]=q[np.arange(count)[:,None],np.array([2,5,8])[None,:]+idx[:,None]]
        upper=rib.copy()
        upper[:,1:4]=q[np.arange(count)[:,None],np.array([2,5,8])[None,:]-idx[:,None]]
        axis=along(rib)
        direction=axis[:,-1,:2]-axis[:,0,:2]
        length=np.linalg.norm(direction,axis=1)
        dx,dy=(direction/np.maximum(1e-5,length[:,None])).T
        order=np.arange(count)
        for layer,edge in enumerate((lower,upper)):
            edge=along(edge)
            path=axis*.52+edge*.48
            y=np.int32(path[:,:,1]*2).clip(0,1319);x=np.int32(path[:,:,0]*2).clip(0,1199)
            visible=(self.oid[y,x]==500+n)&(np.abs(self.z[y,x]-path[:,:,2])<.027)
            width=np.abs((edge[:,:,0]-axis[:,:,0])*dy[:,None]-(edge[:,:,1]-axis[:,:,1])*dx[:,None])
            for j in order[(visible.sum(1)>=5)&(length>2.22)]:
                runs=hits(visible[j])
                a,b=max(runs,key=lambda p:p[1]-p[0])
                if b-a<5 or (b-a)*length[j]<35:continue
                m=int((a+b)//2)
                centre=(int(y[j,m]),int(x[j,m]))
                value=float(self.target[centre]);depth=float(self.near[centre])
                recess=float(self.contact[centre])
                chance=(.11+.69*value+.38*recess) if layer==0 else (.052+.51*value+.21*recess)
                if R(0,1)>chance:continue
                # Unequal pressure on the two facets keeps the ridge legible.
                ink=R(.51,1.)*(.20+.82*value+.19*recess)*(.79+.27*depth)
                scale=R(.82,1.36) if not layer else R(.41,.96)
                points=[]
                ids=list(range(a,b-1,3))
                if len(ids)<2:ids.append(m)
                ids.append(b-1)
                for h in ids:
                    f=(h-a)/(b-a-1)
                    amp=.048+.95*max(.0,math.sin(math.pi*f))**.58
                    p=path[j,h]
                    radius=min(1.95,width[j,h]*.92+.34)
                    size=min(radius*scale*amp*R(.73,1.21),.94*self.visibility[y[j,h],x[j,h]])
                    points.append((float(p[0])+R(-.108,.108),float(p[1])+R(-.11,.11),float(size)))
                if points and points[0][0]>points[-1][0] and R(0,1)<.28:points.reverse()
                e=self.mark(points,ink,'leaf fold' if not layer else 'leaf flank',centre,
                       leaf=int(j),shoot=int(self.shoots[lo+j]))
                if e:marks.append(e)
        marks.sort(key=lambda e:(e['shoot'],e['leaf']))
        return marks

    def ink_plan(self):
        # Approximate local optical coverage. Never cancel a Tree 08 tip or
        # contour to make room for a tone. The removable skeleton is separate.
        self.cover=np.zeros((660,600),'f')
        self.skipped=0;self.lightened=0

    def deposit(self,e,check=False):
        a,b,c,d=e['bounds']
        x=max(0,a-1);y=max(0,b-1);w=min(600,c+1)-x;h=min(660,d+1)-y
        if min(w,h)<1:return False
        if check:
            u,v=(int(k) for k in e['xy'])
            col,row=(int(2*k) for k in e['xy'])
            target=float(self.target[row,col])
            area=np.s_[max(0,v-3):v+4,max(0,u-3):u+4]
            goal=(.11+.548*target)*max(.43,float(self.density[row,col]))+.047
            if e['brush']=='sheltered leaf':goal+=.084
            excess=float(self.cover[area].mean())-goal
            if excess>.07:
                self.skipped+=1
                return False
            if excess>-.07:
                self.lightened+=1
                e['a']=round(e['a']*max(.33,.68-4.4*excess),3)
        coords=np.asarray(NUM.findall(e['d']),dtype='f').reshape(-1,2)
        p=np.rint((coords-[x,y])*4).astype('i')
        ink=np.zeros((4*h,4*w),'uint8')
        cv2.fillPoly(ink,[p],255)
        sl=self.cover[y:y+h,x:x+w]
        sl+=(1.-sl)*cv2.resize(ink,(w,h),interpolation=cv2.INTER_AREA)*(.003*e['a'])
        return True

    def line(self,e):
        """Keep the geometric path, use the light on its own mesh for pressure."""
        u,v=(round(2*h-.5) for h in e['xy'])
        u=max(0,min(1199,u));v=max(0,min(1319,v))
        k=e['cluster']+500
        if self.oid[v,u]!=k:
            sy,sx=np.where(self.oid[v-5:v+6,u-5:u+6]==k)
            if len(sx):
                j=np.argmin((sx-5)**2+(sy-5)**2)
                u+=sx[j]-5;v+=sy[j]-5
        val=float(self.target[v,u]) if self.oid[v,u]==k else float(self.broad[v,u])
        out=dict(e)
        gain=(.58+.38*val) if e['brush']!='fork' else (.49+.33*val)
        out['a']=round(min(.99,e['a']*gain),3)
        return out

NUM=re.compile(r'-?[\d.]+')

def compose(old,form,view,model,shoots,out):
    ref=read(old,view)
    doc=read(form,view)
    # Each silhouette and fork produces its own sequence of structural strokes.
    boundary=ref['structure']
    assert 0<boundary==doc['structure']
    assert ref['camera']==doc['camera']
    assert [e['d'] for e in ref['events'][:boundary]]==[e['d'] for e in doc['events'][:boundary]]
    with np.load(old/(view+'-layers.npz')) as layers:
        f=Surface(view,layers,ref['lighting']['display_limits'],ref['lighting']['toward_sun_xyz'],model,shoots)
    linework=doc['events']
    events=[dict(e,a=round(e['a']*.83,3)) for e in ref['events'][:boundary]]
    structure=events[:]
    wood=[dict(e) for e in ref['events'][boundary:ref['mass']] if e['brush']=='wood shade']
    events.extend(wood)
    events.extend(f.diagonal(0))
    doc['mass']=mass=len(events)
    doc['lighting']=dict(ref['lighting'],global_strokes=mass-boundary)
    f.ink_plan()
    for e in events[boundary:]:f.deposit(e)
    secondary=f.diagonal(1)
    darks=f.pockets()
    tips=f.cuts()
    for g in doc['groups']:
        n=g['cluster']
        prior=linework[g['start']:g['end']]
        g['start']=len(events)
        events.extend(e for e in prior if e['kind']=='erase')
        # Reserve the complete branch and contour design before adding any ink.
        lines=[f.line(e) for e in prior if e['kind']=='draw']
        for e in lines:f.deposit(e)
        events.extend(e for e in lines if e['brush'] in ('fork','crown edge'))
        for e in secondary[n]:
            if f.deposit(e,True):events.append(e)
        events.extend(e for e in lines if e['brush'] not in ('fork','crown edge'))
        for e in f.faces(n):
            if f.deposit(e,True):events.append(e)
        for e in darks[n]:
            if f.deposit(e,True):events.append(e)
        events.extend(tips[n])
        g['end']=len(events)
    # The first substantial fork sets the enlarged review window. Store the
    # window in drawing coordinates so the gallery and 3D replay stay aligned.
    main=model['axis1']
    a=main[:,:3]
    fork_idx=[]
    for i in range(2,49):
        branch=model['axis'+str(i)]
        gap=np.linalg.norm(a-branch[0,:3],axis=1)
        if gap.min()<.002 and branch[0,3]>.009:fork_idx.append(int(gap.argmin()))
    spot=min(fork_idx) if fork_idx else len(main)//4
    uv=np.asarray(doc['camera'])[:2]@np.r_[a[spot],1.]
    focus=[round(.5+uv[0]/6,4),round(.5-uv[1]/6.6-.045,4),3.15]
    if out.name=='tree':focus=[.5,.708,3.05]
    doc.update(focus=focus,version=10,events=events,draws=len(events)-doc['erases'],
               budget=dict(skipped=f.skipped,lightened=f.lightened))
    print(view,len(events),mass,dict(Counter(e['brush'] for e in events)),doc['budget'],flush=True)
    out.mkdir(parents=True,exist_ok=True)
    vector(out/(view+'.svg'),doc)
    vector(out/(view+'-mass.svg'),dict(doc,events=events[:mass]))
    vector(out/(view+'-structure.svg'),dict(doc,events=structure))
    for suffix in ('-light.png','-depth.png','-value.png'):
        shutil.copyfile(old/(view+suffix),out/(view+suffix))
    shutil.copyfile(form/(view+'.svg'),out/(view+'-form.svg'))
    shutil.copyfile(form/(view+'-ids.png'),out/(view+'-ids.png'))
    (out/(view+'.json')).write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf8')

if __name__=='__main__':
    from draw import main
    main()
