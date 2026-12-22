"""A bush of the meadow, for the plants to be compared with: trees.rs, down to its dice, Z being
up. Its leaves are painted on cards, which look at the camera. It is never exported.
"""
import math
from pathlib import Path

import bpy
from mathutils import Vector

import look
from look import Value, clamp, linear, normalize, plug
from style import GOLDEN, UP, Model

# As in examples/common/mod.rs.
BUSH = {"height": 1.8, "trunk": 0.1, "trunk_radius": 0.08, "lean": 0.2, "width": 2.6, "widest": 0.3, "clumps": 7,
        "clump_size": 0.6, "roughness": 0.4, "leaves": 0.8, "seed": 2}
TINT = "2F6E3C"
# Clumps are a little flat.
FLAT = Vector((1.0, 1.0, 0.82))
# Bunches of leaves, four a row, the round ones first. Red: tone, green: opacity. Painted by the
# terrain (art.rs), saved by its test `paintings_fill_their_canvas`.
PAINTING = Path(__file__).resolve().parent / "leaves.png"
WOOD, LEAVES, CARDS = "bush wood", "bush leaf", "bush cards"


def bush(name, design=BUSH, tint=TINT):
    height, tall = design["height"], (design["height"] - design["trunk"]) * 0.5
    look.material(WOOD, linear("6A4C3A"), "solid")
    look.material(LEAVES, linear(tint), "leaf")
    painted(CARDS, linear(tint))
    m = Crown(1, middle=spine(design, (design["trunk"] + tall * 0.8) / height),
              room=(design["width"] * 0.5, design["width"] * 0.5, tall * 1.1))
    top, thick = min(design["trunk"] / height + 0.35, 0.8), design["trunk_radius"]
    way = [spine(design, 0.0) - UP * thick * 2.0] + [spine(design, i / 6 * top) for i in range(7)]
    m.tube(way, [thick * 1.7] + [thick * (1.35 if i == 0 else 1.0) * (1.0 - 0.82 * i / 6) for i in range(7)], 7,
           material=WOOD)
    m.clumps(clump_list(design), design["leaves"], design["roughness"], design["seed"])
    obj = m.finish(name)
    obj.modifiers.new("look at the camera", "NODES").node_group = turning(CARDS)
    return obj


# ---- Its shape.

class Dice:
    """The small generator of the trees, the same to the last bit."""

    def __init__(self, seed, stream):
        self.state = (seed * 0x9E3779B1 ^ stream * 0x85EBCA77 ^ 0x5BD1E995) & 0xFFFFFFFF

    def roll(self):
        self.state = h = (self.state + 0x9E3779B9) & 0xFFFFFFFF
        h = ((h ^ (h >> 16)) * 0x21F0AAAD) & 0xFFFFFFFF
        h = ((h ^ (h >> 15)) * 0x735A2D97) & 0xFFFFFFFF
        return ((h ^ (h >> 15)) >> 8) / 16777216.0

    def between(self, low, high):
        return low + (high - low) * self.roll()

    def direction(self):
        # Y is up over there: (x, y, z) is (x, -z, y) here.
        y = self.between(-1.0, 1.0)
        turn = self.roll() * math.tau
        flat = math.sqrt(max(1.0 - y * y, 0.0))
        return Vector((math.cos(turn) * flat, -math.sin(turn) * flat, y))


