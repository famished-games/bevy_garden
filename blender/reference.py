"""What the plants must match, and stand on: the grass and the flowers of the terrain
(its generate_assets.py), one of its bushes (bush.py), and the turned earth of the garden, under
the same sun; and the cameras. All of it only to compare: it is never exported.
"""
import math
import random

import bpy
from mathutils import Vector, noise

import look
from bush import bush
from look import Value, linear, mix, plug, smoothstep
from style import UP, Model

# The grass as in examples/common/mod.rs, and the colours of the flowers.
GRASS_DENSITY, GRASS_HEIGHT, GRASS_WIDTH, GRASS_VARIATION = 18.0, 0.45, 0.55, 0.35
FLOWERS = ("F6F6F0", "F4D25A", "E89AC0")
SKY = "C5C2DF"
# As seen in the garden, in the sun and in the shade: turned earth, the banks of a furrow, water.
EARTH, BANK, WATER = ("A67C58", "77644F"), ("8A6248", "6A5140"), ("6AA9A9", "5A8F90")
# The ground is that much above the root of a plant, which stands in a furrow: its section, from
# the middle, as (how far, how high), and the water in it. See beds.rs.
GROUND = 0.02
FURROW = ((0.05, 0.012), (0.09, 0.038), (0.13, 0.065), (0.215, 0.026), (0.3, -0.004))
WATER_LEVEL, WATER_WIDTH = 0.027, 0.075


def link(obj, collection):
    collection.objects.link(obj)
    return obj


# ---- The meadow.

def lumps(x, y):
    """The painted relief of the grass: soft terraces, 1.6 m high and 6.5 m wide. See `relief`."""
    p, total = Vector((x / 6.5, y / 6.5, 3.7)), 0.0
    for octave in range(3):
        total += noise.noise(p) * 0.5 ** octave
        p = p * 2.03 + Vector((17.3, 17.3, 0.0))
    n = (total / 1.75 * 1.3 * 0.5 + 0.5) * 3.0
    f = max(0.0, min(1.0, (n % 1.0 - 0.2) / 0.6))
    return (math.floor(n) + f * f * (3.0 - 2.0 * f)) / 3.0 * 1.6


def ground_light(x, y, sun):
    """`light.value` of common.wesl: 0.5 where it is flat."""
    e = 0.25
    slope = Vector((lumps(x - e, y) - lumps(x + e, y), lumps(x, y - e) - lumps(x, y + e), 2 * e)).normalized()
    return slope.dot(sun) - sun.z + 0.5


def grass_material():
    """grass_color() and what shade() does to a blade of grass, from three numbers of each tuft:
    which of the two greens, its luck, the light on the ground."""
    known = bpy.data.materials.get("grass")
    if known:
        return known
    made = bpy.data.materials.new("grass")
    tree = made.node_tree
    tree.nodes.clear()
    light = look.Light(tree)
    tuft = tree.nodes.new("ShaderNodeAttribute")
    tuft.attribute_name = "tuft"
    tuft = Value(tree, tuft.outputs["Vector"], True)
    green, luck, value, tip = tuft.part(0), tuft.part(1), tuft.part(2), light.uv.part(1)
    own = mix(linear(look.GRASS[0]), linear(look.GRASS[1]), green)
    shadow = green.node("ShaderNodeVectorMath", True, linear(look.GRASS_SHADE), mix(0.85, 1.30, green),
                        operation="MULTIPLY")
    v = value + (luck - 0.5) * 0.16
    lit = smoothstep(0.35, 0.49, v)
    sunny = mix(own, linear(look.GRASS_LIGHT), smoothstep(0.61, 0.75, v)) * light.tint * light.grazing_light(lit)
    shade = light.shaded(own, shadow) * mix((0.9, 0.9, 0.9), (1.3, 1.34, 1.3), tip * tip)
    color = mix(shade, sunny, lit)
    color = (color + light.through_leaf(color) * lit * tip * tip) * (tip * look.ROOT_DARKENING + 1 - look.ROOT_DARKENING)
    shown, out = tree.nodes.new("ShaderNodeEmission"), tree.nodes.new("ShaderNodeOutputMaterial")
    plug(shown.inputs["Color"], color * 0.96)
    tree.links.new(shown.outputs[0], out.inputs["Surface"])
    made.diffuse_color = (*linear(look.GRASS[0]), 1.0)
    return made


