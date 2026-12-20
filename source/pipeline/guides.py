"""Read mesh data after re-opening the actual .blend. Units are metres, Z up.
Retain plank centre lines only as auxiliary guides. Visibility always comes from Cycles.
"""
import bpy, numpy as np, json
def world(ob):
    pts=np.empty(len(ob.data.vertices)*3,dtype='f')
    ob.data.vertices.foreach_get("co",pts)
    mat=np.array(ob.matrix_world,'f')
    return np.ascontiguousarray(pts.reshape(-1,3)@mat[:3,:3].T+mat[:3,3])
def collect(scene,target):
    tracks={}
    twigs=[];leaves=[];leaf_ids=[]
    joins=[];axis_knots=[];petioles=[];child_pivots=[]
    stats={}
    def tube(arr,count,name):
        points=arr.reshape(-1,count,3)
        center=points.mean(1)
        radius=np.linalg.norm(points-center[:,None,:],axis=2).mean(1)
        axis_knots.extend(center)
        tracks[name]=np.column_stack((center,radius))
    for ob in sorted(scene.objects,key=lambda o:o.pass_index):
        if ob.type!='MESH':continue
        pts=world(ob)
        i=ob.pass_index
        if i==1:
            n=len(pts)-7*170
            tube(pts[:n],28,'axis1')
            for j in range(7):tube(pts[n+170*j:n+170*(j+1)],10,'root'+str(j))
        elif i<=48:
            tube(pts,12 if i<=17 else 9,'axis'+str(i))
            child_pivots.append(tracks['axis'+str(i)][0,:3])
        elif 64<=i<500:
            # Each fine branch consists of capped tubes. The first cap follows its quads.
            # Isolate all components from the face topology to recover each ring centre.
            me=ob.data
            sizes=np.empty(len(me.polygons),'i');me.polygons.foreach_get('loop_total',sizes)
            # A petiole has 3 quads and two triangles. A shoot with four-sided rings
            # also has quad caps, so we use the ordered face stream created by grow.py.
            cursor=0;face=0
            def take(n,steps,pet=False):
                nonlocal cursor,face
                arr=pts[cursor:cursor+n*(steps+1)].reshape(-1,n,3)
                mid=arr.mean(1)
                if pet:petioles.append(mid[-1])
                else:twigs.append(np.column_stack((mid,np.full(len(mid),i,'f'))))
                cursor+=n*(steps+1)
                face+=n*steps+2
                return mid
            stem=take(7,9)
            child_pivots.append(stem[0])
            def leafy(start):
                # The next triangular cap closes the first petiole, after the shoot.
                first=face
                while sizes[first]!=3:first+=1
                steps=(first-face-5)//4
                top=take(4,steps)
                joins.append(np.linalg.norm(start-top[0]))
                while face+3<len(sizes) and sizes[face+3]==3:
                    pet=take(3,1,True)
                    joins.append(float(np.linalg.norm(top-pet[0],axis=1).min()))
            for k in range(1,9):
                wing=take(5,6)
                joins.append(np.linalg.norm(stem[k]-wing[0]))
                for n in (2,4,6):leafy(wing[n])
            for k in (6,8,9):leafy(stem[k])
            assert cursor==len(pts)
        elif i>=500:
            v=pts.reshape(-1,11,3)
            leaves.append(v);leaf_ids.extend([i]*len(v))
    blade=np.concatenate(leaves,0)
    delta=np.linalg.norm(blade[:,0]-np.array(petioles),axis=1)
    offsets=[np.linalg.norm(np.asarray(axis_knots)-p,axis=1) for p in child_pivots]
    # Exclude the point itself when measuring each scaffold's contact.
    gaps=[np.partition(q,1)[1] for q in offsets[:47]]+[min(q) for q in offsets[47:]]
    stats={'leader_and_crown_base_max_gap_mm':float(max(gaps)*1000),
           'bough_twigs_petiole_joint_max_gap_mm':float(max(joins)*1000),
           'petiole_leaf_max_gap_mm':float(delta.max()*1000),
           'meshed_leaves':len(blade),'tested_branch_joins':len(joins)+len(gaps)}
    print('Joins',stats,flush=True)
    (target/'audit.json').write_text(json.dumps(stats,indent=2))
    tracks['twigs']=np.vstack(twigs)
    tracks['cut']=np.cumsum([0]+[len(w) for w in twigs])
    tracks['blades']=blade
    tracks['ids']=np.array(leaf_ids,'i')
    np.savez_compressed(target/'structure.npz',**tracks)
def export_camera(cam,output):
    bpy.context.view_layer.update()
    np.savez(output,inv=np.array(cam.matrix_world.inverted()),span=cam.data.ortho_scale)
