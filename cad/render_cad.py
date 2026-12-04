#!/usr/bin/env python3
"""Blender CAD render builder for MiterLock 45/90.

The output is a CAD render only. It is not physical print evidence.
"""

import math
import os
import sys

import bpy
from mathutils import Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CAD_DIR = os.path.join(ROOT, "cad")
DOCS_DIR = os.path.join(ROOT, "docs")


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.cameras, bpy.data.lights):
        for datablock in list(datablocks):
            if datablock.users == 0:
                datablocks.remove(datablock)


def material(name, color, roughness=0.42, metallic=0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    return mat


def wood_material(name, light=False):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    noise = nodes.new("ShaderNodeTexNoise")
    ramp = nodes.new("ShaderNodeValToRGB")
    noise.inputs["Scale"].default_value = 4.2
    noise.inputs["Detail"].default_value = 3.0
    noise.inputs["Roughness"].default_value = 0.62
    if light:
        ramp.color_ramp.elements[0].color = (0.34, 0.16, 0.055, 1.0)
        ramp.color_ramp.elements[1].color = (0.82, 0.54, 0.24, 1.0)
    else:
        ramp.color_ramp.elements[0].color = (0.18, 0.065, 0.022, 1.0)
        ramp.color_ramp.elements[1].color = (0.54, 0.25, 0.075, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.58
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    return mat


def assign_material(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def import_stl(filename, mat, name):
    before = set(bpy.context.scene.objects)
    bpy.ops.wm.stl_import(filepath=os.path.join(CAD_DIR, filename))
    imported = [obj for obj in bpy.context.scene.objects if obj not in before]
    if len(imported) != 1:
        raise RuntimeError("expected one imported object for " + filename)
    obj = imported[0]
    obj.name = name
    assign_material(obj, mat)
    return obj


def cube(name, location, dimensions, mat, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    assign_material(obj, mat)
    if bevel > 0.0:
        modifier = obj.modifiers.new("small edge radius", "BEVEL")
        modifier.width = bevel
        modifier.segments = 2
    return obj


def look_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def add_camera(name, location, target, lens=55.0):
    data = bpy.data.cameras.new(name)
    camera = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(camera)
    camera.location = location
    data.type = "PERSP"
    data.lens = lens
    data.clip_start = 0.1
    data.clip_end = 2000.0
    look_at(camera, target)
    bpy.context.scene.camera = camera
    return camera


def area_light(name, location, target, energy, size, color):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.shape = "DISK"
    data.size = size
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    look_at(obj, target)
    return obj


def configure_scene():
    scene = bpy.context.scene
    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    except TypeError:
        scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1000
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = False
    scene.render.use_file_extension = True
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    scene.view_settings.exposure = 2.0
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.10, 0.14, 0.12, 1.0)
    background.inputs["Strength"].default_value = 0.8


def add_studio_lights(target):
    area_light("large warm key", (-40.0, -110.0, 310.0), target, 175000.0, 170.0, (1.0, 0.86, 0.68))
    area_light("cool side fill", (300.0, 20.0, 190.0), target, 125000.0, 145.0, (0.58, 0.76, 1.0))
    area_light("rear rim", (40.0, 270.0, 230.0), target, 145000.0, 125.0, (0.72, 1.0, 0.88))


def rotate_offset(point, rotation_z, scale):
    c = math.cos(rotation_z)
    s = math.sin(rotation_z)
    x, y, z = point
    return Vector((scale * (c * x - s * y), scale * (s * x + c * y), scale * z))


def place_print_copy(obj, print_offset, target, rotation_z):
    uniform_scale = float(obj.scale.x)
    compensation = rotate_offset(print_offset, rotation_z, uniform_scale)
    obj.rotation_euler[2] = rotation_z
    obj.location = Vector(target) - compensation


def split_imported_wedges(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="LOOSE")
    bpy.ops.object.mode_set(mode="OBJECT")
    parts = list(bpy.context.selected_objects)
    if len(parts) != 2:
        raise RuntimeError("expected two loose wedge copies, got " + str(len(parts)))
    parts.sort(key=lambda item: min(vertex.co.x for vertex in item.data.vertices))
    return parts


def build_hero():
    clear_scene()
    configure_scene()
    body_mat = material("body recycled teal polymer", (0.025, 0.48, 0.39), 0.34)
    wedge_mat = material("wedge amber polymer", (0.95, 0.43, 0.045), 0.32)
    stock_mat = wood_material("light maple stock", True)
    bench_mat = wood_material("dark walnut bench", False)
    shadow_mat = material("matte graphite floor", (0.12, 0.16, 0.14), 0.78)

    cube("matte studio floor", (88.0, 85.0, -1.0), (430.0, 430.0, 2.0), shadow_mat, 0.0)
    cube("flat CAD workbench", (90.0, 86.0, -4.0), (250.0, 250.0, 6.0), bench_mat, 0.7)

    import_stl("miterlock_square_body.stl", body_mat, "MiterLock connected square body")
    wedge_pack = import_stl("miterlock_wedge_x2.stl", wedge_mat, "MiterLock two wedge print copies")
    first, second = split_imported_wedges(wedge_pack)
    first.name = "horizontal wedge in dovetail track"
    second.name = "vertical wedge in dovetail track"
    print_offset = (0.0, 18.0, 0.0)
    place_print_copy(first, print_offset, (70.0, 50.0, 0.0), 0.0)
    place_print_copy(second, print_offset, (22.0, 70.0, 0.0), math.pi / 2.0)

    cube("horizontal maple workpiece", (106.0, 29.0, 17.0), (108.0, 18.0, 34.0), stock_mat, 0.65)
    cube("vertical maple workpiece", (43.0, 90.0, 17.0), (18.0, 108.0, 34.0), stock_mat, 0.65)

    target = (87.0, 87.0, 10.0)
    add_camera("hero camera", (286.0, -252.0, 315.0), target, 62.0)
    add_studio_lights(target)
    bpy.context.scene.render.filepath = os.path.join(DOCS_DIR, "render_hero_cad.png")
    bpy.ops.render.render(write_still=True)


def main():
    os.makedirs(DOCS_DIR, exist_ok=True)
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    mode = (argv[0] if argv else "hero").lstrip("-")
    if mode != "hero":
        raise RuntimeError("unknown render mode " + mode)
    build_hero()


if __name__ == "__main__":
    main()