def meadow_mesh(name, points, faces, heights, tufts):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    uv = mesh.uv_layers.new(name="UVMap")
    for loop in mesh.loops:
        uv.data[loop.index].uv = (0.5, heights[loop.vertex_index])
    data = mesh.attributes.new("tuft", "FLOAT_VECTOR", "POINT").data
    for i, tuft in enumerate(tufts):
        data[i].vector = tuft
    mesh.materials.append(grass_material())
    return bpy.data.objects.new(name, mesh)


def tuft():
    """grass() of generate_assets.py: four blades, 16 triangles, 1 m tall."""
    rng, m = random.Random(4), Model()
    for i, (height, quads) in enumerate([(1.0, 2), (0.82, 2), (0.66, 1), (0.56, 1)]):
        yaw = i * math.tau / 4 + rng.uniform(-0.35, 0.35)
        front = Vector((-math.sin(yaw), math.cos(yaw), 0))
        m.blade(front * 0.10, UP, height, 0.20, (0.30 + 0.12 * i) / height, quads, turn=yaw + math.pi / 2)
    return m.points, [face[1] for face in m.faces]


def meadow(name, low, high, bare, sun):
    """The grass between two corners, but where `bare(x, y)` says so; and the ground under it."""
    rng = random.Random(8)
    sun = Vector(sun)
    blades, shapes = tuft()
    points, faces, heights, tufts = [], [], [], []

    def green(x, y):
        # The first of the two greens, but for a few patches of the second.
        f = max(0.0, min(1.0, noise.noise(Vector((x / 5.0, y / 5.0, 8.1))) * 2.0 - 0.1))
        return f * f * (3.0 - 2.0 * f)

    for _ in range(int((high[0] - low[0]) * (high[1] - low[1]) * GRASS_DENSITY)):
        x, y = rng.uniform(low[0], high[0]), rng.uniform(low[1], high[1])
        if bare(x, y):
            continue
        size, a = 1.0 + rng.uniform(-1, 1) * GRASS_VARIATION, rng.uniform(0, math.tau)
        c, s, wide, tall = math.cos(a), math.sin(a), size * GRASS_WIDTH, size * GRASS_HEIGHT
        start = len(points)
        points += [(x + (p.x * c - p.y * s) * wide, y + (p.x * s + p.y * c) * wide, p.z * tall) for p in blades]
        faces += [[start + i for i in face] for face in shapes]
        heights += [p.z for p in blades]
        tufts += [(green(x, y), rng.random(), ground_light(x, y, sun))] * len(blades)
    grass = meadow_mesh(name, points, faces, heights, tufts)

    step, points, tufts = 0.3, [], []
    columns, rows = (int((high[k] - low[k]) / step) + 1 for k in (0, 1))
    for j in range(rows):
        for i in range(columns):
            x, y = low[0] + i * step, low[1] + j * step
            points.append((x, y, 0.0))
            tufts.append((green(x, y), 0.5, ground_light(x, y, sun)))
    faces = [(k, k + 1, k + columns + 1, k + columns) for j in range(rows - 1) for k in
             range(j * columns, (j + 1) * columns - 1)]
    return grass, meadow_mesh(f"{name} ground", points, faces, [0.1] * len(points), tufts)


def meadow_flowers(name, places, seed=6):
    """flower() of generate_assets.py, 40 cm tall: a stem, five petals and a heart."""
    rng = random.Random(seed)
    objects = []
    for i, (x, y) in enumerate(places):
        size = rng.uniform(0.8, 1.2) * 0.4
        m = Model(seed + i)
        m.blade((0, 0, 0), UP, 0.95 * size, 0.06 * size, 0.05, 1, tone=0.5, material="meadow stem")
        tint = FLOWERS[i % len(FLOWERS)]
        look.material("meadow stem", look.GREENS["plain"], "leaf")
        look.material(f"flower {tint}", linear(tint), "petal")
        look.material("flower heart", linear("F2B22E"), "petal")
        m.star(UP * 0.95 * size, UP, 0.24 * size, material=f"flower {tint}", heart="flower heart")
        obj = m.finish(f"{name} {i}")
        obj.location = (x, y, GROUND)
        objects.append(obj)
    return objects


# ---- The garden.

