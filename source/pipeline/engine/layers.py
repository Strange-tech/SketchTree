"""Local drawing guidance from first-hit depth. All distances are in scene metres.
Do not use ink already on the page to estimate depth. All maps share the EXR camera.
"""
import math
from collections import defaultdict
import numpy as np
import cv2

def blur(mat,s):
    return cv2.GaussianBlur(np.asarray(mat,'f'),(0,0),s,borderType=cv2.BORDER_REPLICATE)

def clip(x):return np.clip(x,0.,1.)
def ease(x):
    x=clip(x)
    return x*x*(3.-2.*x)
def width_weight(d,width):
    return ease(1.-d/np.maximum(1.,width))

def source_z(plate):
    """Estimate depth with a small Gaussian restricted to hits of the same spray.
    No background depth and no mixing across a discontinuity, even on perforated surfaces."""
    z=np.zeros(plate.id.shape,'f')
    for k,(x,y,r,b,median) in plate.groups.items():
        view=np.s_[2*y:2*b,2*x:2*r]
        hit=plate.oid[view]==k
        local=plate.z[view]
        def pool(a):
            return blur(cv2.resize(np.float32(a),(r-x,b-y),interpolation=cv2.INTER_AREA),3.05)
        density=pool(hit)
        close=pool(np.where(hit,local,0.))/np.maximum(.001,density)
        own=plate.id[y:b,x:r]==k
        z[y:b,x:r][own]=np.where(density>.025,close,median)[own]
    return z

def nearest(seed):
    distance,labels=cv2.distanceTransformWithLabels((~seed).astype('uint8'),cv2.DIST_L2,5,
                                                    labelType=cv2.DIST_LABEL_PIXEL)
    p=np.flatnonzero(seed)
    lookup=np.zeros(len(p)+1,int)
    lookup[labels.flat[p]]=p
    return distance,lookup[labels]

def sample(a,u,v,other=0):
    x,y=int(u+.5),int(v+.5)
    if 0<=y<a.shape[0] and 0<=x<a.shape[1]:return float(a[y,x])
    return other

def paint_map(values,mask,palette):
    """A fixed perceptually ordered set of colours. High values face the camera."""
    out=np.full((*mask.shape,3),255,'uint8')
    colors=np.array(palette,'f')
    out[mask]=np.column_stack([np.interp(values[mask],np.linspace(0,1,len(colors)),colors[:,k])
                                    for k in range(3)]).clip(0,255).astype('uint8')
    return out

