"""Independent verification of the exported GLB and camera EXRs."""
from pathlib import Path
import sys,json,struct
import numpy as np
import OpenEXR

def verify(dest,src,*,write_report=True):
    print(dest.name,flush=True)
    source=np.load(src/'passes/front-camera.npz')
    cam=np.load(dest/'passes/front-camera.npz')
    assert all(np.array_equal(source[k],cam[k]) for k in source.files)
    for passname in ('wood','front'):
        f=OpenEXR.File(str(dest/'passes'/(passname+'.exr')),separate_channels=True)
        data={k.split('.',1)[1]:v.pixels for p in f.parts for k,v in p.channels.items()}
        owner=data['Object Index.X']
        valid=owner>0
        u=np.unique(owner).astype('i')
        y,x=np.where(valid)
        print(passname,owner.shape,len(u)-1,'owners',x.min(),x.max(),y.min(),y.max(),float(data["Depth.Z"][valid].min()),float(data["Depth.Z"][valid].max()))
        assert min(x.min(),y.min(),owner.shape[1]-x.max(),owner.shape[0]-y.max())>5
        if passname=='wood':
            assert len(u)>1 and u[0]==0 and u[-1]<=48
        else:
            assert np.all(np.isin(np.arange(500,637),u))
        assert all(np.isfinite(data[k][valid]).all() for k in ('Depth.Z','Normal.X','Normal.Y','Normal.Z'))
        del f,data
    raw=(dest/'tree.glb').read_bytes()
    base=struct.unpack_from('<I',raw,12)[0]
    header=json.loads(raw[20:20+base])
    def array(index):
        a=header['accessors'][index]
        v=header['bufferViews'][a['bufferView']]
        t={5126:'f',5123:'H',5125:'I'}[a['componentType']]
        start=28+base+v.get('byteOffset',0)+a.get('byteOffset',0)
        w=3 if a['type']=='VEC3' else 1
        size=np.dtype(t).itemsize
        return np.ndarray((a['count'],w),t,buffer=raw,offset=start,strides=(v.get('byteStride',w*size),size))
    vs=[];ns=[];fs=[]
    offset=0; nwood=0
    for node in header['nodes']:
        if 'mesh' not in node or not node['name'].startswith(('Scaffold.','Root flare')):continue
        nwood+=1
        for sub in header['meshes'][node['mesh']]['primitives']:
            v=array(sub['attributes']['POSITION'])
            n=array(sub['attributes']['NORMAL'])
            f=array(sub['indices']).astype('i').reshape(-1,3)
            vs.append(v);ns.append(n);fs.append(f+offset)
            offset+=len(v)
    assert nwood==48
    v=np.concatenate(vs)
    n=np.concatenate(ns)
    f=np.concatenate(fs)
    v0,idx,inverse=np.unique(v,axis=0,return_index=True,return_inverse=True)
    err=np.abs(n[idx[inverse]]-n).max()
    assert err==0
    f0=inverse[f]
    edges=np.concatenate([f0[:,[0,1]],f0[:,[1,2]],f0[:,[2,0]]]).astype('int64')
    forward=edges[:,0]*len(v0)+edges[:,1]
    reversed_=edges[:,1]*len(v0)+edges[:,0]
    assert len(np.unique(forward))==len(forward)
    assert np.array_equal(np.sort(forward),np.sort(reversed_))
    report=dict(wood_vertices=len(v0),wood_faces=len(f0),seam_copies=len(v)-len(v0),
                max_seam_normal_error=float(err),boundary_edges=0,wood_parts=nwood,matched_camera=True,
                glb_sha256=__import__('hashlib').sha256(raw).hexdigest())
    if write_report:
        (dest/'passes'/'glb-check.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    return report

if __name__=='__main__':
    root=Path(sys.argv[1]).resolve()
    for d in sorted((root/'results-v10').glob('*/tree.glb')):
        verify(d.parent,root/'results-v9'/d.parent.name,write_report='--no-write' not in sys.argv[2:])