def flat_material(name, colors):
    """One flat colour, and another in the shadow of the plants: that of the lamp `sun`, with a
    crisp edge."""
    known = bpy.data.materials.get(name)
    if known:
        return known
    made = bpy.data.materials.new(name)
    tree = made.node_tree
    tree.nodes.clear()
    light = look.Light(tree)
    paper, seen = tree.nodes.new("ShaderNodeBsdfDiffuse"), tree.nodes.new("ShaderNodeShaderToRGB")
    paper.inputs["Color"].default_value = (1, 1, 1, 1)
    plug(paper.inputs["Normal"], light.direction)
    tree.links.new(paper.outputs[0], seen.inputs[0])
    sunny = smoothstep(0.35, 0.65, Value(tree, seen.outputs["Color"], True).part(0))
    shown, out = tree.nodes.new("ShaderNodeEmission"), tree.nodes.new("ShaderNodeOutputMaterial")
    plug(shown.inputs["Color"], mix(linear(colors[1]), linear(colors[0]), sunny))
    tree.links.new(shown.outputs[0], out.inputs["Surface"])
    made.diffuse_color = (*linear(colors[0]), 1.0)
    return made


def flat_shape(name, points, z, material):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x, y, z) for x, y in points], [], [range(len(points))])
    mesh.materials.append(material)
    return bpy.data.objects.new(name, mesh)


class Bed:
    """The worked earth: a rounded rectangle whose edge wavers."""

    def __init__(self, low, high):
        self.middle = ((low[0] + high[0]) / 2, (low[1] + high[1]) / 2)
        self.half = ((high[0] - low[0]) / 2, (high[1] - low[1]) / 2)

    def edge(self, a):
        c, s = math.cos(a), math.sin(a)
        r = (abs(c / self.half[0]) ** 4 + abs(s / self.half[1]) ** 4) ** -0.25
        return r + noise.noise(Vector((c * 2.1, s * 2.1, 5.0))) * 0.25

    def holds(self, x, y, margin=0.0):
        x, y = x - self.middle[0], y - self.middle[1]
        return math.hypot(x, y) < self.edge(math.atan2(y, x)) + margin

    def outline(self, count=72):
        return [(self.middle[0] + math.cos(a) * self.edge(a), self.middle[1] + math.sin(a) * self.edge(a))
                for a in (i * math.tau / count for i in range(count))]


def around_row(start, end, far, high):
    """A loop at this distance from a row, a little wavy."""
    turn, count = math.atan2(end.y - start.y, end.x - start.x), max(4, int((end - start).length / 0.2))
    sides = [(start.lerp(end, i / count), turn - math.pi / 2) for i in range(count)]
    sides += [(end, turn - math.pi / 2 + math.pi * i / 8) for i in range(8)]
    sides += [(end.lerp(start, i / count), turn + math.pi / 2) for i in range(count)]
    sides += [(start, turn + math.pi / 2 + math.pi * i / 8) for i in range(8)]
    loop = []
    for p, a in sides:
        p = p + Vector((math.cos(a), math.sin(a))) * far
        p += Vector((math.cos(a), math.sin(a))) * noise.noise(Vector((*p, 2.0)) * 3.0) * 0.03
        loop.append((p.x, p.y, high))
    return loop


def furrow(start, end):
    """The wet trough a row grows in, between two banks: it hides the feet of the plants."""
    start, end = Vector(start), Vector(end)
    loops = [around_row(start, end, far, GROUND + high) for far, high in FURROW]
    size = len(loops[0])
    faces = [range(size)]
    for k in range(len(loops) - 1):
        faces += [(k * size + i, k * size + (i + 1) % size, (k + 1) * size + (i + 1) % size, (k + 1) * size + i)
                  for i in range(size)]
    mesh = bpy.data.meshes.new("furrow")
    mesh.from_pydata([p for loop in loops for p in loop], [], faces)
    mesh.materials.append(flat_material("bank", BANK))
    mesh.materials.append(flat_material("earth", EARTH))
    for polygon in mesh.polygons:
        # The outer sides are of the same earth as around.
        polygon.material_index = int(polygon.index > 2 * size)
    water = flat_shape("water", [p[:2] for p in around_row(start, end, WATER_WIDTH, 0.0)], GROUND + WATER_LEVEL,
                       flat_material("water", WATER))
    return bpy.data.objects.new("furrow", mesh), water


