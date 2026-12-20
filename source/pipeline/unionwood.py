"""Build the V10 watertight wood skin from archived metre-space branch guides.
Usage: python unionwood.py --structure passes/structure.npz --out wood.npz
The 48 IDs are a triangle attribute of a single skin, never intersecting tubes.
"""
import sys, time, argparse, json, math, os
from pathlib import Path
if __name__=='__main__' and not sys.flags.no_user_site:
    import importlib.util, subprocess
    # Some Windows installs overlay NumPy 2 on top of a NumPy 1.x scientific stack.
    # Prefer the vendor's coherent stack when it has all three required packages.
    if 'anaconda' in sys.executable.lower() and subprocess.run([sys.executable,'-s','-c',
         'import importlib.util as m; assert all(m.find_spec(n) for n in ("numba","numpy","skimage","scipy"))']).returncode==0:
        sys.exit(subprocess.call([sys.executable,'-s',str(Path(__file__).resolve()),*sys.argv[1:]]))
import numpy as np
from numba import njit
from skimage.measure import marching_cubes
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
B=22

def unit(v):
    return v/max(np.linalg.norm(v),1e-9)

def segments(paths,step):
    # A transported frame keeps the bark flutes along the wood grain.
    ids=[]; data=[]
    for owner,q in enumerate(paths,1):
        q=np.array(q,dtype=float)
        length=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(q[:,:3],axis=0),axis=1))]
        r=q[:,3]
        d=length
        phase=owner*3.3823
        wood=np.clip((r-.009)/.034,0,1)
        r*=1+wood*(.038*np.sin(11.5*d+phase)+.017*np.cos(25*d+phase)+.015*np.sin(39*d+2*phase))
        # Root widening and branch collars accumulate where laterals originate.
        if owner<=48:
            for child in paths[owner:48]:
                gap=np.linalg.norm(q[:,:3]-child[0,:3],axis=1)
                j=gap.argmin()
                if gap[j]<.0002:
                    width=min(r[j],child[0,3])
                    r+=.115*width*np.exp(-((d-d[j])/max(2.1*width,.016))**2)
        if owner>1:
            r*=1+.075*np.exp(-((d-1.6*r[0])/max(1.3*r[0],.01))**2)
        t=np.gradient(q[:,:3],axis=0)
        u=np.array([math.cos(phase),math.sin(phase),.2])
        basis=[]
        for i,v in enumerate(t):
            v=unit(v)
            u=unit(u-v*(u@v))
            w=np.cross(v,u)
            angle=.56*d[i]+.18*np.sin(d[i]*7+phase)
            basis.append(math.cos(angle)*u+math.sin(angle)*w)
        basis=np.asarray(basis)
        for j in range(len(q)-1):
            p=q[j,:3];v=q[j+1,:3]-p
            if v@v<1e-13:continue
            ids.append(owner)
            data.append([*p,*v,r[j],r[j+1]-r[j],*basis[j],*(basis[j+1]-basis[j]),1/(v@v)])
    data=np.array(data)
    # All samples of a shared cell face are evaluated in the same world frame.
    reach=np.maximum(data[:,6],data[:,6]+data[:,7])[:,None]*1.75+3.5*step
    a=(data[:,:3]+np.minimum(0,data[:,3:6])-reach)/step
    b=(data[:,:3]+np.maximum(0,data[:,3:6])+reach)/step
    lo=np.floor(a).astype(np.int32);hi=np.ceil(b).astype(np.int32)
    blocks={}
    for i,(s,e) in enumerate(zip(lo//B,hi//B)):
        for x in range(s[0],e[0]+1):
            for y in range(s[1],e[1]+1):
                for z in range(s[2],e[2]+1):
                    blocks.setdefault((x*B,y*B,z*B),[]).append(i)
    return np.array(ids),data,lo,hi,blocks

@njit(cache=True)
def block(base,indices,ids,seg,lo,hi,h,ground):
    # Minimise over the segments of each branch first. Only distinct branches
    # receive an inter-branch blend, keeping thickness independent of sampling.
    shape=(B+1,B+1,B+1)
    d=np.full(shape,99.,np.float32)
    branch=np.full(shape,99.,np.float32)
    owners=np.zeros(shape,np.int16)
    radii=np.zeros(shape,np.float32)
    oldr=np.zeros(shape,np.float32)
    k=0
    while k<len(indices):
        owner=ids[indices[k]]
        x0=B;y0=B;z0=B;x1=0;y1=0;z1=0
        while k<len(indices) and ids[indices[k]]==owner:
            idx=indices[k];k+=1
            a=seg[idx]
            bx=max(0,lo[idx,0]-base[0]);ex=min(B,hi[idx,0]-base[0])
            by=max(0,lo[idx,1]-base[1]);ey=min(B,hi[idx,1]-base[1])
            bz=max(0,lo[idx,2]-base[2]);ez=min(B,hi[idx,2]-base[2])
            x0=min(x0,bx);x1=max(x1,ex)
            y0=min(y0,by);y1=max(y1,ey)
            z0=min(z0,bz);z1=max(z1,ez)
            for i in range(bx,ex+1):
                x=(base[0]+i)*h-a[0]
                for j in range(by,ey+1):
                    y=(base[1]+j)*h-a[1]
                    for l in range(bz,ez+1):
                        z=(base[2]+l)*h-a[2]
                        t=min(1.,max(0.,(x*a[3]+y*a[4]+z*a[5])*a[14]))
                        px=x-t*a[3];py=y-t*a[4];pz=z-t*a[5]
                        m=math.sqrt(px*px+py*py+pz*pz)+1e-9
                        r=a[6]+t*a[7]
                        # Angular Fourier terms are evaluated without trig for the
                        # inner loop. Their phase travels with the transported frame.
                        if m<1.5*r+3*h and r>.010:
                            f=min(1.,(r-.01)/.036)
                            u=(px*(a[8]+t*a[11])+py*(a[9]+t*a[12])+pz*(a[10]+t*a[13]))/m
                            v=2*u*u-1; w=u*(2*v-1)
                            v5=2*w*v-u;v9=2*(2*w*w-1)*w-w
                            r*=1+f*(.027*v+.057*w-.035*v5+.024*v9)
                        sd=m-max(r,h*.995)
                        if sd<branch[i,j,l]:
                            branch[i,j,l]=sd
                            radii[i,j,l]=r
        for i in range(x0,x1+1):
            for j in range(y0,y1+1):
                for l in range(z0,z1+1):
                    b=branch[i,j,l]
                    if b>90:continue
                    r=radii[i,j,l];a0=d[i,j,l]
                    tau=max(.0001,min(r,oldr[i,j,l])*.76)
                    collar=max(0.,tau-abs(b-a0))
                    d[i,j,l]=min(b,a0)-.25*collar*collar/tau
                    if b<a0:
                        owners[i,j,l]=owner if owner<49 else 1
                        oldr[i,j,l]=r
                    branch[i,j,l]=99.
    for i in range(B+1):
        for j in range(B+1):
            # Root tips break the ground line very slightly.
            x=(i+base[0])*h;y=(j+base[1])*h
            floor=ground+h*(.35*math.sin(43*x+17*y)+.19*math.sin(65*y-15*x))
            for l in range(B+1):
                s=max(floor-(l+base[2])*h,d[i,j,l])
                if abs(s)<h*.005:s=h*.005 if s>=0. else -h*.005
                d[i,j,l]=s
    return d,owners

def surface(paths,h):
    ids,data,lo,hi,blocks=segments(paths,h)
    ground=paths[0][0,2]-.001
    vv=[];ff=[];oo=[]
    index=0
    for key,indices in blocks.items():
        b=np.array(key,dtype=np.int32)
        d,owner=block(b,np.array(indices,dtype=np.int32),ids,data,lo,hi,h,ground)
        if d.min()>0 or d.max()<0:continue
        v,f,n,_=marching_cubes(d,0.,gradient_direction='ascent')
        # Attribute at the closest interior sample. No duplicate seam caps.
        pick=np.clip(np.rint(v[f].mean(1)).astype(int),0,B)
        val=owner[tuple(pick.T)]
        if np.any(val==0):raise RuntimeError('Missing branch assignment')
        oo.append(val)
        vv.append(v.astype(float)+b);ff.append(f+index);index+=len(v)
    v=np.vstack(vv);f=np.vstack(ff)
    # Stitch only identical edge intersections on shared lattice boundaries.
    packed=np.rint(v*1024).astype(np.int64)+2**20
    assert packed.min()>=0 and packed.max()<2**21
    key=(packed[:,0]<<42)|(packed[:,1]<<21)|packed[:,2]
    _,first,inverse=np.unique(key,return_index=True,return_inverse=True)
    v=v[first]*h;f=inverse[f].astype(np.int32)
    return v,f,np.concatenate(oo)

def finish(v,f,owner,h):
    # Orient the shared surface, measure manifoldness and relax the grid imprint.
    def cross():
        return np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]])
    def volume():
        return (v[f[:,0]]*cross()).sum()/6.
    if volume()<0:f=f[:,::-1].copy()
    a=f.ravel();b=f[:,[1,2,0]].ravel()
    mat=csr_matrix((np.ones(len(a),np.float32),(a,b)),shape=(len(v),len(v)))
    if mat.max()>1 or (mat!=mat.T).nnz:
        raise ValueError('Wood skin has duplicate or open edges')
    count,component=connected_components(mat,directed=False)
    if count>1:
        use=component==np.argmax(np.bincount(component))
        keep=use[f[:,0]]
        v=v[use]
        f=(np.cumsum(use,dtype=np.int32)-1)[f[keep]];owner=owner[keep]
        mat=mat[use][:,use]
    valence=mat.sum(axis=1).A
    for w in (.45,.26):
        v+=w*(mat.dot(v)/valence-v)
    def normals():
        n=cross()
        N=np.stack([np.bincount(f.ravel(),np.repeat(col,3),minlength=len(v)) for col in n.T],axis=1)
        return N/np.maximum(1e-12,np.linalg.norm(N,axis=1,keepdims=True))
    # Keep the sub-voxel protective radius on the finest shoots. Pushing their
    # vertices independently along normals can otherwise fold short tip facets.
    n=normals()
    order=np.argsort(owner,kind='stable')
    f=f[order];owner=owner[order]
    assert np.array_equal(np.unique(owner),np.arange(1,49)), np.unique(owner)
    stats=dict(voxel_m=h,vertices=len(v),triangles=len(f),owners=len(np.unique(owner)),
               min_owner_faces=int(np.bincount(owner)[1:].min()),components=1,
               removed_islands=count-1,boundary_edges=0,nonmanifold_edges=0,
               volume_m3=round(float(volume()),6),extent_m=np.ptp(v,axis=0).round(6).tolist())
    return dict(verts=v.astype('f'),faces=f,normals=n.astype('f'),owner=owner.astype(np.int32)),stats

def build(structure,out,step=.0076):
    t=time.perf_counter()
    with np.load(structure) as source:
        paths=[source['axis%d'%i] for i in range(1,49)]+[source['root%d'%i] for i in range(7)]
    mesh,stats=finish(*surface(paths,step),step)
    out=Path(out)
    out.parent.mkdir(parents=True,exist_ok=True)
    np.savez(out,**mesh)
    stats['duration_s']=round(time.perf_counter()-t,3)
    out.with_suffix('.audit.json').write_text(json.dumps(stats,indent=2),encoding='utf8')
    print(out,stats,flush=True)

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--structure',type=Path,required=True)
    cli.add_argument('--out',type=Path,required=True)
    cli.add_argument('--step',type=float,default=.0076)
    args=cli.parse_args()
    build(args.structure,args.out,args.step)
