"""Recover the true petiole base, tip and shoot number from the paired twig meshes."""
import numpy as np
import bpy,sys
from pathlib import Path
target=Path(sys.argv[sys.argv.index('--')+1])
s=bpy.context.scene
stalks=[];ids=[]
for n in range(137):
    branch=s.objects[f'Twigs.{n:03d}']
    spray=s.objects[f'Spray.{n:03d}']
    def coordinates(obj):
        a=np.empty(len(obj.data.vertices)*3,'f')
        obj.data.vertices.foreach_get('co',a)
        mat=np.asarray(obj.matrix_world,'f')
        return a.reshape(-1,3)@mat[:3,:3].T+mat[:3,3]
    wood=coordinates(branch)
    leaf=coordinates(spray).reshape(-1,11,3)
    m=branch.data
    sizes=np.empty(len(m.polygons),'i')
    m.polygons.foreach_get('loop_total',sizes)
    j=0;face=0;index=0
    def tube(k,steps):
        global j,face
        pts=wood[j:j+k*(steps+1)].reshape(-1,k,3).mean(1)
        j+=k*(steps+1)
        face+=steps*k+2
        return pts
    tube(7,9)
    for i in range(1,36):
        if i<=32 and i%4==1:tube(5,6);continue
        q=face
        while sizes[q]!=3:q+=1
        shoot=tube(4,(q-face-5)//4)
        while face+3<len(sizes) and sizes[face+3]==3:
            stalk=tube(3,1)
            assert np.linalg.norm(stalk[1]-leaf[index,0])<1e-5
            assert np.linalg.norm(shoot-stalk[0],axis=1).min()<1e-5
            stalks.append(stalk);ids.append(i)
            index+=1
    assert j==len(wood) and index==len(leaf)
print('Attached leaves',len(ids))
np.savez_compressed(target,stalks=np.array(stalks),shoot=np.array(ids,'i'))