def surroundings(collection, low, high, rows, eyes=()):
    """The garden between two corners, with its rows (start, end); the meadow, as far as these
    cameras see; a bush."""
    sun = look.direction(*look.SUN)
    lamp = bpy.data.lights.new("sun", "SUN")
    lamp.energy, lamp.angle = math.pi, math.radians(0.5)
    lamp = link(bpy.data.objects.new("sun", lamp), collection)
    lamp.rotation_euler = Vector(sun).to_track_quat("Z", "Y").to_euler()
    lamp.location = (0, 0, 6)
    bed = Bed(low, high)
    link(flat_shape("earth", bed.outline(), GROUND, flat_material("earth", EARTH)), collection)
    for start, end in rows:
        for obj in furrow(start, end):
            link(obj, collection)
    seen = [(low[0] - 2.0, low[1] - 1.0), (high[0] + 2.0, high[1] + 4.0)] + [p for eye in eyes for p in ground_seen(eye)]
    corners = [tuple(f(p[k] for p in seen) + f((-0.4, 0.4)) for k in (0, 1)) for f in (min, max)]
    for obj in meadow("grass", *corners, lambda x, y: bed.holds(x, y, 0.08), sun):
        link(obj, collection)
        obj.location.z = GROUND - 0.006
        # On the earth, only the shadows of the plants.
        obj.visible_shadow = False
    rng = random.Random(3)
    places = [(rng.uniform(low[0] - 2, high[0] + 2), rng.uniform(low[1] - 1, high[1] + 3)) for _ in range(60)]
    for obj in meadow_flowers("flower", [p for p in places if not bed.holds(*p, 0.2)][:18]):
        link(obj, collection)
        obj.visible_shadow = False
    shrub = link(bush("bush"), collection)
    shrub.location = (low[0] + (high[0] - low[0]) * 0.25, high[1] + 1.5, GROUND)


# ---- The cameras.

def camera(name, way, angle):
    """`way`: from what it looks at to the eye. `angle`: up and down, in degrees."""
    data = bpy.data.cameras.new(name)
    data.sensor_fit, data.angle, data.clip_start = "VERTICAL", math.radians(angle), 0.02
    obj = link(bpy.data.objects.new(name, data), bpy.context.scene.collection)
    obj.rotation_euler = Vector(way).to_track_quat("Z", "Y").to_euler()
    return obj


def garden_camera(target):
    """That of the game: 8 m away, looking down by 42 degrees."""
    way = Vector((-1.0, -6.0, 5.5))
    obj = camera("garden", way, 45.0)
    obj.location = Vector(target) + way
    return obj


def close_camera(points, name="close"):
    """Closer and lower, all of these points being in view."""
    obj = camera(name, (-0.35, -1.0, 0.55), 30.0)
    bpy.context.view_layer.update()
    seen = [v for p in points for v in p]
    obj.location, _ = obj.camera_fit_coords(bpy.context.evaluated_depsgraph_get(), seen)
    return obj


def ground_seen(eye, reach=20.0):
    """The corners of what a camera sees of the ground, no further than `reach`."""
    bpy.context.view_layer.update()
    foot, found = eye.matrix_world.translation, []
    for corner in eye.data.view_frame(scene=bpy.context.scene):
        way = eye.matrix_world.to_3x3() @ corner
        flat = Vector((way.x, way.y))
        far = reach if way.z > -1e-3 else min(reach, foot.z / -way.z * flat.length)
        found.append((foot.x + flat.x / flat.length * far, foot.y + flat.y / flat.length * far))
    return found


def camera_at(distance, target, name):
    """The view of the game, from this far, looking down by 40 degrees."""
    way = Vector((0.0, -math.cos(math.radians(40)), math.sin(math.radians(40))))
    obj = camera(name, way, 45.0)
    obj.location = Vector(target) + way * distance
    return obj


def prepare(scene):
    """The colours as they are, not those of a film."""
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y = 1600, 900
    scene.render.filter_size = 1.2
    scene.eevee.taa_render_samples = 24
    scene.view_settings.view_transform, scene.view_settings.look = "Standard", "None"
    sky = scene.world.node_tree
    sky.nodes["Background"].inputs["Color"].default_value = (*linear(SKY), 1.0)
    # The sky is only seen: it lights nothing.
    seen = sky.nodes.new("ShaderNodeLightPath")
    sky.links.new(seen.outputs["Is Camera Ray"], sky.nodes["Background"].inputs["Strength"])


def take_picture(eye, path, alone=None):
    """`alone`: this object and nothing else, on a transparent background."""
    scene = bpy.context.scene
    scene.camera = eye
    scene.render.filepath = str(path)
    hidden = [obj for obj in scene.objects if alone and obj != alone and not obj.hide_render]
    for obj in hidden:
        obj.hide_render = True
    scene.render.film_transparent = bool(alone)
    scene.render.image_settings.color_mode = "RGBA" if alone else "RGB"
    bpy.ops.render.render(write_still=True)
    for obj in hidden:
        obj.hide_render = False
    scene.render.film_transparent = False