class Relief:
    def __init__(self,f,min_gap=.38):
        self.f=f
        self.z=z=source_z(f)
        h,w=z.shape
        valid=f.id>0
        # Fixed scale in all four views, with a gentle depth gradient in each mass.
        self.near=near=ease((13.17-z)/3.15)*valid
        self.inks=defaultdict(list)
        # Adjacent projected regions. Compare the two *local* surface depths, not
        # the distance between the two branches to which their leaves are attached.
        lookup=np.arange(z.size).reshape(z.shape)
        a=[];b=[]
        for dy,dx in ((1,0),(0,1)):
            A=lookup[:h-dy,:w-dx];B=lookup[dy:,dx:]
            fa=f.id.flat[A];fb=f.id.flat[B]
            diff=z.flat[B]-z.flat[A]
            ok=(fa!=fb)&(fa>0)&(fb>0)&(abs(diff)>min_gap)
            a.append(np.where(diff>0,A,B)[ok])
            b.append(np.where(diff>0,B,A)[ok])
        a=np.concatenate(a);b=np.concatenate(b)
        # Require a coherent run. This suppresses isolated returns from a few
        # leaves seen through holes and gives the same threshold to all cameras.
        seed=np.zeros(z.shape,'uint8')
        seed.flat[a]=1
        seed.flat[b]=1
        count,cc,stats,_=cv2.connectedComponentsWithStats(cv2.dilate(seed,np.ones((3,3),'uint8')))
        lengths=stats[:,cv2.CC_STAT_AREA]
        keep=(lengths[cc.flat[a]]>46)
        a,b=a[keep],b[keep]
        gap=z.flat[b]-z.flat[a]
        direction=(a-b)
        vx=np.sign(np.where(abs(direction)==1,direction,0)).astype('f')
        vy=np.sign(np.where(abs(direction)>1,direction,0)).astype('f')
        # The upper, sun-facing lips are cleaner and broader. Lower rims retain
        # a few dark, pointed flicks. Coherent variation breaks up uniform outlines.
        def projected(vals):
            grid=np.zeros(z.shape,'f')
            np.add.at(grid.ravel(),a,vals)
            np.add.at(grid.ravel(),b,vals)
            return blur(grid,3.7)
        dx=projected(vx);dy=projected(vy)
        dn=np.hypot(dx,dy)+1e-5
        dx/=dn;dy/=dn
        support=clip(dn/.134)
        lx,ly=f.light.projected_sun
        light=clip(.5-.52*(dx*lx+dy*ly))
        noise=np.random.default_rng(492).standard_normal(z.shape).astype('f')
        variable=clip(.62+blur(noise,6.)*3.7+blur(noise,1.6)*.63)
        strength=(.32+.68*ease((gap-.39)/1.15))*(.53+.47*support.flat[a])
        strength*=.7+.3*near.flat[a]
        strength*=.55+.45*variable.flat[a]
        mass=blur(f.body,7.8)
        dense=clip((mass-.13)/.42)
        shade=clip(f.planes*.61+f.texture*.39)
        self.weight=clip(.31+.30*dense+.38*shade)
        strength*=clip(.64+.22*dense.flat[b]+.24*near.flat[a])
        # Keep the nearest and farthest samples separate. A pixel can only
        # receive a shadow when its own depth agrees with the back-side sample.
        def band(anchors,other,side):
            m=np.zeros(z.shape,'f')
            idx=np.zeros(z.shape,int)
            s=np.argsort(strength)
            m.flat[anchors[s]]=strength[s]
            idx.flat[anchors[s]]=other[s]
            dist,src=nearest(m>0)
            own=f.id==f.id.flat[src]
            same_plane=abs(z-z.flat[src])<.29
            agreement=(own|same_plane)&valid
            if side=='front':
                agreement&=z<z.flat[idx.flat[src]]-.22
            else:agreement&=z>z.flat[idx.flat[src]]+.22
            strength0=m.flat[src]*agreement
            return dist,src,strength0,idx.flat[src]
        fd,fs,fg,other=band(a,b,'front')
        bd,bs,bg,front=band(b,a,'rear')
        fg_width=(2.45+4.65*light.flat[fs]+2.44*variable)*(.65+.67*fg)
        bg_width=(6.+6.*light.flat[bs]+6.*variable)*(.74+.58*bg)
        # Preserve a strip of bare paper on the forward face. Draw a soft
        # receding wedge of graphite just behind it, strongest at the overlap.
        self.paper=paper=clip(width_weight(fd,fg_width)*fg*1.75*(.78+.38*light.flat[fs]))
        self.cast=cast=clip(width_weight(bd,bg_width*1.32)*bg*1.31)*(1-.91*paper)*self.weight
        self.seam=clip(width_weight(bd,bg_width*.46)*bg*1.84)*(1-paper)*self.weight
        # A lit rear sheet receives less ink even when the Z step is large.
        # Permit dark foreground edges to merge rather than outlining every form.
        self.paper=paper=clip(paper*(1.14-.191*f.light.local))
        self.cast=cast=cast*(.32+.78*f.light.local)
        self.seam*=.34+.68*f.light.local
        self.dx=-dx.flat[bs]
        self.dy=-dy.flat[bs]
        # Broad curvature responds to nearby sheets at similar depths. Estimate
        # an envelope on a larger scale than the individual leaf and its outline.
        levels=np.arange(9.25,14.9,.24)
        smooth=np.zeros_like(z)
        for level in levels:
            active=valid&(abs(z-level)<=.12)
            adj=blur(clip((.75-abs(z-level))/.52)*valid,10.3)
            gy,gx=np.gradient(adj)
            smooth[active]=np.clip((gy[active]*ly+gx[active]*lx)*34.,-1.,1.)
        self.turn=smooth
        self.body=clip(.40*f.light.local+.29*f.light.fine+.28*f.light.global_dark+.22*smooth-.093)
        self.intensity=clip(self.body*(.84+.16*near)+.40*cast+.08*self.seam)
        self.intensity*=(1.-.95*paper)
        self.intensity*=clip(f.rim*2.2)*valid
        self.front_band=(fg>.43)&(fd<3.3)&(self.paper>.42)
        self.back_band=(bg>.43)&(bd<4.6)&(self.cast>.43)
        self.near_seed=a;self.rear_seed=b
        # Build an edge list with both endpoint objects. The back surface owns
        # the new dark marks. Store enough information to inspect individual hits.
        for i in range(len(a)):
            back_z=int(b[i]);front_z=int(a[i])
            self.inks[int(f.id.flat[back_z])].append((back_z,front_z,float(strength[i])))
        self.stats={'local_gap_threshold_m':min_gap,'boundary_samples':len(a),
            'median_gap_m':round(float(np.median(gap)),3) if len(gap) else None,
            'white_band_samples':int(self.front_band.sum()),'dark_band_samples':int(self.back_band.sum()),
            'pairs':len(set(zip(f.id.flat[a].tolist(),f.id.flat[b].tolist())))}
    def diagrams(self,folder,name):
        f=self.f
        fg=f.oid>0
        z=f.z
        # Preserve native depth in metres with a separate hit index. Each entry
        # in near_seed pairs with the same entry in rear_seed on the paper grid.
        np.savez_compressed(folder/(name+'-layers.npz'),
            z_m=np.where(fg,z,0.).astype('f'),object_id=f.oid.astype('i2'),
            camera=f.mat,span=660/f.scale,owner=f.id.astype('i2'),local_z_m=self.z,
            light=f.light.linear,large_value=f.light.global_dark,value=f.light.value,local_value=f.light.local,
            paper=self.paper,shadow=self.cast,near_seed=self.near_seed.astype('i4'),
            rear_seed=self.rear_seed.astype('i4'),near_band=self.front_band,
            rear_band=self.back_band,threshold_m=self.stats['local_gap_threshold_m'])
        scale=clip((14.25-z)/4.75)
        depth=paint_map(scale,fg,[(49,76,126),(79,137,163),(148,188,174),
                                   (231,199,120),(232,132,65),(172,49,32)])
        cv2.imwrite(str(folder/(name+'-depth.png')),depth[:,:,::-1])
        base=np.clip(253.-f.alpha*46.-f.texture*34.-f.wood*48,85,255)
        base=np.repeat(base[:,:,None],3,axis=2)
        base[f.alpha<.015]=255
        for a,color in ((self.cast,(19,87,148)),(self.paper,(229,109,28))):
            mix=clip(a*1.31)[:,:,None]
            base=base*(1-mix)+np.array(color)*mix
        cv2.imwrite(str(folder/(name+'-edges.png')),np.uint8(base[:,:,::-1]))

    def pen(self,group,brush,pts,alpha):
        if brush in ('erase','tip'):return pts,alpha
        f=self.f
        depth=f.groups[group+500][4]
        distance=float(clip((13.36-depth)/3.42))
        leaf=brush.startswith('leaf')
        if leaf or brush=='rim':
            val=.50+.64*distance
        else:
            val=.57+.53*distance
        # A front lip is left unmarked rather than whitened after the fact.
        # Permit some interrupted rims and the occasional blade to cross the gap.
        c=0.;new=[];tone=0.
        for x,y,w in pts:
            u=int(x+.5);v=int(y+.5)
            if not (0<=u<600 and 0<=v<660):
                new.append((x,y,w));continue
            lift=float(self.paper[v,u])
            if self.z[v,u]>0 and f.id[v,u]!=group+500 and self.z[v,u]<depth-.30:
                lift=max(lift,.86 if leaf else 1.)
            tone+=float(f.light.value[v,u])
            turn=float(self.turn[v,u])
            cast=float(self.cast[v,u])
            if brush=='rim':
                lift*=.73 if turn>0 else .92
            elif leaf:lift*=.88
            width=1.+((.84+.25*distance+.15*cast)*(1-.92*lift)-1)
            new.append((x,y,w*width))
            c+=max(.03,(1-.96*lift)*(1+.19*cast))
        frac=c/len(pts)
        tone/=len(pts)
        val*=.89+.13*tone if leaf or brush in ('twig','rim') else .52+.37*tone
        if brush=='rim':val*=1.13-.16*tone
        if brush=='twig':val*=.88
        if brush in ('contact','curl'):val*=.93-.24*distance
        if brush=='hatch':val*=.98-.10*distance
        return new,alpha*(1.+(val*frac-1.))

    def bands(self,n,session):
        """Directional shadow strokes on the recessed spray. Each carries references
        to the visible 3D hit on both sides and the depth step in this projection."""
        g=n+500;f=self.f
        rng=session.rng
        r=rng.uniform
        j=session.j
        marks=self.inks[g][:]
        rng.shuffle(marks)
        busy=[]
        for index,opposite,importance in marks:
            importance*=float(self.weight.flat[index])*(.55+.69*float(f.light.local.flat[index]))
            if importance<.19 or r(0,1)>.27+importance*.61:continue
            y,x=divmod(index,f.id.shape[1])
            if any((x-q[0])**2+(y-q[1])**2<q[2] for q in busy):continue
            other=int(f.id.flat[opposite])
            if other==g:continue
            dx,dy=float(self.dx[y,x]),float(self.dy[y,x])
            # Each small bundle follows a local tangent, the hatching runs into the shadow.
            tx,ty=-dy,dx
            p=session.hit(other,(x,y))
            back=session.hit(g,(x,y))
            if back[2]-p[2]<.24:continue
            busy.append((x,y,r(3.7,7.3)**2))
            length=r(5.1,13.4)*(.73+.52*importance)
            line_count=rng.randint(3,6)
            signed=1. if dx*dy>=0 else -1.
            lean=r(.23,1.08)*signed
            alpha=r(.48,.91)*(.31+.75*importance)
            w=r(.65,1.31)
            slope=r(-.5,.5)
            for k in range(line_count):
                off=(k-line_count*.5)*r(1.04,1.47)
                l=length*r(.6,1.18)*(1-.27*abs(off)/4.4)
                q=[]
                begin=r(-.76,1.87)
                for t in (0.,.18,.43,.68,.84,1.):
                    d=l*t+begin
                    lateral=off+lean*d+slope*math.sin(math.pi*t)+.25*j()
                    u=x+dx*d+tx*lateral;v=y+dy*d+ty*lateral
                    if int(sample(f.id,u,v))!=g or sample(self.paper,u,v)>.27 or sample(f.wood,u,v)>.38:
                        if len(q)>=2:break
                        continue
                    width=w*r(.66,1.39)*(.06+.98*math.sin(math.pi*(t*.78+.22))**.76)
                    q.append((u,v,width))
                if len(q)<3:continue
                hit=session.hit(g,q[len(q)//2])
                if hit[2]-p[2]<.24:continue
                session.gesture(q,alpha,'cast hatch',anchor=hit,occluder=f'Spray.{other-500:03d}',
                                frontWorld=session.world(p),depthStep=round(float(hit[2]-p[2]),4))
            if rng.random()<.37:continue
            # A broken, irregular line on the shadow side. It changes width with the
            # length and depth of the overlap. Do not close the entire perimeter.
            q=[]
            for i in range(-3,6):
                t=i*1.16
                inset=r(-.44,2.28)+.47*math.sin(1.47*i)
                u=x+dx*inset+tx*t;v=y+dy*inset+ty*t
                if int(sample(f.id,u,v))!=g or sample(self.paper,u,v)>.32 or sample(f.wood,u,v)>.38:
                    if len(q)>=3:break
                    q=[]
                    continue
                q.append((u,v,r(.38,2.21)*(.16+.97*math.sin((i+4)/9*math.pi))))
                if rng.random()<.43:
                    d=r(.46,2.74)
                    if sample(f.id,u+dx*d,v+dy*d)==g:
                        q.append((u+dx*d,v+dy*d,r(.24,.92)))
            if len(q)>=3:
                hit=session.hit(g,q[len(q)//2])
                if hit[2]-p[2]>=.24:
                    session.gesture(q,min(.99,alpha*1.48),'cast edge',anchor=hit,occluder=f'Spray.{other-500:03d}',
                                    frontWorld=session.world(p),depthStep=round(float(hit[2]-p[2]),4))

    def half_tones(self,n,session):
        """Light wrist-length groups, fading into the far half of each rounded form."""
        f=self.f
        g=n+500
        if g not in f.groups:return
        x,y,xr,yb,_=f.groups[g]
        v,u=np.where(f.id[y:yb,x:xr]==g)
        if len(u)<64:return
        rng=session.rng
        r=rng.uniform
        for k in rng.sample(range(len(u)),round(len(u)/193)):
            x0=x+u[k];y0=y+v[k];t=self.intensity[y0,x0]
            if t<.15 or r(.15,.93)>t+.16:continue
            angle=2.26+.28*math.sin(n*2.71)+.15*math.cos(y0*.04)+r(-.12,.12)
            a,b=math.cos(angle),math.sin(angle)
            l=r(10.5,23.5)
            count=rng.randint(5,10)
            pitch=r(1.16,1.92)
            amp=r(.21,.44)*(.77+.36*t)
            bow=r(-.84,1.77);slant=r(-.87,.62)
            for idx in range(count):
                v0=idx-count*.5
                c=v0*pitch+r(-.51,.51)
                h=l*r(.73,1.18)*(1-(v0/count)**2*1.98)
                path=[]
                for frac in (-.5,-.375,-.25,-.125,0.,.125,.25,.375,.5):
                    d=frac*h+v0*slant
                    q=c+bow*(1-4*frac**2)+r(-.26,.26)
                    px=x0+a*d-b*q
                    py=y0+b*d+a*q
                    if sample(f.id,px,py)==g and sample(self.intensity,px,py)>.115:
                        path.append((px,py))
                    else:
                        if len(path)>2:break
                        path=[]
                if len(path)>2:
                    session.line(path,r(.49,.94),amp,'model tone')
