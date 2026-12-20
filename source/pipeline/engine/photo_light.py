"""Estimate a camera-aligned illumination field from a single masked photo.

The VLM interprets the broad shadow pattern. Fine variation comes from actual
photo samples and from the normals of the attached Blender scene. The template
sun's diffuse pass is deliberately excluded from this mode.
"""
from pathlib import Path
import json
import cv2
import numpy as np
from PIL import Image, ImageOps

W, H = 600, 660


def box(mask):
    y,x = np.nonzero(mask)
    if len(x) < 40:
        raise ValueError('Insufficient foreground pixels for registration')
    return np.array([x.min(),y.min(),x.max()+1,y.max()+1],dtype=float)


def smooth(a, sigma):
    return cv2.GaussianBlur(np.asarray(a,'f'),(0,0),sigma,borderType=cv2.BORDER_CONSTANT)


def register(photo, mask, fit, f):
    rgb=np.asarray(ImageOps.exif_transpose(Image.open(photo)).convert('RGB'))
    alpha=np.asarray(Image.open(mask).convert('L'),'f')/255.
    if rgb.shape[:2]!=alpha.shape:
        raise ValueError('Photo and foreground mask must be aligned')
    if fit:
        mapping=json.loads(Path(fit).read_bytes())['projector']
        scale=mapping['s']*f.scale
        transform=np.float32([[scale,0,W/2-scale*mapping['cx']],
                              [0,scale,H/2-scale*mapping['cy']]])
    else:
        # Unfitted template: match full tree bounds, including the trunk.
        l,t,r,b=box(alpha>.41)
        a,c,x,y=box(f.oid>0)/2
        sx,sy=(x-a)/(r-l),(y-c)/(b-t)
        transform=np.float32([[sx,0,a-l*sx],[0,sy,c-t*sy]])
    lab=cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB)[:,:,0].astype('f')/255.
    def warp(v):
        return cv2.warpAffine(v,transform,(W,H),flags=cv2.INTER_LINEAR)
    # Premultiplication keeps bright backgrounds out of thin leaf silhouettes.
    support=warp(alpha)
    L=warp(lab*alpha)/np.maximum(support,1e-5)
    return L,support,transform


def estimate(f, photo, mask, fit, profile):
    leaf=cv2.resize(np.float32(f.oid>=500),(W,H),interpolation=cv2.INTER_AREA)
    light,valid,transform=register(photo,mask,fit,f)
    # The prompt and grid both describe the crown, not the whole image.
    left,top,right,bottom=box(leaf>.24)
    yy,xx=np.indices((H,W),dtype='f')
    lattice=np.float32(profile['grid'])
    gx=(xx+.5-left)*lattice.shape[1]/(right-left)-.5
    gy=(yy+.5-top)*lattice.shape[0]/(bottom-top)-.5
    zones=cv2.remap(lattice,gx.astype('f'),gy.astype('f'),cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE).clip(0,1)
    support=valid*np.clip(smooth(leaf,5)*3,0,1)*(1-f.wood)
    use=(support>.45)&(leaf>.24)
    if use.sum()<300:
        raise ValueError('Foreground mask does not overlap the projected canopy')
    # Winsorize hard highlights before they leak across a thin canopy gap.
    lo,hi=np.percentile(light[use],[3,97])
    light=np.clip(light,lo,hi).astype('f')
    def filtered(s):
        den=smooth(support,s)
        return smooth(light*support,s)/np.maximum(.00001,den),den
    middle,_=filtered(8.)
    q10,mid,q90=np.percentile(middle[use],[10,50,90])
    scale=max(float(q90-q10),.10)
    confidence=float(profile['confidence'])
    strength=float(profile['contrast'])
    def darkness(s):
        value,weight=filtered(s)
        # A dense observation carries more weight than an inferred gap.
        photo_dark=.5+np.clip((mid-value)/scale,-.85,.85)*(.58+.19*strength)
        trust=(.79-.18*confidence)*np.clip(weight/.21,0,1)
        return np.float32(np.clip(zones+trust*(photo_dark-zones),.035,.965))
    broad=.68*darkness(15.)+.32*darkness(8.)
    local=.6*darkness(5.)+.4*darkness(2.)
    fine=darkness(1.3)
    # The in-plane component scales with confidence. Diffuse light falls back
    # to camera-facing illumination, with no imposed left/right preference.
    xy=np.asarray(profile['direction'],float)
    spatial=xy/max(1.e-6,np.linalg.norm(xy))*(.22+.64*strength)*confidence
    # A sun seen through a low fork can sit below the crown in the photo
    # while still being above the horizon. Keep that glow in the spatial
    # field, but put the 3D sun behind the tree instead of under the soil.
    if profile['backlit']:
        spatial[1]=min(spatial[1],-.045)
    depth_sign=-1. if profile['backlit'] else 1.
    projected=np.array([spatial[0],-spatial[1],depth_sign*np.sqrt(max(0.,1.-spatial@spatial))])
    world=np.linalg.solve(f.mat[:3,:3],projected)
    world/=np.linalg.norm(world)
    meta=dict(type='PHOTO_FIELD',source='vision + foreground luminance + 3D normals',
              toward_sun_xyz=world.tolist(),direction_xy=xy.tolist(),
              contrast=strength,confidence=confidence,sha256=profile['sha256'],
              grid=profile['grid'],observation=profile['observation'],
              projected_crown=[left,top,right,bottom],registration=transform.tolist())
    return leaf,broad,local,fine,meta


def apply(field, plate, raw, prior):
    leaf,broad,local,fine,metadata=estimate(plate,**prior)
    plate.sun=metadata
    direction=np.float32(metadata['toward_sun_xyz'])
    incidence=sum(a*raw['Normal.'+k] for a,k in zip(direction,'XYZ'))
    # Preserve local shape cues only. A broad normal gradient must not replace
    # the measured exposure of an entire side of a tree.
    norm=cv2.resize(incidence,(W,H),interpolation=cv2.INTER_AREA)
    mean=smooth(norm*leaf,5)/np.maximum(smooth(leaf,5),.001)
    turn=np.clip(mean-norm,-1.,1.)
    field.leaf=leaf
    field.coverage=np.clip(raw['Combined.A'],0.,1.)
    field.global_dark=broad
    field.local=np.clip(local+.115*turn,0,1)
    field.fine=np.clip(fine+.17*turn,0,1)
    field.value=.62*broad+.38*field.local
    field.projected_sun=(plate.mat[:2,:3]@direction)*[1.,-1.]
    field.wood_dark=np.clip(.86-.72*norm,.18,.92)
    field.wood=1.-field.wood_dark
    field.limits=[.08,1.16]
    lo,hi=field.limits
    darkness=.55*field.local+.45*field.fine
    field.linear=hi-(hi-lo)*darkness
    field.envelope=hi-(hi-lo)*broad
    # Store a full-resolution light guide at the actual 3D hits, including
    # the same trunk and branch normals used in the wood pass.
    field.high=cv2.resize(field.linear,(2*W,2*H),interpolation=cv2.INTER_LINEAR)
    wood=(plate.oid>0)&(plate.oid<500)
    field.high[wood]=lo+(hi-lo)*np.clip(.14+.72*incidence[wood],.08,.82)
    field.high[plate.oid==0]=0.
