"""Audit a SketchTree V10 wood.npz or a folder of these models.
Tests topology, signed orientation and proper triangle crossings in 3D.
Grid buckets accelerate the exact geometry tests, not the sampling resolution.
Coplanar touching is not a proper crossing. Twig and leaf meshes are separate.
"""
import argparse, hashlib, json, sys
from pathlib import Path
if __name__=='__main__' and not sys.flags.no_user_site and 'anaconda' in sys.executable.lower():
    import subprocess
    if subprocess.run([sys.executable,'-s','-c',
          'import importlib.util as m; assert all(m.find_spec(n) for n in ("numba","numpy","scipy"))']).returncode==0:
        sys.exit(subprocess.call([sys.executable,'-s',str(Path(__file__).resolve()),*sys.argv[1:]]))
import numpy as np
from numba import njit
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

@njit
def pierce(v,a,b,c,s,t):
    x=v[b,0]-v[a,0];y=v[b,1]-v[a,1];z=v[b,2]-v[a,2]
    u=v[c,0]-v[a,0];w=v[c,1]-v[a,1];r=v[c,2]-v[a,2]
    nx=y*r-z*w;ny=z*u-x*r;nz=x*w-y*u
    p=v[s,0]-v[a,0];q=v[s,1]-v[a,1];h=v[s,2]-v[a,2]
    f=nx*p+ny*q+nz*h
    k=v[t,0]-v[a,0];l=v[t,1]-v[a,1];m=v[t,2]-v[a,2]
    g=nx*k+ny*l+nz*m
    if f*g>=0:return False
    alpha=f/(f-g)
    i=p+(k-p)*alpha;j=q+(l-q)*alpha;o=h+(m-h)*alpha
    den=nx*nx+ny*ny+nz*nz
    i0=(j*r-o*w)*nx+(o*u-i*r)*ny+(i*w-j*u)*nz
    if i0<0 or i0>den:return False
    i1=(y*o-z*j)*nx+(z*i-x*o)*ny+(x*j-y*i)*nz
    return i1>=0 and i0+i1<=den

@njit(cache=True)
def find_intersections(v,f,scale):
    # Compact sorted list hashed by enclosing lattice cell.
    bins=np.empty(len(f)*30,dtype=np.int64)
    ids=np.empty(len(f)*30,dtype=np.int32)
    k=0
    mins=np.empty((len(f),3),dtype=np.float64)
    maxs=np.empty_like(mins)
    for i in range(len(f)):
        a,b,c=f[i]
        for dim in range(3):
            mins[i,dim]=min(v[a,dim],v[b,dim],v[c,dim])
            maxs[i,dim]=max(v[a,dim],v[b,dim],v[c,dim])
        for x in range(int(np.floor(mins[i,0]/scale)),int(np.floor(maxs[i,0]/scale))+1):
            for y in range(int(np.floor(mins[i,1]/scale)),int(np.floor(maxs[i,1]/scale))+1):
                for z in range(int(np.floor(mins[i,2]/scale)),int(np.floor(maxs[i,2]/scale))+1):
                    assert k<len(ids)
                    bins[k]=x*2**32+y*2**16+z
                    ids[k]=i;k+=1
    order=np.argsort(bins[:k])
    violations=set()
    for q in range(k):
        i=ids[order[q]]
        a,b,c=f[i]
        for p in range(q+1,k):
            if bins[order[q]]!=bins[order[p]]:break
            j=ids[order[p]]
            if mins[i,0]>maxs[j,0] or mins[j,0]>maxs[i,0] or mins[i,1]>maxs[j,1] or mins[j,1]>maxs[i,1] or mins[i,2]>maxs[j,2] or mins[j,2]>maxs[i,2]:continue
            d,e,g=f[j]
            x1=a==d or a==e or a==g
            x2=b==d or b==e or b==g
            x3=c==d or c==e or c==g
            if x1 or x2 or x3:
                # Faces sharing an edge meet there by construction. For a
                # single shared vertex test both opposing edges only.
                if int(x1)+int(x2)+int(x3)==1:
                    u,w=(b,c) if x1 else (c,a) if x2 else (a,b)
                    r,s=(e,g) if d==a or d==b or d==c else (g,d) if e==a or e==b or e==c else (d,e)
                    if pierce(v,d,e,g,u,w) or pierce(v,a,b,c,r,s):
                        violations.add((min(i,j),max(i,j)))
                continue
            if (pierce(v,a,b,c,d,e) or pierce(v,a,b,c,e,g) or pierce(v,a,b,c,g,d)
                or pierce(v,d,e,g,a,b) or pierce(v,d,e,g,b,c) or pierce(v,d,e,g,c,a)):
                violations.add((min(i,j),max(i,j)))
    return list(violations)


