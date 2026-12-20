"""Render the front colour reference under each estimated key direction.

Run inside Blender in background mode with --factory-startup --disable-autoexec
--python-exit-code 1 --python relight_model.py -- --desktop <archive>
--root <staging> --source <source-code> --out <new-output> [--only tree ...].
The input .blend scenes are never saved. The rendered reference shows the
dominant light, while the drawing also uses the spatial photo field.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True


def render(a, name, web_image, device):
    started = time.perf_counter()
    archive = a.desktop/'results-v10'/name
    record = json.loads((a.root/'results-v10'/name/'sun.json').read_bytes())
    target = Vector(record['toward_sun_xyz'])
    if not .99 < target.length < 1.01:
        raise ValueError(f'{name}: expected a unit light vector')
    target.normalize()
    bpy.ops.wm.open_mainfile(filepath=str(archive/'tree.blend'), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    scene.camera = scene.objects['Camera.front']
    if scene.render.engine != 'CYCLES' or scene.camera.data.type != 'ORTHO':
        raise ValueError('Expected the original orthographic Cycles setup')
    sun, = [o for o in scene.objects if o.type=='LIGHT']
    if sun.data.type != 'SUN' or sun.parent or sun.constraints:
        raise ValueError('Expected a single unparented sun')
    # Blender SUN rays travel along local -Z. Its local +Z points at the sun.
    sun.rotation_mode='QUATERNION'
    sun.rotation_quaternion=target.to_track_quat('Z','Y')
    bpy.context.view_layer.update()
    key=(sun.matrix_world.to_3x3()@Vector((0,0,1))).normalized()
    if (key-target).length > 1e-5:
        raise ValueError(f'{name}: failed to align light')
    if a.cpu:
        scene.cycles.device='CPU'
    else:
        device(scene)
    scene.cycles.samples=a.samples
    cfg=scene.render
    cfg.use_compositing=False
    cfg.use_sequencer=False
    cfg.resolution_percentage=100
    cfg.use_stamp=False
    if (cfg.resolution_x,cfg.resolution_y)!=(1200,1320):
        raise ValueError('Unexpected reference resolution')
    fmt=cfg.image_settings
    fmt.media_type='IMAGE'
    fmt.file_format='PNG'
    fmt.color_mode='RGBA'
    fmt.color_depth='8'
    folder=a.out/name
    folder.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=folder) as tmp:
        image=Path(tmp)/'colour.png'
        cfg.filepath=str(image)
        bpy.ops.render.render()
        bpy.data.images['Render Result'].save_render(str(image),scene=scene)
        data=web_image(image.read_bytes())
        if data[16:24]!=b'\x00\x00\x04\xb0\x00\x00\x05\x28' or len(data)<30000:
            raise ValueError('Empty or incorrectly sized model image')
        (folder/'front.png').write_bytes(data)
    print('Rendered',name,scene.cycles.device,tuple(round(v,4) for v in key),
          len(data),'bytes',round(time.perf_counter()-started,2),'seconds',flush=True)


def main():
    if not bpy.app.background:
        raise RuntimeError('Use background mode')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--desktop',required=True,type=Path)
    parser.add_argument('--root',required=True,type=Path)
    parser.add_argument('--source',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--only',nargs='+')
    parser.add_argument('--samples',type=int,default=32)
    parser.add_argument('--cpu',action='store_true')
    a=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    for attr in ['root','desktop','source','out']:
        setattr(a,attr,getattr(a,attr).resolve())
    if a.out.is_relative_to(a.desktop) or a.samples<1:
        parser.error('Use a new output folder and a positive sample count')
    sys.path.insert(0,str(a.source/'publish'))
    sys.path.insert(0,str(a.source/'pipeline'))
    from pack_gallery import web_image
    from scene import device
    rows=json.loads((a.desktop/'results-v12.5/manifest.json').read_bytes())['items']
    names=[r['id'] for r in rows]
    for name in a.only or names:
        if name not in names or not re.fullmatch('[a-zA-Z_0-9]+',name):
            parser.error('Unexpected tree name')
        render(a,name,web_image,device)


if __name__=='__main__':
    main()
