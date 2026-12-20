"""Run inside Blender with the archived sunlit, fully meshed SketchTree source."""
import bpy, sys, json, math, runpy
import numpy as np
from mathutils import Vector
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
sys.dont_write_bytecode=True
import grow,guides
dest=Path(sys.argv[sys.argv.index('--')+1]).resolve()
spec=json.loads((dest/'spec.json').read_text())
s=bpy.context.scene
s.name='SketchTree | '+spec['photo']
s.camera=s.objects['Camera.front']
s.render.filepath='//passes/front.png'
bpy.context.view_layer.update()
meshes={o.pass_index:o for o in s.objects if o.type=='MESH'}
assert len(meshes)==322
assert all(np.allclose(o.matrix_world,np.eye(4)) for o in meshes.values())
for i,q in enumerate(spec['axes']):
    g=grow.Geometry()
    g.tube(grow.cat(q,6),28 if i==0 else 12 if i<=16 else 9,.074 if i==0 else .054)
    if i==0:
        base=Vector(q[0][:3])
        up=Vector(q[1][:3])-base
        a=max(.058,min(.25,q[0][3]))
        for j in range(7):
            side=grow.radial(j*math.tau/7+.11*math.sin(j))
            g.tube(grow.cat([(*(base+up*.79+side*.32*a),a*.14),
                             (*(base+up*.42+side*.57*a),a*.2),
                             (*(base+up*.13+side*.84*a),a*.23),
                             (*(base+up*.04+side*1.22*a),a*.105),
                             (*(base+side*(1.56+.2*math.cos(j))*a),a*.024)],4),10,.09)
        g.verts=[(x,y,max(z,base.z)) for x,y,z in g.verts]
    m=meshes[i+1].data
    m.clear_geometry()
    m.from_pydata(g.verts,[],g.faces)
    m.polygons.foreach_set('use_smooth',np.ones(len(g.faces),dtype=bool))
    m.update()
for i,group in enumerate(spec['groups']):
    twig=meshes[64+i]
    spray=meshes[500+i]
    w,v=guides.world(twig),guides.world(spray)
    origin=w[:7].mean(axis=0)
    delta=v.mean(axis=0)-origin
    p=np.array(group['base'])
    target=np.array(group['center'])-p
    size=group['size']
    goal=target.copy()
    goal[2]=np.clip(goal[2],-.1*size,.35*size)
    a=math.atan2(goal[1],goal[0])-math.atan2(delta[1],delta[0])
    zrot=np.array([[math.cos(a),-math.sin(a),0],[math.sin(a),math.cos(a),0],[0,0,1]])
    R=np.array(Vector(zrot@delta).rotation_difference(Vector(goal)).to_matrix())@zrot
    scale=np.clip(np.linalg.norm(target)/np.linalg.norm(delta),.85*size,1.15*size)
    # Move stem, wing, shoots, petioles and blades together. Preserve all junctions.
    parts=[(v-origin)@R.T,(w-origin)@R.T]
    cloud=np.concatenate(parts)
    for axis,lo,hi in ((0,-2.83,2.83),(2,-.12,6.12)):
        scale=min(scale,(hi-p[axis])/max(1e-5,cloud[:,axis].max()),(p[axis]-lo)/max(1e-5,-cloud[:,axis].min()))
    assert scale>.05, (i,p,scale)
    for obj,part in zip([spray,twig],parts):
        obj.data.vertices.foreach_set('co',np.ascontiguousarray(p+part*scale,dtype='f').ravel())
        obj.data.update()
work=dest/'passes'
work.mkdir(exist_ok=True)
sun=next(o for o in s.objects if o.type=='LIGHT')
source=sun.rotation_euler.to_matrix()@Vector((0,0,1))
metadata=dict(renderer=s.render.engine,blender=bpy.app.version_string,light_count=1,type=sun.data.type,
   sun_energy=sun.data.energy,angle_deg=math.degrees(sun.data.angle),world_strength=s.world.node_tree.nodes['Background'].inputs['Strength'].default_value,
   toward_sun_xyz=list(source),elevation_deg=math.degrees(math.asin(source.z)),samples=s.cycles.samples,meshes=len(meshes))
assert metadata['samples']==32 and sun.data.type=='SUN'
(work/'sun.json').write_text(json.dumps(metadata,indent=2))
note=bpy.data.texts.get('Read me') or bpy.data.texts.new('Read me')
note.clear()
note.write(s.name+'\nHand-marked branches with inferred depth. Foliage geometry adapted from the original V9 scene. Front Cycles passes guide SVG strokes.')
bpy.context.view_layer.update()
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(dest/'tree.blend'),compress=True)
guides.collect(s,work)
guides.export_camera(s.camera,work/'front-camera.npz')
sys.argv=['petioles.py','--',str(work/'stalks.npz')]
runpy.run_path(str(here/'petioles.py'))
pref=bpy.context.preferences.addons['cycles'].preferences
s.cycles.device='CPU'
for backend in ('OPTIX','CUDA'):
    try:
        pref.compute_device_type=backend
        pref.get_devices()
        if any(d.type==backend for d in pref.devices):
            for d in pref.devices:d.use=d.type==backend
            s.cycles.device='GPU'
            print('Using',backend,flush=True)
            break
    except Exception:pass
a=s.render.image_settings
a.media_type='MULTI_LAYER_IMAGE';a.color_depth='32';a.exr_codec='ZIP'
bpy.ops.render.render()
im=bpy.data.images['Render Result']
im.save_render(str(work/'front.exr'),scene=s)
a.media_type='IMAGE';a.file_format='PNG';a.color_mode='RGBA';a.color_depth='8'
im.save_render(str(work/'front.png'),scene=s)
m=next(m for m in bpy.data.materials if m.pass_index==1)
shader=m.node_tree.nodes.get('Principled BSDF')
for socket in ('Base Color','Normal'):
    for link in list(shader.inputs[socket].links):m.node_tree.links.remove(link)
shader.inputs['Base Color'].default_value=(.124,.082,.066,1)
bpy.ops.export_scene.gltf(filepath=str(dest/'tree.glb'),export_format='GLB',export_materials='EXPORT',export_animations=False,export_cameras=False,export_lights=False,export_yup=True,export_extras=False)
print('Completed',dest.name,flush=True)