@njit(cache=True)
def bad_vertex_links(f,reverse,n):
    # Every halfedge has a unique reverse. Walk the incident face fan and
    # require a single cycle per vertex, rejecting pinched or bow-tie vertices.
    visits=np.zeros(f.size,np.bool_)
    rings=np.zeros(n,np.int32)
    for i in range(len(visits)):
        if visits[i]:
            continue
        rings[f[i//3,i%3]]+=1
        a=i
        while not visits[a]:
            visits[a]=True
            j=reverse[a]
            a=(j//3)*3+(j+1)%3
    return np.sum(rings!=1)

def check(path):
    path=Path(path)
    with np.load(path,allow_pickle=False) as data:
        v=data['verts'].astype(np.float64)
        f=np.ascontiguousarray(data['faces'],dtype=np.int32)
        own=data['owner']
        normals=data['normals']
    if (v.ndim!=2 or f.ndim!=2 or v.shape[1]!=3 or f.shape[1]!=3 or len(own)!=len(f)
            or normals.shape!=v.shape or not np.isfinite(v).all() or not np.isfinite(normals).all()
            or not len(f) or f.max()>=len(v) or f.min()<0):
        raise ValueError('Malformed geometry in '+str(path))
    area=np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]])
    volume=float(np.sum(v[f[:,0]]*area)/6.)
    degenerate=int((np.linalg.norm(area,axis=1)<1e-14).sum())
    a=f.ravel();b=f[:,[1,2,0]].ravel()
    mat=csr_matrix((np.ones(len(a),np.int32),(a,b)),shape=(len(v),len(v)))
    components=connected_components(mat,directed=False,return_labels=False)
    both=mat+mat.T
    boundary=int((both.data==1).sum()//2)
    nonmanifold=int((both.data>2).sum()//2)
    bad_winding=int((mat!=mat.T).nnz//2)
    pinch=None
    if boundary==nonmanifold==bad_winding==0:
        # Counting sort by vertex pair via CSR indices.
        pos=csr_matrix((np.arange(len(a),dtype=np.int32),(a,b)),shape=mat.shape)
        rev=pos.T.tocsr()
        twin=np.empty(len(a),np.int32)
        twin[pos.data]=rev.data
        pinch=int(bad_vertex_links(f,twin,len(v)))
    # At most 3 x 3 x 3 buckets per face, even with non-default voxel spacing.
    scale=max(.009,float(np.ptp(v[f],axis=1).max()*.501))
    pairs=find_intersections(v,f,scale)
    cross=sum(1 for i,j in pairs if own[i]!=own[j])
    labels=np.unique(own)
    ok=bool(np.array_equal(labels,np.arange(1,49)) and components==1 and volume>0
            and not pairs and degenerate==boundary==nonmanifold==bad_winding==pinch==0)
    return dict(name=path.parent.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                ok=ok,vertices=len(v),triangles=len(f),owners=len(labels),components=components,
                signed_volume_m3=round(volume,8),boundary_edges=boundary,nonmanifold_edges=nonmanifold,
                inconsistent_edges=bad_winding,nonmanifold_vertices=pinch,degenerate_faces=degenerate,
                crossings=len(pairs),between_owners=cross,within_owner=len(pairs)-cross,
                examples=sorted(pairs)[:10])

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--wood',type=Path,required=True,help='One wood.npz or a directory of models')
    cli.add_argument('--out',type=Path,help='Optional JSON audit path')
    args=cli.parse_args()
    files=sorted(args.wood.rglob('wood.npz')) if args.wood.is_dir() else [args.wood]
    if not files: cli.error('No wood.npz files found')
    models=[]
    for p in files:
        result=check(p)
        models.append(result)
        print(p,'OK' if result['ok'] else 'FAIL',result['crossings'],'proper crossings',flush=True)
    report=dict(ok=all(r['ok'] for r in models),models=len(models),
                triangles=sum(r['triangles'] for r in models),
                crossings=sum(r['crossings'] for r in models),
                between_owners=sum(r['between_owners'] for r in models),items=models)
    if args.out:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        args.out.write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in report.items() if k!='items'}),flush=True)
    if not report['ok']:sys.exit(1)

if __name__=='__main__':main()
