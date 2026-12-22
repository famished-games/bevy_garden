"""What the game expects of the files of the plants: the names, the sizes, the number of
triangles. Models are checked before they are written; a file with a mistake is not written.
"""
import math
import re
from contextlib import contextmanager
from pathlib import Path

import bpy
from mathutils import Vector

import look

CROPS = ("carrot", "tomato", "pumpkin", "sunflower")
STAGES = ("sprout", "young", "grown", "ripe")
# Different plants, at each stage.
VARIANTS = 3
# The top of the plant, in metres, within 20 %: they are the same in the game.
HEIGHTS = {"carrot": (0.10, 0.20, 0.34, 0.42), "tomato": (0.12, 0.40, 0.85, 1.15),
           "pumpkin": (0.12, 0.25, 0.40, 0.58), "sunflower": (0.15, 0.50, 1.20, 1.95)}
# In triangles.
BUDGETS = {"sprout": 80, "young": 400, "grown": 1000, "ripe": 1800, "produce": 500}

NAME = re.compile(rf"({'|'.join(CROPS)})_(?:({'|'.join(STAGES)})_[0-{VARIANTS - 1}]|produce)")


def names(crop):
    """All the objects of the file of a crop."""
    return [f"{crop}_{stage}_{variant}" for stage in STAGES for variant in range(VARIANTS)] + [f"{crop}_produce"]


def height(crop, stage):
    return HEIGHTS[crop][STAGES.index(stage)]


# ---- What is wrong, in plain words.

def check(name, mesh):
    match = NAME.fullmatch(name)
    if not match:
        return [f"its name should be <crop>_<{'|'.join(STAGES)}>_<0-{VARIANTS - 1}>, or <crop>_produce"]
    if not mesh.polygons:
        return ["it is empty"]
    points = [v.co for v in mesh.vertices]
    if not all(math.isfinite(v) for p in points for v in p):
        return ["some of its points are not numbers"]
    crop, stage = match.groups()
    return _size(crop, stage, mesh, points) + _faces(mesh) + _paint(mesh)


def _size(crop, stage, mesh, points):
    wrong = []
    count, budget = triangles(mesh), BUDGETS[stage or "produce"]
    if count > budget:
        wrong.append(f"{count} triangles, and {budget} at most are allowed")
    low, high = bounds(points)
    if not stage:
        off = (low + high) / 2
        if off.length > 0.15 * (high - low).length:
            wrong.append("it is not centred on its origin, but on (%.3f, %.3f, %.3f)" % tuple(off))
        return wrong
    asked = height(crop, stage)
    if not 0.8 <= high.z / asked <= 1.2:
        wrong.append(f"its top is at {high.z:.2f} m, and should be at {asked:.2f}, within 20 %")
    if low.z > 0.0:
        wrong.append(f"it floats {low.z * 1000:.0f} mm above the ground: a stem goes down to -0.06")
    elif min(math.hypot(p.x, p.y) for p in points if p.z < low.z + 0.05) > 0.12:
        wrong.append("its root is not at its origin")
    return wrong


def _faces(mesh):
    wrong = []
    lost = len(mesh.vertices) - len({v for p in mesh.polygons for v in p.vertices})
    if lost:
        wrong.append(f"{lost} points belong to no face")
    flat = sum(p.area < 1e-8 for p in mesh.polygons)
    if flat:
        wrong.append(f"{flat} faces have no area")
    if any(abs(n.vector.length - 1.0) > 0.01 for n in mesh.corner_normals):
        wrong.append("some normals are not of length 1")
    used = {p.material_index for p in mesh.polygons}
    materials = [m.name if m else None for m in mesh.materials]
    if any(i >= len(materials) or materials[i] is None for i in used):
        return wrong + ["some faces have no material"]
    for i in used:
        if look.mistaken(materials[i]):
            wrong.append(f"the material '{materials[i]}' is not one of the greens of the game: "
                         + ", ".join(look.GREEN))
    return wrong


def _paint(mesh):
    wrong = []
    uv = mesh.uv_layers.active
    if uv is None:
        wrong.append("it has no UV map")
    elif any(not -0.001 <= v <= 1.001 for c in uv.data for v in c.uv):
        wrong.append("some UVs are not from 0 to 1")
    paint = mesh.color_attributes.get("tone")
    if paint is None or paint.data_type != "FLOAT_COLOR":
        return wrong + ["it has no colour attribute named 'tone', of floats"]
    colors = [tuple(c.color)[:3] for c in paint.data]
    if any(not 0.0 <= v <= 1.0 for c in colors for v in c):
        wrong.append("some tones are not from 0 to 1")
    if any(max(c) - min(c) > 0.01 for c in colors):
        wrong.append("some tones are not grey")
    return wrong


