"""Install the continuous woody surface and bake SketchTree 10 passes in Blender.

Run with Blender 5.2 in background, opening a matching V9 tree.blend first.
The argument after -- is the new sample directory containing wood.npz.
"""
import json
import math
from pathlib import Path
import struct
import sys

import bpy
from mathutils import Vector
import numpy as np


def load_wood(filename):
    with np.load(filename, allow_pickle=False) as data:
        vertices = np.ascontiguousarray(data["verts"], dtype=np.float32)
        faces = np.ascontiguousarray(data["faces"], dtype=np.int32)
        owner = data["owner"].astype(np.int32).reshape(-1)
        normals = data["normals"].astype(np.float32) if "normals" in data else None
    assert vertices.shape[1:] == (3,) and np.isfinite(vertices).all()
    assert faces.shape == (len(owner), 3) and 0 <= faces.min() <= faces.max() < len(vertices)
    assert np.array_equal(np.unique(owner), np.arange(1, 49)), "Missing wood owners"
    if normals is None:
        # Derive area-weighted normals before partitioning the unified surface.
        v0, v1, v2 = vertices[faces.T]
        weighted = np.cross(v1-v0, v2-v0)
        normals = np.zeros_like(vertices)
        for index in faces.T:
            np.add.at(normals, index, weighted)
    assert normals.shape == vertices.shape and np.isfinite(normals).all()
    magnitude = np.linalg.norm(normals, axis=1, keepdims=True)
    assert np.all(magnitude > 1.e-14), "Undefined surface normals"
    normals /= magnitude
    return vertices, faces, owner, normals


def install_wood(objects, vertices, faces, owner, normals):
    # Keep each original object ID for the Cycles index pass and replay picking.
    # Adjacent objects meet edge to edge. Never add caps at the owner boundary.
    counts = np.bincount(owner, minlength=49)
    offsets = counts.cumsum()
    sorted_faces = faces[np.argsort(owner, kind="stable")]
    split = {}
    for i in range(1, 49):
        obj = objects[i]
        assert np.allclose(obj.matrix_world, np.eye(4), atol=1.e-7)
        assert len(obj.data.materials) == 1 and obj.data.materials[0].pass_index == 1
        subset = sorted_faces[offsets[i-1]:offsets[i]]
        index, local = np.unique(subset.reshape(-1), return_inverse=True)
        split[obj.name] = index
        mesh = obj.data
        mesh.clear_geometry()
        mesh.vertices.add(len(index))
        mesh.vertices.foreach_set("co", vertices[index].ravel())
        mesh.loops.add(local.size)
        mesh.loops.foreach_set("vertex_index", local.astype("i"))
        mesh.polygons.add(len(subset))
        mesh.polygons.foreach_set("loop_start", np.arange(0, local.size, 3, dtype="i"))
        mesh.polygons.foreach_set("use_smooth", np.ones(len(subset), bool))
        mesh.update(calc_edges=True)
        mesh.normals_split_custom_set_from_vertices(normals[index])
        mesh.update()
        assert len(mesh.polygons) == len(subset)
    return split


def lighting(scene, meshes):
    lights = [o for o in scene.objects if o.type == "LIGHT"]
    assert len(lights) == 1 and lights[0].data.type == "SUN"
    sun = lights[0]
    towards = sun.rotation_euler.to_matrix() @ Vector((0, 0, 1))
    bg = scene.world.node_tree.nodes["Background"]
    return dict(renderer=scene.render.engine, blender=bpy.app.version_string,
                light_count=len(lights), type=sun.data.type, sun_energy=sun.data.energy,
                angle_deg=math.degrees(sun.data.angle), world_strength=bg.inputs["Strength"].default_value,
                toward_sun_xyz=list(towards), elevation_deg=math.degrees(math.asin(towards.z)),
                samples=scene.cycles.samples, meshes=len(meshes))


def device(scene):
    pref = bpy.context.preferences.addons["cycles"].preferences
    scene.cycles.device = "CPU"
    for backend in ("OPTIX", "CUDA"):
        try:
            pref.compute_device_type = backend
            pref.get_devices()
        except (TypeError, RuntimeError):
            continue
        if any(d.type == backend for d in pref.devices):
            for d in pref.devices:
                d.use = d.type == backend
            scene.cycles.device = "GPU"
            print("Cycles", backend, flush=True)
            return


def render(scene, folder, name):
    fmt = scene.render.image_settings
    fmt.media_type = "MULTI_LAYER_IMAGE"
    fmt.color_depth = "32"
    fmt.exr_codec = "ZIP"
    bpy.ops.render.render()
    image = bpy.data.images["Render Result"]
    image.save_render(str(folder/(name+".exr")), scene=scene)
    fmt.media_type = "IMAGE"
    fmt.file_format = "PNG"
    fmt.color_mode = "RGBA"
    fmt.color_depth = "8"
    image.save_render(str(folder/(name+".png")), scene=scene)


def bake(scene, meshes, folder):
    device(scene)
    # The second render isolates the continuous bark before any foliage erasures.
    hidden = [(obj, obj.hide_render) for k, obj in meshes.items() if k > 48]
    try:
        for obj, _ in hidden:
            obj.hide_render = True
        scene.render.resolution_percentage = 200
        scene.cycles.samples = 2
        render(scene, folder, "wood")
    finally:
        scene.render.resolution_percentage = 100
        scene.cycles.samples = 32
        for obj, was_hidden in hidden:
            obj.hide_render = was_hidden
        bpy.context.view_layer.update()
    render(scene, folder, "front")