def ball_of_20():
    g = (1.0 + math.sqrt(5.0)) / 2.0
    corners = ((-1, g, 0), (1, g, 0), (-1, -g, 0), (1, -g, 0), (0, -1, g), (0, 1, g), (0, -1, -g), (0, 1, -g),
               (g, 0, -1), (g, 0, 1), (-g, 0, -1), (-g, 0, 1))
    faces = ((0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
             (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11),
             (6, 2, 10), (8, 6, 7), (9, 8, 1))
    return [Vector((x, -z, y)).normalized() for x, y, z in corners], faces


def spine(design, t):
    """The middle of the trunk, `t` being 0 at the root and 1 at the top."""
    dice = Dice(design["seed"], 1)
    one, two = dice.roll() * math.tau, dice.roll() * math.tau
    sway = math.sin(t * math.pi * 1.6) * design["lean"] * 0.18
    lean = design["lean"] * max(t, 0.0) ** 1.6
    return Vector((math.cos(one) * lean + math.cos(two) * sway, -(math.sin(one) * lean + math.sin(two) * sway),
                   t * design["height"]))


def clump_list(design):
    """The balls of the crown: (center, radius)."""
    dice = Dice(design["seed"], 2)
    count, height = design["clumps"], design["height"]
    wide, tall = design["width"] * 0.5, (height - design["trunk"]) * 0.5
    middle = design["trunk"] + tall
    turn = dice.roll() * math.tau
    steady = 1.0 - design["roughness"] * 0.5
    balls = []
    for i in range(count):
        # From the top down, around a spiral.
        v = 0.0 if count == 1 else 1.0 - 2.0 * (i + 0.15) / (count - 0.7)
        v = max(-1.0, min(1.0, v + dice.between(-0.25, 0.25) * design["roughness"]))
        # 0 to 1 from the bottom, with the widest part moved to 0.5.
        u = (v * 0.5 + 0.5) ** (math.log(0.5) / math.log(design["widest"]))
        profile = math.sqrt(max(0.0, 1.0 - (u * 2.0 - 1.0) ** 2))
        size = design["clump_size"] * min(wide, tall * 1.4)
        radius = size * dice.between(steady, 1.0) * (0.75 + 0.25 * profile)
        a = turn + i * GOLDEN
        out = profile * max(0.0, wide - radius) * dice.between(steady, 1.0)
        z = middle + v * max(0.0, tall - radius * 0.82)
        at = spine(design, z / height)
        balls.append((Vector((at.x + math.cos(a) * out, at.y - math.sin(a) * out, z)), radius))
    return balls


class Crown(Model):
    """With the leaves of a tree."""

    def card(self, at, size, out, tone, picture):
        """One of the four round bunches of the painting. `size`: half its side."""
        # Until it is turned to the camera, it looks outwards; or it stands.
        right, top = UP.cross(out).normalized(), UP
        if right.length > 0.5:
            top = out.cross(right)
        else:
            right = Vector((1, 0, 0))
        corners, uvs = [], []
        for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            corners.append(self.point(at + (right * x + top * y) * size))
            # A hair inside of the cell, not to see its neighbours.
            uvs.append(((picture + 0.5 + x * 0.49) / 4, 1.0 - (0.5 - y * 0.49) / 2))
        self.face(CARDS, corners, tone, uvs, self._lit(at, out))

    def clumps(self, balls, leaves, roughness, seed):
        """Each ball is a dark heart of 20 triangles covered with up to 30 cards, `leaves` going
        from 0 to 1."""
        def hidden(p, own):
            return any(i != own and Vector([(a - b) / c for a, b, c in zip(p, center, FLAT)]).length < radius * 0.86
                       for i, (center, radius) in enumerate(balls))

        points, faces = ball_of_20()
        for i, (center, radius) in enumerate(balls):
            dice = Dice(seed, 100 + i)
            shape = FLAT * radius
            places = []
            for p in points:
                bump = 0.86 + (dice.roll() - 0.5) * roughness * 0.4
                places.append((center + p * shape * bump, p))
            corners = {}
            for face in faces:
                # What is inside of another clump cannot be seen.
                if all(hidden(places[k][0], i) for k in face):
                    continue
                for k in face:
                    if k not in corners:
                        corners[k] = self.point(places[k][0])
                self.face(LEAVES, [corners[k] for k in face], 0.12, [(0.5, 1.0)] * 3,
                          [self._lit(*places[k]) for k in face])
            count = math.ceil(leaves * 30.0 - 1e-5)
            turn = dice.roll() * math.tau
            for k in range(count):
                # Evenly spread over the clump.
                y = 1.0 - 2.0 * (k + 0.5) / count
                around_it = turn + k * GOLDEN
                level = math.sqrt(1.0 - y * y)
                out = Vector((math.cos(around_it) * level, -math.sin(around_it) * level, y))
                out = (out + dice.direction() * 0.25).normalized()
                if hidden(center + out * shape, i):
                    continue
                at = center + out * shape * 0.84
                tone = self._toned(at, Vector((0, 0, y)), dice.between(-0.07, 0.07))
                picture = int(dice.roll() * 4.0) % 4
                self.card(at, radius * 0.5 * dice.between(0.85, 1.15), out, tone, picture)


# ---- Its cards.

def cross(a, b):
    kind = b if isinstance(b, Value) else a
    return kind.node("ShaderNodeVectorMath", True, a, b, operation="CROSS_PRODUCT")


def corner(uv):
    """Where it is on its card, from -1 to 1."""
    return uv.node("ShaderNodeVectorMath", True, uv * (4.0, 2.0, 0.0), operation="FRACTION") * 2.0 - 1.0


def painted(name, own):
    """The material of the cards."""
    made = bpy.data.materials.new(name)
    tree = made.node_tree
    tree.nodes.clear()
    light = look.Light(tree)
    painting = tree.nodes.new("ShaderNodeTexImage")
    # Inside the file, with no trace of the folders of whoever made it.
    data = PAINTING.read_bytes()
    painting.image = image = bpy.data.images.new(PAINTING.name, 8, 8)
    image.pack(data=data, data_len=len(data))
    image.source = "FILE"
    image.filepath_raw = f"//{PAINTING.name}"
    # Numbers, not colours.
    image.colorspace_settings.name = "Non-Color"
    image.alpha_mode = "CHANNEL_PACKED"
    painting.extension = "EXTEND"
    plug(painting.inputs[0], light.uv)
    seen = Value(tree, painting.outputs["Color"], True)
    tone, opacity = clamp(seen.part(0) + light.tone - 0.5), seen.part(1)
    # Each bunch is a little round too.
    side, right = corner(light.uv), normalize(cross((0.0, 0.0, 1.0), light.to_eye))
    normal = light.normal + (right * side.part(0) + cross(light.to_eye, right) * side.part(1)) * 0.4
    shown, hole, both, out = (tree.nodes.new(f"ShaderNode{kind}") for kind in
                              ("Emission", "BsdfTransparent", "MixShader", "OutputMaterial"))
    plug(shown.inputs["Color"], light.foliage(own * (tone * 0.28 + 0.72), tone, normalize(normal)))
    plug(both.inputs[0], opacity.node("ShaderNodeMath", False, opacity, 0.45, operation="GREATER_THAN"))
    tree.links.new(hole.outputs[0], both.inputs[1])
    tree.links.new(shown.outputs[0], both.inputs[2])
    tree.links.new(both.outputs[0], out.inputs["Surface"])
    made.diffuse_color = (*own, 1.0)
    return made


def turning(material):
    """Turns the cards to the camera, as `vertex` in plant.wesl does: the nodes of a modifier."""
    tree = bpy.data.node_groups.new("look at the camera", "GeometryNodeTree")
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")

    def add(kind, **settings):
        node = tree.nodes.new(kind)
        for key, value in settings.items():
            setattr(node, key, value)
        node.location = (-1200 + 60 * len(tree.nodes), 300 - 120 * (len(tree.nodes) % 6))
        return node

    given, out = add("NodeGroupInput"), add("NodeGroupOutput")
    # The eye, from here.
    camera, seen_from = add("GeometryNodeInputActiveCamera"), add("GeometryNodeObjectInfo", transform_space="RELATIVE")
    tree.links.new(camera.outputs[0], seen_from.inputs["Object"])
    eye = Value(tree, seen_from.outputs["Location"], True)

    def on_face(kind, data_type):
        """Something about the card a point belongs to."""
        node = add("GeometryNodeFieldOnDomain", domain="FACE", data_type=data_type)
        tree.links.new(add(kind).outputs[0], next(s for s in node.inputs if s.enabled))
        return Value(tree, next(s for s in node.outputs if s.enabled), data_type == "FLOAT_VECTOR")

    middle = on_face("GeometryNodeInputPosition", "FLOAT_VECTOR")
    area = on_face("GeometryNodeInputMeshFaceArea", "FLOAT")
    size = area.node("ShaderNodeMath", False, area, 0.5, operation="POWER") * 0.5
    uv = add("GeometryNodeInputNamedAttribute", data_type="FLOAT_VECTOR")
    uv.inputs["Name"].default_value = "UVMap"
    side = corner(Value(tree, next(s for s in uv.outputs if s.enabled), True))
    side = side.node("ShaderNodeVectorMath", True, side, operation="SIGN")
    to_eye = normalize(eye - middle)
    right = normalize(cross((0.0, 0.0, 1.0), to_eye))
    place = middle + (right * side.part(0) + cross(to_eye, right) * side.part(1) + to_eye * 0.35) * size

    # They turn, their normals stay.
    keep = add("GeometryNodeCaptureAttribute", domain="CORNER")
    keep.capture_items.new("VECTOR", "Normal")
    tree.links.new(given.outputs[0], keep.inputs["Geometry"])
    tree.links.new(add("GeometryNodeInputNormal").outputs["Normal"], keep.inputs["Normal"])
    cards, move = add("GeometryNodeMaterialSelection"), add("GeometryNodeSetPosition")
    cards.inputs[0].default_value = bpy.data.materials[material]
    tree.links.new(keep.outputs["Geometry"], move.inputs["Geometry"])
    tree.links.new(cards.outputs[0], move.inputs["Selection"])
    plug(move.inputs["Position"], place)
    back = add("GeometryNodeSetMeshNormal", mode="FREE", domain="CORNER")
    tree.links.new(move.outputs[0], back.inputs["Mesh"])
    tree.links.new(keep.outputs["Normal"], back.inputs["Custom Normal"])
    tree.links.new(back.outputs[0], out.inputs[0])
    return tree