def triangles(mesh):
    return sum(len(p.vertices) - 2 for p in mesh.polygons)


def bounds(points):
    return (Vector([min(p[k] for p in points) for k in range(3)]),
            Vector([max(p[k] for p in points) for k in range(3)]))


# ---- The files.

def export(crop, objects, path=None):
    """Checks the models of a crop, then writes its file. Gives what is wrong: then, nothing is
    written. Nor without a `path`."""
    found = {obj.name: obj for obj in objects}
    wrong = [f"{name} is missing" for name in names(crop) if name not in found]
    meshes = {}
    try:
        for name, obj in found.items():
            meshes[name] = plain(obj)
            wrong += [f"{name}: {reason}" for reason in check(name, meshes[name])]
        shapes = {}
        for name, mesh in meshes.items():
            shape = tuple(round(v, 5) for point in mesh.vertices for v in point.co)
            if shapes.setdefault(shape, name) != name:
                wrong.append(f"{name}: the same as {shapes[shape]}")
        if path and not wrong:
            _write({name: meshes[name] for name in names(crop)}, Path(path))
    finally:
        for mesh in meshes.values():
            bpy.data.meshes.remove(mesh)
    return wrong


def plain(obj):
    """The mesh of a model as the game reads it: its modifiers, rotation and scale applied."""
    copy = obj.copy()
    copy.hide_viewport = False
    bpy.context.scene.collection.objects.link(copy)
    try:
        depsgraph = bpy.context.evaluated_depsgraph_get()
        depsgraph.update()
        mesh = bpy.data.meshes.new_from_object(copy.evaluated_get(depsgraph), preserve_all_data_layers=True,
                                               depsgraph=depsgraph)
        turned = copy.matrix_world.to_3x3()
    finally:
        bpy.data.objects.remove(copy)
    if any(abs(turned[i][j] - (i == j)) > 1e-6 for i in range(3) for j in range(3)):
        _settle(mesh, turned)
    return mesh


def _settle(mesh, turned):
    """Applies the rotation and the scale of an object. Its normals are set again: they would
    else follow the faces of what is stretched or mirrored."""
    of_normals = turned.inverted_safe().transposed()
    wanted = [{mesh.loops[i].vertex_index: (of_normals @ mesh.corner_normals[i].vector).normalized()
               for i in p.loop_indices} for p in mesh.polygons]
    mesh.transform(turned.to_4x4())
    if turned.determinant() < 0:
        mesh.flip_normals()
    mesh.normals_split_custom_set([wanted[p.index][mesh.loops[i].vertex_index] for p in mesh.polygons for i in
                                   p.loop_indices])


@contextmanager
def _lending_names(blocks):
    """For others to be called as these are, for a while."""
    names_ = [(block, block.name) for block in blocks]
    for i, (block, _) in enumerate(names_):
        block.name = f"~{i}"
    try:
        yield
    finally:
        for block, name in names_:
            block.name = name


def _write(meshes, path):
    """One .glb, where each material is nothing but its colour: the light is that of the game."""
    path.parent.mkdir(parents=True, exist_ok=True)
    shown = {m.name: m for mesh in meshes.values() for m in mesh.materials}
    before = [bpy.data.objects[name] for name in meshes if name in bpy.data.objects]
    made = []
    with _lending_names([*shown.values(), *before]):
        try:
            simple = {}
            for name, material in shown.items():
                simple[material] = plate = bpy.data.materials.new(name)
                made.append((bpy.data.materials, plate))
                surface = plate.node_tree.nodes["Principled BSDF"].inputs
                surface["Base Color"].default_value = (*look.color_in(material), 1.0)
                surface["Metallic"].default_value, surface["Roughness"].default_value = 0.0, 1.0
            bpy.ops.object.select_all(action="DESELECT")
            for name, mesh in meshes.items():
                for i, material in enumerate(mesh.materials):
                    mesh.materials[i] = simple[material]
                mesh.name = name
                obj = bpy.data.objects.new(name, mesh)
                made.insert(0, (bpy.data.objects, obj))
                bpy.context.scene.collection.objects.link(obj)
                obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            bpy.ops.export_scene.gltf(
                filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
                export_materials="EXPORT", export_normals=True, export_texcoords=True, export_tangents=False,
                export_vertex_color="NAME", export_vertex_color_name="tone", export_all_vertex_colors=False,
                export_animations=False, export_skins=False, export_morph=False, export_extras=False,
                export_cameras=False, export_lights=False)
        finally:
            for kind, block in made:
                kind.remove(block)