def export_scene(dest):
    # Simplify the bark material only in the exchange file, after saving the
    # .blend and both sets of guide renders with the procedural shader intact.
    material = next(m for m in bpy.data.materials if m.pass_index == 1)
    nt = material.node_tree
    shader = nt.nodes["Principled BSDF"]
    for socket in ("Base Color", "Normal"):
        for link in list(shader.inputs[socket].links):
            nt.links.remove(link)
    shader.inputs["Base Color"].default_value = (.124, .082, .066, 1)
    bpy.ops.export_scene.gltf(filepath=str(dest), export_format="GLB",
                              export_materials="EXPORT", export_normals=True,
                              export_animations=False, export_cameras=False,
                              export_lights=False, export_yup=True, export_extras=False)


def unify_glb_normals(path, split, vertices, normals, expected_faces):
    # Blender encodes custom split normals in each object's local tangent frame.
    # Copy the original float normals into GLB to remove quantization differences
    # between matching vertices on opposite sides of an object boundary.
    raw = bytearray(path.read_bytes())
    length = struct.unpack_from("<I", raw, 12)[0]
    header = json.loads(raw[20:20+length])
    binary = 28+length

    def array(accessor):
        spec = header["accessors"][accessor]
        view = header["bufferViews"][spec["bufferView"]]
        assert spec["componentType"] == 5126 and spec["type"] == "VEC3"
        start = binary + view.get("byteOffset", 0) + spec.get("byteOffset", 0)
        return np.ndarray((spec["count"], 3), "f", buffer=raw, offset=start,
                          strides=(view.get("byteStride", 12), 4))

    nodes = {node["name"]: node for node in header["nodes"] if "mesh" in node}
    assert len(nodes) == 322, "GLB must retain all 322 replay objects"
    y_up = np.ascontiguousarray(vertices[:, [0, 2, 1]])
    y_up[:, 2] *= -1
    new_normals = np.ascontiguousarray(normals[:, [0, 2, 1]])
    new_normals[:, 2] *= -1
    before = 0.0
    faces = 0
    for name, indices in split.items():
        node = nodes[name]
        assert not any(k in node for k in ("rotation", "translation", "scale", "matrix"))
        local = y_up[indices]
        for prim in header["meshes"][node["mesh"]]["primitives"]:
            pos = array(prim["attributes"]["POSITION"])
            direction = array(prim["attributes"]["NORMAL"])
            faces += header["accessors"][prim["indices"]]["count"] // 3
            # GLB exporters can duplicate vertices and reorder them by first use.
            if np.array_equal(pos, local):
                ids = indices
            else:
                keys = local.view("V12").ravel()
                order = np.argsort(keys)
                hits = np.searchsorted(keys, np.ascontiguousarray(pos).view("V12").ravel(), sorter=order)
                ids = indices[order[hits]]
                assert np.array_equal(pos, y_up[ids]), "Bark coordinates changed during export"
            exact = new_normals[ids]
            before = max(before, float(np.max(np.abs(direction-exact))))
            direction[:] = exact
    assert faces == expected_faces
    path.write_bytes(raw)
    return dict(meshes=len(nodes), wood_faces=faces, wood_vertices=len(vertices),
                shared_copies=sum(len(group) for group in split.values())-len(vertices),
                max_normal_adjustment=before, max_export_position_error=0,
                min_wood_z=float(vertices[:,2].min()), max_wood_z=float(vertices[:,2].max()))


def main():
    dest = Path(sys.argv[sys.argv.index("--")+1]).resolve()
    assert Path(bpy.data.filepath).resolve() != dest / "tree.blend", "Keep the source blend separate"
    passes = dest / "passes"
    passes.mkdir(exist_ok=True, parents=True)
    scene = bpy.context.scene
    scene.name = "SketchTree 10 | " + dest.name
    scene.camera = scene.objects["Camera.front"]
    meshes = {obj.pass_index: obj for obj in scene.objects if obj.type == "MESH"}
    assert set(meshes) == set(range(1,49)) | set(range(64,201)) | set(range(500,637))
    assert scene.render.engine == "CYCLES" and scene.cycles.samples == 32
    assert (scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage) == (1200, 1320, 100)
    scene.render.filepath = "//passes/front.png"
    bpy.context.view_layer.update()
    vertices, faces, owner, normals = load_wood(dest / "wood.npz")
    split = install_wood(meshes, vertices, faces, owner, normals)
    bpy.context.view_layer.update()
    np.savez(passes/"front-camera.npz", inv=np.array(scene.camera.matrix_world.inverted()),
             span=scene.camera.data.ortho_scale)
    (passes/"sun.json").write_text(json.dumps(lighting(scene, meshes), indent=2), encoding="utf8")
    note = bpy.data.texts.get("Read me") or bpy.data.texts.new("Read me")
    note.clear()
    note.write(scene.name+"\nUnified bark surface. The 48 mesh partitions share boundary positions "
               "and normals for branch picking. V9 foliage and front camera retained. Depth inferred from one view.")
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.preferences.filepaths.file_preview_type = "NONE"
    bpy.ops.wm.save_as_mainfile(filepath=str(dest/"tree.blend"), compress=True)
    bake(scene, meshes, passes)
    export_scene(dest/"tree.glb")
    audit = unify_glb_normals(dest/"tree.glb", split, vertices, normals, len(faces))
    (passes/"wood-export.json").write_text(json.dumps(audit, indent=2), encoding="utf8")
    print("Completed", dest.name, audit, flush=True)


if __name__ == "__main__":
    main()
