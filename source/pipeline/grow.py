"""Connected, world-space tree generator in metres. No camera or photo planes."""
import bpy, math, random, json
from mathutils import Vector as V
from math import sin,cos,pi,sqrt,atan2
from collections import Counter
import numpy as np
U=V((0,0,1))
def radial(a,z=0):return V((cos(a),sin(a),z))
def unit(d):
    return d.normalized() if d.length>.0000001 else U
def cat(ctrl,div):
    v=list(map(lambda x:V(x[:3]),ctrl)); p=[v[0]]+v+[v[-1]]
    seq=[]
    for i in range(len(v)-1):
        a,b,c,d=p[i:i+4]
        for k in range(div):
            t=k/div
            q=b+((c-a)*t+(2*a-5*b+4*c-d)*t**2+(-a+3*b-3*c+d)*t**3)*.5
            seq.append((q,(1-t)*ctrl[i][3]+t*ctrl[i+1][3]))
    return seq+[(v[-1],ctrl[-1][3])]
def coll(parent,name):
    c=bpy.data.collections.new(name);parent.children.link(c);return c

class Geometry:
    def __init__(self):
        self.verts=[];self.faces=[];self.which=[]
    def emit(self,name,group,mats,index):
        if not self.verts:return
        mesh=bpy.data.meshes.new(name)
        mesh.from_pydata(self.verts,[],self.faces if not self.which else [x[::-1] for x in self.faces])
        for m in mats:mesh.materials.append(m)
        if self.which:
            mesh.polygons.foreach_set("material_index",np.array(self.which,dtype=np.int32))
        mesh.polygons.foreach_set("use_smooth",np.ones(len(self.faces),dtype=bool))
        mesh.update()
        obj=bpy.data.objects.new(name,mesh);group.objects.link(obj)
        obj.pass_index=index
        return obj
    def tube(self,points,count,rough=0.):
        start=len(self.verts)
        base=(points[1][0]-points[0][0]).orthogonal().normalized()
        for k,(p,r) in enumerate(points):
            a=unit(points[min(k+1,len(points)-1)][0]-points[max(k-1,0)][0])
            base=unit(base-a*base.dot(a));tangent=a.cross(base)
            n=len(self.verts)
            for j in range(count):
                ang=2*pi*j/count
                radius=r*(1+rough*(.44*sin(3*ang+p.z*1.67)+.25*sin(5*ang-k*.091)+.31*cos(9*ang+p.z*.87)))
                self.verts.append(tuple(p+radius*(base*cos(ang)+tangent*sin(ang))))
                if k:
                    t=n+j;u=n+(j+1)%count
                    self.faces.append((t-count,u-count,u,t))
        self.faces.extend([tuple(range(start+count-1,start-1,-1)),tuple(range(n,n+count))])
