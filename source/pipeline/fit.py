"""Fit connected V9 scaffold paths to fixed source landmarks and crown silhouettes."""
from pathlib import Path
import json, hashlib
import numpy as np
import cv2
from PIL import Image

def fit(here, key, photo, out):
    src = json.loads((here/'landmarks.json').read_text(encoding='utf-8-sig'))[key]
    sha = hashlib.sha256(photo.read_bytes()).hexdigest()
    rng = np.random.default_rng(int(sha[:8],16))
    cv2.setRNGSeed(int(sha[:7],16))
    mask = np.array(Image.open(here/'masks'/f'{key}.png').convert('L'))
    assert mask.shape[::-1] == Image.open(photo).size
    yy,xx=np.where(mask>104)
    bx,by=xx.min(),yy.min()
    width=xx.max()-bx
    height=src['leader'][0][1]-by
    s=min(5.23/width,5.73/height)
    cx=bx+width/2
    cy=by+height/2
    def xz(x,y):
        return np.array([(x-cx)*s,3.0+(cy-y)*s])
    axes=[]
    def knots():
        return np.vstack(axes)
    allpaths=[src['leader']]+src['branches']
    for n,path in enumerate(allpaths):
        x,y,w=map(np.array,zip(*path))
        X,Z=xz(x,y)
        length=np.r_[0,np.cumsum(np.hypot(np.diff(X),np.diff(Z)))]
        f=length/length[-1]
        if n:
            k=knots()
            i=np.argmin(np.hypot(k[:,0]-X[0],k[:,2]-Z[0]))
            X[0],Z[0]=k[i,[0,2]]
            d=rng.choice([-1,1])*min(.91,length[-1]*rng.uniform(.18,.56))
            Y=k[i,1]+d*(f+.12*np.sin(f*np.pi*2))
        else:
            Y=rng.uniform(-.1,.1)*f+.05*np.sin(10*f)
        q=np.c_[X,Y,Z,np.maximum(.004,w*s*.5)]
        q=q[np.r_[True,np.linalg.norm(np.diff(q[:,:3],axis=0),axis=1)>.006]]
        assert len(q)>1 and np.linalg.norm(np.ptp(q[:,[0,2]],axis=0))>.031
        axes.append(q)
        for a,b in zip(path,path[1:]):
            cv2.line(mask,tuple(map(int,a[:2])),tuple(map(int,b[:2])),0,int(max(a[2],b[2])*1.32+2))
    # Keep sky holes and the spaces around exposed wood. No depth is read from RGB.
    mask[int(by+height*.934):]=0
    density=cv2.GaussianBlur(mask,(0,0),max(1,.043/s))
    yy,xx=np.where((mask>75)&(density>45))
    p=density[yy,xx].astype(float)**.77
    sub=rng.choice(len(p),min(21000,len(p)),p=p/p.sum(),replace=True)
    pts=xz(xx[sub],yy[sub]).T.astype('f')
    _,labels,c=cv2.kmeans(pts,137,None,(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_MAX_ITER,38,.002),3,cv2.KMEANS_PP_CENTERS)
    area=float(mask.sum()/255*s*s)
    size=np.clip(np.sqrt(area/12.3),.38,1.14)
    scale=size*rng.uniform(.79,1.16,len(c))
    # Bring outer shoots inwards to allow the V9 blades to project past the centre line.
    center=pts.mean(0)
    c=center+(c-center)*[1-.081*size,1-.072*size]
    depth=min(2.03,width*s*.43)
    r=np.linalg.norm((c-center)/np.maximum(.5,np.ptp(pts,axis=0)*.56),axis=1)
    D=depth*np.sqrt(np.maximum(.12,1-r*r))
    y=D*rng.uniform(-1,1,len(c))
    targets=np.c_[c[:,0],y,c[:,1]]
    # Branches start on existing knots. Grow into uncovered volumes in the crown.
    for step in range(len(axes),48):
        k=knots()
        delta=targets[:,None,:]-k[None,:,:3]
        dist=np.linalg.norm(delta,axis=2)
        cost=dist+.7*np.maximum(-delta[:,:,2],0)+.08*(k[None,:,3]<.01)
        near=cost.argmin(1)
        j=cost.min(1).argmax()
        start=k[near[j]]
        v=targets[j]-start[:3]
        if np.linalg.norm(v[[0,2]])<.16:v[0]+=.25*(1 if v[0]>=0 else -1)
        length=np.linalg.norm(v)
        v*=max(.66,1-.25*scale[j]/length)
        t=np.array([0,.26,.51,.77,1])[:,None]
        bend=np.sin(np.pi*t)*min(.22,length*.14)*np.array([rng.uniform(-.55,.55),rng.uniform(-.8,.8),rng.uniform(-.9,.32)])
        b=start[:3]+t*v+bend
        b[1:-1]+=rng.normal(0,.018,(3,3))
        large=np.clip(min(start[3]*.73,length*.021),.007,.037)
        axes.append(np.c_[b,large*(1-t)+.004*t])
    # Reattach entire, already meshed V9 sprays with all their original petioles.
    k=knots()
    used=np.zeros(len(k))
    order=rng.permutation(137)
    groups=[]
    for j in order:
        d=targets[j]-k[:,:3]
        length=np.linalg.norm(d,axis=1)
        loss=np.abs(length-.46*scale[j])+.8*np.abs(d[:,2]-.13*scale[j])+.155*used
        loss+=.12*(k[:,3]>.043)
        i=loss.argmin()
        used[i]+=1
        groups.append(dict(base=k[i,:3].tolist(),center=targets[j].tolist(),size=float(scale[j])))
    meta=dict(photo=photo.name,sha256=sha,projector=dict(cx=float(cx),cy=float(cy),s=float(s)),
              fitted_axes=len(allpaths),axes=[a.tolist() for a in axes],groups=groups)
    out.write_text(json.dumps(meta,separators=(',',':')),encoding='utf8')
    print(key,'fitted',len(allpaths),'axes; canopy scale',round(size,2),flush=True)
